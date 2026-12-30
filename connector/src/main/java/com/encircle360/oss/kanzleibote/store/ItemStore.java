package com.encircle360.oss.kanzleibote.store;

import com.encircle360.oss.kanzleibote.check.Document;
import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.company.Company;
import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.result.Outcome;
import com.encircle360.oss.kanzleibote.result.ResultEntry;
import com.encircle360.oss.kanzleibote.result.ResultLog;
import com.encircle360.oss.kanzleibote.result.Results;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.PosixFilePermission;
import java.nio.file.attribute.PosixFilePermissions;
import java.time.Clock;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.locks.ReentrantLock;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/**
 * Item records and the atomic placement of files into watched folders. Layout below the documents
 * root, one file system shared with the upload program:
 *
 * <pre>
 * root/belege/&lt;adviser&gt;-&lt;client&gt;/...  company folders with document-type subfolders, watched by the program
 * root/.kanzleibote/staging/       files being written, never watched
 * root/.kanzleibote/items/         one JSON record per item
 * root/.kanzleibote/keys/          digest of company and idempotency key -> item id
 * </pre>
 *
 * <p>A file is written and synced in the staging folder, then hard-linked into the watched folder:
 * the program never sees a partly written file, and an existing file of the same name is never
 * replaced. Which company and kind a call may use is decided before, by {@code Companies}.
 *
 * <p>The state of a file comes from the program's result log, for the item's company and the file's
 * name, from the second of the placement on. A result once read is kept, so that it survives the
 * rotation of the log; only a newer refusal or success replaces it. Without a result the file is
 * {@code waiting} while it is in its folder and {@code gone} after. Content found elsewhere, such
 * as in the archive, decides nothing: the same document may belong to another company.
 */
public class ItemStore {

  private static final Pattern ITEM_ID = Pattern.compile("^[0-9a-f]{32}$");
  private static final JsonMapper JSON = JsonMapper.builder().build();
  private static final String STATE = "state";
  private static final String RESULT_AT = "result_at";
  private static final String UNTIL = "until";

  /** Log lines may be stamped up to this much before the placement, by a clock a little behind. */
  static final java.time.Duration LOG_TOLERANCE = java.time.Duration.ofSeconds(2);

  private static final int SHARED_DIRECTORY = 02770;
  private static final Set<PosixFilePermission> SHARED_FILE =
      PosixFilePermissions.fromString("rw-rw----");

  private final Path root;
  private final ResultLog results;
  private final Clock clock;
  private final Path meta;
  private final Path staging;
  private final Path items;
  private final Path keys;
  private final Path latest;
  private final ReentrantLock lock = new ReentrantLock();

  public ItemStore(Path root, ResultLog results, Clock clock) {
    this.root = root.toAbsolutePath().normalize();
    this.results = results;
    this.clock = clock;
    this.meta = this.root.resolve(".kanzleibote");
    this.staging = meta.resolve("staging");
    this.items = meta.resolve("items");
    this.keys = meta.resolve("keys");
    this.latest = meta.resolve("latest");
    try {
      for (Path directory : List.of(meta, staging, items, keys, latest)) {
        if (!Files.isDirectory(directory)) {
          Files.createDirectories(directory);
          shareDirectory(directory);
        }
      }
    } catch (IOException e) {
      throw new UncheckedIOException("cannot create " + meta, e);
    }
  }

  /**
   * Places the documents in the folder of a kind the company offers; returns the existing item when
   * the company used the key before for the same request.
   */
  public Placed place(
      String idempotencyKey,
      Company company,
      Kind kind,
      List<Document> documents,
      String requestDigest) {
    Path keyFile =
        keys.resolve(
            Digests.sha256Hex(
                (company.key() + "\0" + idempotencyKey).getBytes(StandardCharsets.UTF_8)));
    lock.lock();
    try {
      if (Files.exists(keyFile)) {
        ObjectNode item = load(Files.readString(keyFile).strip());
        if (!requestDigest.equals(item.path("request_digest").asString())) {
          throw new Refusal(
              409, "idempotency_conflict", "idempotency key was used for a different request");
        }
        return new Placed(refresh(item, results.read()), false);
      }
      Path folder = company.kinds().get(kind);
      for (Document document : documents) {
        if (Files.exists(folder.resolve(document.name()))) {
          throw new Refusal(
              409, "name_in_use", document.name() + " is still waiting in " + kind.key());
        }
      }
      String id = UUID.randomUUID().toString().replace("-", "");
      ObjectNode item = JSON.createObjectNode();
      item.put("id", id);
      item.put("company", company.key());
      item.put("kind", kind.key());
      item.put("folder", root.relativize(folder).toString());
      item.put("created_at", clock.instant().truncatedTo(ChronoUnit.MILLIS).toString());
      item.put("request_digest", requestDigest);
      ArrayNode files = item.putArray("files");
      for (Document document : documents) {
        files
            .addObject()
            .put("name", document.name())
            .put("size", document.data().length)
            .put("sha256", Digests.sha256Hex(document.data()));
      }
      write(id, folder, documents, item);
      setAll(item, FileState.WAITING);
      save(item);
      bound(item);
      Files.writeString(keyFile, id);
      shareFile(keyFile);
      return new Placed(item, true);
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    } finally {
      lock.unlock();
    }
  }

