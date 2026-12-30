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
import java.nio.file.FileSystemException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.PosixFilePermission;
import java.nio.file.attribute.PosixFilePermissions;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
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
  private static final String FOLLOWS = "follows_earlier";

  /** How long a moved package waits for the program's protocol line before it counts as gone. */
  static final Duration PROTOCOL_WAIT = Duration.ofMinutes(1);

  /** The suffix of a staged file after it was linked into its folder. */
  static final String LINKED = ".linked";

  private static final String PROBLEM = "last_problem";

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

  /** Links a staged file into a watched folder. */
  @FunctionalInterface
  interface Linker {
    void link(Path target, Path source) throws IOException;
  }

  Linker linker = (target, source) -> Files.createLink(target, source);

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
        }
        if (!Files.getPosixFilePermissions(directory).equals(PRIVATE_DIRECTORY)) {
          Files.setPosixFilePermissions(directory, PRIVATE_DIRECTORY);
        }
      }
      reconcile();
    } catch (IOException e) {
      throw new UncheckedIOException("cannot open " + meta + " and " + own, e);
    }
  }

  private void reconcile() throws IOException {
    // Which staged files were linked into a watched folder (a link count of two) is read before the
    // staging folders go: a file that was linked may have been uploaded since.
    Map<String, Set<String>> linked = new HashMap<>();
    List<Path> stages;
    try (Stream<Path> listed = Files.list(staging)) {
      stages = listed.toList();
    }
    for (Path stage : stages) {
      Set<String> names = new HashSet<>();
      try (Stream<Path> children = Files.list(stage)) {
        for (Path child : children.toList()) {
          String name = child.getFileName().toString();
          if (name.endsWith(LINKED)) {
            names.add(name.substring(0, name.length() - LINKED.length()));
          } else if (((Number) Files.getAttribute(child, "unix:nlink")).intValue() > 1) {
            names.add(name);
          }
        }
      }
      linked.put(stage.getFileName().toString(), names);
    }
    try (Stream<Path> records = Files.list(items)) {
      for (Path path : records.filter(p -> p.toString().endsWith(".json")).toList()) {
        String name = path.getFileName().toString();
        ObjectNode item = load(name.substring(0, name.length() - 5));
        if (FileState.PLACING.json().equals(item.path(STATE).asString())) {
          settle(item, linked.get(item.path("id").asString()));
        }
      }
    }
    // Only after every item is settled: a stop during this start finds the same staging again.
    // Staging folders no record names, left by a stop before the record was written, go too.
    for (Path stage : stages) {
      removeStage(stage);
    }
  }

  private static void removeStage(Path stage) throws IOException {
    try (Stream<Path> children = Files.list(stage)) {
      for (Path child : children.toList()) {
        Files.delete(child);
      }
    }
    Files.delete(stage);
  }

  /**
   * Settles an item a stop left while it was being placed. A file still in its folder is waiting; a
   * file that was linked but is gone may have been uploaded and is gone, so the item and its key
   * stay; a file that was never linked is not placed. Only when no file was linked is the item not
   * placed, and its key free again. The staging folder is made before the record is written and
   * removed only after every file was linked, so an item without one had all its files linked.
   * Nothing is removed from a watched folder.
   */
  private void settle(ObjectNode item, Set<String> linked) {
    Path folder = root.resolve(item.path("folder").asString());
    List<FileState> states = new ArrayList<>();
    for (JsonNode node : item.withArray("files")) {
      ObjectNode file = (ObjectNode) node;
      String name = file.path("name").asString();
      FileState state =
          matches(folder.resolve(name), file)
              ? FileState.WAITING
              : linked == null || linked.contains(name) ? FileState.GONE : FileState.NOT_PLACED;
      file.put(STATE, state.json());
      if (state != FileState.NOT_PLACED) {
        states.add(state);
      }
    }
    if (states.isEmpty()) {
      item.put(STATE, FileState.NOT_PLACED.json());
      item.put("error", "interrupted");
    } else {
      item.put(STATE, aggregate(states).json());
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
    return place(idempotencyKey, company, kind, documents, requestDigest, () -> {});
  }

  /**
   * Places like {@link #place(String, Company, Kind, List, String)}, running {@code beforeNew} only
   * when the key leads to no item, so that a retry of a placed item is answered even when the check
   * would refuse a new one.
   */
  public Placed place(
      String idempotencyKey,
      Company company,
      Kind kind,
      List<Document> documents,
      String requestDigest,
      Runnable beforeNew) {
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
      beforeNew.run();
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
      Path stage = staging.resolve(id);
      Files.createDirectory(stage);
      shareDirectory(stage);
      setAll(item, FileState.PLACING);
      save(item);
      index(item);
      writePrivately(keyFile, id);
      bound(item);
      write(stage, folder, documents, item);
      setAll(item, FileState.WAITING);
      save(item);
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
        ((ObjectNode) file).put(FOLLOWS, true);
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

  /**
   * Writes and links the files; the staging folder is removed after every file was linked or the
   * write failed, and is left for the next start when the connector stops in between.
   */
  private void write(Path stage, Path folder, List<Document> documents, ObjectNode item)
      throws IOException {
    String id = item.path("id").asString();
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
        linker.link(destination, stage.resolve(document.name()));
        placed.add(destination);
        // Marked in staging, so that a start after a stop knows the file reached the folder even
        // when the program has deleted it since.
        Files.move(stage.resolve(document.name()), stage.resolve(document.name() + LINKED));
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
      // A key that leads to an item not placed is free, so the caller can retry with it.
      if (crossDevice(e)) {
        item.put("error", "folder_not_usable");
        save(item);
        throw new Refusal(
            503,
            "folder_not_usable",
            "the folder is on another mount than the staging folder; no file can be linked there",
            e);
      }
      item.put("error", e.getClass().getSimpleName());
      save(item);
      throw new Refusal(500, "write_failed", "item " + id + " could not be written", e);
    } finally {
      if (!stopped(placed, documents, item)) {
        removeStage(stage);
      }
    }
  }

  /** Whether the write ended neither with every file linked nor with the item marked not placed. */
  private static boolean stopped(List<Path> placed, List<Document> documents, ObjectNode item) {
    return placed.size() < documents.size()
        && !FileState.NOT_PLACED.json().equals(item.path(STATE).asString());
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
    boolean changed = false;
    Instant since =
        Instant.parse(item.path("created_at").asString())
            .truncatedTo(ChronoUnit.SECONDS)
            .minus(LOG_TOLERANCE);
    String folderName = Path.of(item.path("folder").asString()).getFileName().toString();
    boolean movedCounts = !Kind.PACKAGE.key().equals(item.path("kind").asString());
    String client = item.path("company").asString();
    Path folder = root.resolve(item.path("folder").asString());
    List<FileState> states = new ArrayList<>();
    for (JsonNode node : item.withArray("files")) {
      ObjectNode file = (ObjectNode) node;
      String name = file.path("name").asString();
      if (FileState.NOT_PLACED.json().equals(file.path(STATE).asString())) {
        continue;
      }
      Optional<ResultEntry> entry =
          read.latest(
                  client,
                  name,
                  folderName,
                  since,
                  until(file),
                  movedCounts,
                  refusalsFrom(item, file))
              .filter(e -> replacesStoredResult(file, e));
      entry.ifPresent(e -> record(file, e));
      if (entry.isPresent() && entry.get().outcome() == Outcome.REFUSED) {
        takeBackRefused(folder.resolve(name), file);
      }
      Optional<ResultEntry> problem =
          read.latestProblem(client, name, folderName, since, until(file));
      if (problem.isPresent()
          && !problem.get().time().toString().equals(file.path(PROBLEM).path("at").asString())) {
        ObjectNode noted = file.putObject(PROBLEM);
        noted.put("at", problem.get().time().toString());
        if (problem.get().reason() != null) {
          noted.put("details", problem.get().reason());
        }
        if (problem.get().code() != null) {
          noted.put("code", problem.get().code());
        }
        changed = true;
      }
      FileState state =
          file.has(RESULT_AT)
              ? FileState.ofJson(file.path(STATE).asString())
              : matches(folder.resolve(name), file)
                      || !movedCounts
                          && protocolDue(read, client, name, folderName, since, item, file)
                  ? FileState.WAITING
                  : FileState.GONE;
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

  /** A link across two mounts, which fails even on one file system (EXDEV). */
  static boolean crossDevice(IOException e) {
    return e instanceof FileSystemException failure
        && failure.getReason() != null
        && failure.getReason().contains("cross-device");
  }

  /**
   * For a file that follows an earlier file of the same name, a refusal stamped within the
   * tolerance after its placement may be the earlier file's; it is neither shown nor acted on.
   */
  private static Instant refusalsFrom(ObjectNode item, ObjectNode file) {
    return file.path(FOLLOWS).asBoolean() ? placed(item).plus(LOG_TOLERANCE) : null;
  }

  /**
   * Whether a package the program moved waits for its protocol line: up to {@link #PROTOCOL_WAIT}
   * after the move it is still waiting, not gone.
   */
  private boolean protocolDue(
      Results read,
      String client,
      String name,
      String folderName,
      Instant since,
      ObjectNode item,
      ObjectNode file) {
    // A decisive line would have been recorded as the file's result, so the line found is a move.
    return read.latest(client, name, folderName, since, until(file), true, refusalsFrom(item, file))
        .filter(e -> clock.instant().isBefore(e.time().plus(PROTOCOL_WAIT)))
        .isPresent();
  }

  private static Instant placed(ObjectNode item) {
    return Instant.parse(item.path("created_at").asString());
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
