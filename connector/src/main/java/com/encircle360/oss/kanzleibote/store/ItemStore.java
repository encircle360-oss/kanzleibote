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
  private static final Set<PosixFilePermission> PRIVATE_DIRECTORY =
      PosixFilePermissions.fromString("rwx------");
  private static final Set<PosixFilePermission> PRIVATE_FILE =
      PosixFilePermissions.fromString("rw-------");

  private final Path root;
  private final ResultLog results;
  private final Clock clock;
  private final Path meta;
  private final Path staging;
  private final Path items;
  private final Path keys;
  private final Path latest;
  private final Path byCompany;
  private final ReentrantLock lock = new ReentrantLock();

  /**
   * Opens the records and settles what a stop left: staging folders are removed, and an item that
   * was being placed is waiting when all its files reached the folder, otherwise its files are
   * taken back and it is not placed.
   *
   * @param root the documents folder shared with the upload program; staging lives below it
   * @param records the connector's own folder for item records, keys and indexes, for its user only
   */
  public ItemStore(Path root, Path records, ResultLog results, Clock clock) {
    this.root = root.toAbsolutePath().normalize();
    this.results = results;
    this.clock = clock;
    this.meta = this.root.resolve(".kanzleibote");
    this.staging = meta.resolve("staging");
    Path own = records.toAbsolutePath().normalize();
    this.items = own.resolve("items");
    this.keys = own.resolve("keys");
    this.latest = own.resolve("latest");
    this.byCompany = own.resolve("companies");
    try {
      for (Path directory : List.of(meta, staging)) {
        if (!Files.isDirectory(directory)) {
          Files.createDirectories(directory);
          shareDirectory(directory);
        }
      }
      for (Path directory : List.of(own, items, keys, latest, byCompany)) {
        if (!Files.isDirectory(directory)) {
          Files.createDirectories(directory);
          Files.setPosixFilePermissions(directory, PRIVATE_DIRECTORY);
        }
      }
      reconcile();
    } catch (IOException e) {
      throw new UncheckedIOException("cannot open " + meta + " and " + own, e);
    }
  }

  private void reconcile() throws IOException {
    try (Stream<Path> stages = Files.list(staging)) {
      for (Path stage : stages.toList()) {
        try (Stream<Path> children = Files.list(stage)) {
          for (Path child : children.toList()) {
            Files.delete(child);
          }
        }
        Files.delete(stage);
      }
    }
    try (Stream<Path> records = Files.list(items)) {
      for (Path path : records.filter(p -> p.toString().endsWith(".json")).toList()) {
        String name = path.getFileName().toString();
        ObjectNode item = load(name.substring(0, name.length() - 5));
        if (FileState.PLACING.json().equals(item.path(STATE).asString())) {
          settle(item);
        }
      }
    }
  }

  private void settle(ObjectNode item) {
    Path folder = root.resolve(item.path("folder").asString());
    List<Path> present = new ArrayList<>();
    for (JsonNode file : item.withArray("files")) {
      Path placed = folder.resolve(file.path("name").asString());
      if (matches(placed, (ObjectNode) file)) {
        present.add(placed);
      }
    }
    if (present.size() == item.withArray("files").size()) {
      setAll(item, FileState.WAITING);
    } else {
      remove(present);
      setAll(item, FileState.NOT_PLACED);
      item.put("error", "interrupted");
    }
    save(item);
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
      Optional<ObjectNode> before = existing(keyFile, company.key());
      if (before.isPresent()) {
        if (!requestDigest.equals(before.get().path("request_digest").asString())) {
          throw new Refusal(
              409, "idempotency_conflict", "idempotency key was used for a different request");
        }
        return new Placed(refresh(before.get(), results.read()), false);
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
            .put("size", document.size())
            .put("sha256", document.sha256());
      }
      // The record and the key are on disk before anything is linked, so that a stop in between
      // leaves an item the next start can settle, and the key leads to it.
      setAll(item, FileState.PLACING);
      save(item);
      index(item);
      writePrivately(keyFile, id);
      write(id, folder, documents, item);
      setAll(item, FileState.WAITING);
      save(item);
      bound(item);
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
      writePrivately(pointer, item.path("id").asString());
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
        try (var in = document.content().open()) {
          Files.copy(in, file);
        }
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
      setAll(item, FileState.NOT_PLACED);
      item.put("error", "name_in_use");
      save(item);
      throw new Refusal(
          409, "name_in_use", "a file with the same name appeared in the target folder", e);
    } catch (IOException e) {
      remove(placed);
      setAll(item, FileState.NOT_PLACED);
      item.put("error", e.getClass().getSimpleName());
      // A key that leads to an item not placed is free, so the caller can retry with it.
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

  /**
   * The item a key leads to, unless the key is free: no key, a key that is damaged or leads to no
   * item, to an item of another company or to one that was not placed.
   */
  private Optional<ObjectNode> existing(Path keyFile, String company) throws IOException {
    if (!Files.exists(keyFile)) {
      return Optional.empty();
    }
    String id = Files.readString(keyFile).strip();
    if (!ITEM_ID.matcher(id).matches() || !Files.exists(items.resolve(id + ".json"))) {
      return Optional.empty();
    }
    ObjectNode item = load(id);
    boolean usable =
        company.equals(item.path("company").asString())
            && !FileState.NOT_PLACED.json().equals(item.path(STATE).asString());
    return usable ? Optional.of(item) : Optional.empty();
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

  /**
   * The most recently created items of the company, newest first. Only those records are read: the
   * index of the company names its items by creation time.
   */
  public List<ObjectNode> list(String company, int limit) {
    Path index = byCompany.resolve(company);
    if (!Files.isDirectory(index)) {
      return List.of();
    }
    lock.lock();
    try (Stream<Path> entries = Files.list(index)) {
      List<ObjectNode> recent =
          entries
              .map(p -> p.getFileName().toString())
              .sorted(Comparator.reverseOrder())
              .limit(limit)
              .map(name -> load(name.substring(name.lastIndexOf('-') + 1)))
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

  /**
   * Adds the item to the index of its company: an empty file named by the creation time and the id,
   * so that a listing sorts by name and reads only the records it shows.
   */
  private void index(ObjectNode item) throws IOException {
    Path index = byCompany.resolve(item.path("company").asString());
    if (!Files.isDirectory(index)) {
      Files.createDirectory(index);
      Files.setPosixFilePermissions(index, PRIVATE_DIRECTORY);
    }
    String created = Instant.parse(item.path("created_at").asString()).toEpochMilli() + "";
    Files.createFile(
        index.resolve(
            "0".repeat(15 - created.length()) + created + "-" + item.path("id").asString()));
  }

  /** The folder in which files are written before they are linked into a watched folder. */
  public Path staging() {
    return staging;
  }

  /** Derives each file's state from the result log and the watched folder. */
  ObjectNode refresh(ObjectNode item, Results read) {
    String current = item.path(STATE).asString();
    if (FileState.NOT_PLACED.json().equals(current) || FileState.PLACING.json().equals(current)) {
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
      if (entry.isPresent() && entry.get().outcome() == Outcome.REFUSED) {
        takeBackRefused(folder.resolve(name), file);
      }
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

  /**
   * Removes a refused file the connector placed from the watched folder: the program would try it
   * again and again, and its name would stay in use.
   */
  private static void takeBackRefused(Path placed, ObjectNode file) {
    if (matches(placed, file)) {
      placed.toFile().delete();
      file.put("removed_from_folder", true);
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
    try {
      writePrivately(
          items.resolve(id + ".json"),
          JSON.writerWithDefaultPrettyPrinter().writeValueAsString(item));
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    }
  }

  /**
   * Writes a record for the connector's user only: to a temporary file, synced, then moved into
   * place and the folder synced, so that a stop leaves the old content or the new, never a part.
   */
  private static void writePrivately(Path target, String content) throws IOException {
    Path temporary = target.resolveSibling("." + target.getFileName() + ".tmp");
    Files.writeString(temporary, content);
    Files.setPosixFilePermissions(temporary, PRIVATE_FILE);
    try (FileChannel channel = FileChannel.open(temporary, StandardOpenOption.WRITE)) {
      channel.force(true);
    }
    Files.move(
        temporary, target, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    try (FileChannel directory = FileChannel.open(target.getParent(), StandardOpenOption.READ)) {
      directory.force(true);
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