  /**
   * Ends the result window of the earlier item of each placed name in the same folder of the same
   * company at this placement, so that a later line for the name never changes the earlier item.
   */
  private void bound(ObjectNode item) throws IOException {
    for (JsonNode file : item.withArray("files")) {
      Path pointer =
          latest.resolve(
              Digests.sha256Hex(
                  (item.path("company").asString()
                          + "\0"
                          + item.path("folder").asString()
                          + "\0"
                          + file.path("name").asString().toLowerCase(java.util.Locale.ROOT))
                      .getBytes(StandardCharsets.UTF_8)));
      if (Files.exists(pointer)) {
        ObjectNode earlier = load(Files.readString(pointer).strip());
        for (JsonNode node : earlier.withArray("files")) {
          if (node.path("name").asString().equalsIgnoreCase(file.path("name").asString())) {
            ((ObjectNode) node).put(UNTIL, item.path("created_at").asString());
          }
        }
        save(earlier);
      }
      Files.writeString(pointer, item.path("id").asString());
      shareFile(pointer);
    }
  }

  private void write(String id, Path folder, List<Document> documents, ObjectNode item)
      throws IOException {
    Path stage = staging.resolve(id);
    Files.createDirectory(stage);
    shareDirectory(stage);
    List<Path> placed = new ArrayList<>();
    try {
      for (Document document : documents) {
        Path file = stage.resolve(document.name());
        Files.write(file, document.data(), StandardOpenOption.CREATE_NEW);
        // The link in the watched folder is the same file, so it carries this mode.
        shareFile(file);
        try (FileChannel channel = FileChannel.open(file, StandardOpenOption.WRITE)) {
          channel.force(true);
        }
      }
      for (Document document : documents) {
        Path destination = folder.resolve(document.name());
        Files.createLink(destination, stage.resolve(document.name()));
        placed.add(destination);
      }
    } catch (FileAlreadyExistsException e) {
      remove(placed);
      throw new Refusal(
          409, "name_in_use", "a file with the same name appeared in the target folder", e);
    } catch (IOException e) {
      remove(placed);
      setAll(item, FileState.NOT_PLACED);
      item.put("error", e.getClass().getSimpleName());
      // The key stays free, so the caller can retry with it.
      save(item);
      throw new Refusal(500, "write_failed", "item " + id + " could not be written", e);
    } finally {
      try (Stream<Path> children = Files.list(stage)) {
        for (Path child : children.toList()) {
          Files.delete(child);
        }
      }
      Files.delete(stage);
    }
  }

  /** The item of the company with the id; empty for an item of another company. */
  public Optional<ObjectNode> get(String company, String id) {
    if (!ITEM_ID.matcher(id).matches() || !Files.exists(items.resolve(id + ".json"))) {
      return Optional.empty();
    }
    lock.lock();
    try {
      ObjectNode item = load(id);
      return company.equals(item.path("company").asString())
          ? Optional.of(refresh(item, results.read()))
          : Optional.empty();
    } finally {
      lock.unlock();
    }
  }

  /** The most recently changed items of the company, newest first. */
  public List<ObjectNode> list(String company, int limit) {
    lock.lock();
    try (Stream<Path> files = Files.list(items)) {
      List<ObjectNode> recent =
          files
              .filter(p -> p.getFileName().toString().endsWith(".json"))
              .sorted(Comparator.comparing((Path p) -> p.toFile().lastModified()).reversed())
              .map(p -> p.getFileName().toString())
              .map(name -> load(name.substring(0, name.length() - 5)))
              .filter(item -> company.equals(item.path("company").asString()))
              .limit(limit)
              .toList();
      Results read = results.read();
      List<ObjectNode> result = new ArrayList<>();
      for (ObjectNode item : recent) {
        result.add(refresh(item, read));
      }
      return result;
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    } finally {
      lock.unlock();
    }
  }

  /** Derives each file's state from the result log and the watched folder. */
  ObjectNode refresh(ObjectNode item, Results read) {
    if (FileState.NOT_PLACED.json().equals(item.path(STATE).asString())) {
      return item;
    }
    Instant since =
        Instant.parse(item.path("created_at").asString())
            .truncatedTo(ChronoUnit.SECONDS)
            .minus(LOG_TOLERANCE);
    String folderName = Path.of(item.path("folder").asString()).getFileName().toString();
    boolean movedCounts = !Kind.PACKAGE.key().equals(item.path("kind").asString());
    String client = item.path("company").asString();
    Path folder = root.resolve(item.path("folder").asString());
    boolean changed = false;
    List<FileState> states = new ArrayList<>();
    for (JsonNode node : item.withArray("files")) {
      ObjectNode file = (ObjectNode) node;
      String name = file.path("name").asString();
      Optional<ResultEntry> entry =
          read.latest(client, name, folderName, since, until(file), movedCounts)
              .filter(e -> replacesStoredResult(file, e));
      entry.ifPresent(e -> record(file, e));
      FileState state =
          file.has(RESULT_AT)
              ? FileState.ofJson(file.path(STATE).asString())
              : matches(folder.resolve(name), file) ? FileState.WAITING : FileState.GONE;
      if (entry.isPresent() || !state.json().equals(file.path(STATE).asString())) {
        file.put(STATE, state.json());
        file.put("observed_at", now());
        changed = true;
      }
      states.add(state);
    }
    String aggregate = aggregate(states).json();
    if (!aggregate.equals(item.path(STATE).asString())) {
      item.put(STATE, aggregate);
      changed = true;
    }
    if (changed) {
      save(item);
    }
    return item;
  }

  private static Instant until(ObjectNode file) {
    return file.has(UNTIL)
        ? Instant.parse(file.path(UNTIL).asString())
            .truncatedTo(ChronoUnit.SECONDS)
            .minus(LOG_TOLERANCE)
        : null;
  }

  private static boolean replacesStoredResult(ObjectNode file, ResultEntry entry) {
    return !file.has(RESULT_AT)
        || entry.outcome().decisive()
            && entry.time().isAfter(Instant.parse(file.path(RESULT_AT).asString()));
  }

  private static void record(ObjectNode file, ResultEntry entry) {
    FileState state = entry.outcome() == Outcome.REFUSED ? FileState.FAILED : FileState.UPLOADED;
    file.put(STATE, state.json());
    file.put(RESULT_AT, entry.time().toString());
    file.remove(List.of("reason", "code"));
    if (entry.reason() != null) {
      file.put("reason", entry.reason());
    }
    if (entry.code() != null) {
      file.put("code", entry.code());
    }
  }

  private static boolean matches(Path path, ObjectNode file) {
    try {
      return Files.isRegularFile(path)
          && Files.size(path) == file.path("size").asLong()
          && Digests.sha256Hex(Files.readAllBytes(path)).equals(file.path("sha256").asString());
    } catch (IOException e) {
      return false;
    }
  }

  /** The most pressing state of the files: the first in the order of {@link FileState}. */
  static FileState aggregate(List<FileState> states) {
    return Collections.min(states);
  }

  private static void setAll(ObjectNode item, FileState state) {
    item.put(STATE, state.json());
    for (JsonNode file : item.withArray("files")) {
      ((ObjectNode) file).put(STATE, state.json());
    }
  }

  private ObjectNode load(String id) {
    try {
      return (ObjectNode) JSON.readTree(Files.readString(items.resolve(id + ".json")));
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    }
  }

  private void save(ObjectNode item) {
    String id = item.path("id").asString();
    Path temporary = items.resolve("." + id + ".tmp");
    try {
      Files.writeString(temporary, JSON.writerWithDefaultPrettyPrinter().writeValueAsString(item));
      shareFile(temporary);
      Files.move(
          temporary,
          items.resolve(id + ".json"),
          StandardCopyOption.REPLACE_EXISTING,
          StandardCopyOption.ATOMIC_MOVE);
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    }
  }

  /**
   * The connector runs as a user of its own in the group of the upload program's user. What it
   * creates is set explicitly, whatever the umask, so that the program can read, move and delete
   * it: folders 2770, so that new entries keep the group, and files 0660.
   */
  private static void shareDirectory(Path directory) throws IOException {
    Files.setAttribute(directory, "unix:mode", SHARED_DIRECTORY);
  }

  private static void shareFile(Path file) throws IOException {
    Files.setPosixFilePermissions(file, SHARED_FILE);
  }

  /** Takes back the links of a failed placement; a link that stays shows as waiting. */
  private static void remove(List<Path> paths) {
    for (Path path : paths) {
      path.toFile().delete();
    }
  }

  private String now() {
    return clock.instant().truncatedTo(ChronoUnit.SECONDS).toString();
  }
}
