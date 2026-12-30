package com.encircle360.oss.kanzleibote.store;

import com.encircle360.oss.kanzleibote.check.Document;
import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.delivery.Mode;
import com.encircle360.oss.kanzleibote.delivery.Route;
import com.encircle360.oss.kanzleibote.folder.Site;
import com.encircle360.oss.kanzleibote.mail.MailOutcome;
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
 * Item records, the atomic placement of files into watched folders and the outbox of mail mode.
 * Records live below the root; each folder site has its own staging folder below its own root, on
 * the file system of its watched folders:
 *
 * <pre>
 * records/items/       one JSON record per item, of either mode
 * records/keys/        digest of company and idempotency key -> item id
 * records/latest/      digest of company, folder and name -> the latest item of that name
 * records/outbox/      the documents of mails not yet accepted or given up
 * site/.kanzleibote/staging/   files being written, never watched
 * </pre>
 *
 * <p>The records are the connector's own: folders 0700, files 0600, on a volume of their own.
 *
 * <pre>
 * </pre>
 *
 * <p>Folder mode: a file is written and synced in the staging folder, then hard-linked into the
 * watched folder: the program never sees a partly written file, and an existing file of the same
 * name is never replaced. Its state comes from the site's result log, for the item's company and
 * the file's name, from the second of the placement on. A result once read is kept, so that it
 * survives the rotation of the log; only a newer refusal or success replaces it. Without a result
 * the file is {@code waiting} while it is in its folder and {@code gone} after.
 *
 * <p>Mail mode: the item and a copy of each document are stored before the call returns; the outbox
 * sends one mail per document. An attempt is marked before the mail goes out, so that a restart
 * during an attempt never sends the mail a second time. Which company, kind and mode a call uses is
 * decided before, by {@code Routing}.
 */
public class ItemStore {

  private static final Pattern ITEM_ID = Pattern.compile("^[0-9a-f]{32}$");
  private static final JsonMapper JSON = JsonMapper.builder().build();
  private static final String STATE = "state";
  private static final String RESULT_AT = "result_at";
  private static final String UNTIL = "until";
  private static final String FOLLOWS = "follows_earlier";

  /** How long a moved package waits for the program's protocol line before it counts as gone. */
  static final Duration PROTOCOL_WAIT = Duration.ofMinutes(10);

  /** The suffix of a staging folder while it is being removed. */
  static final String REMOVING = ".removing";

  private static final String PROBLEM = "last_problem";
  private static final String KEY_DIGEST = "key_digest";

  /** The suffix of a staged file after it was linked into its folder. */
  static final String LINKED = ".linked";

  /** Log lines may be stamped up to this much before the placement, by a clock a little behind. */
  static final Duration LOG_TOLERANCE = Duration.ofSeconds(2);

  /** The longest wait between two attempts of a mail, however many attempts were made. */
  static final Duration MAX_BACKOFF = Duration.ofHours(6);

  private static final int SHARED_DIRECTORY = 02770;
  private static final Set<PosixFilePermission> SHARED_FILE =
      PosixFilePermissions.fromString("rw-rw----");
  private static final Set<PosixFilePermission> PRIVATE_FILE =
      PosixFilePermissions.fromString("rw-------");
  private static final Set<PosixFilePermission> PRIVATE_DIRECTORY =
      PosixFilePermissions.fromString("rwx------");
  private static final ResultLog NO_LOG = new ResultLog(null, java.time.ZoneOffset.UTC);
  private static final String MODE = "mode";
  private static final String ATTEMPT_STARTED = "attempt_started_at";
  private static final String NEXT_ATTEMPT = "next_attempt_at";

  private final Map<String, Site> sites;
  private final Clock clock;
  private final Path meta;
  private final Path items;
  private final Path keys;
  private final Path latest;
  private final Path outbox;
  private final Path byCompany;

  /**
   * One empty file per mailed item that still has a mail to send, so the outbox reads only those.
   */
  private final Path pending;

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
   * @param records the connector's own folder for records, keys, indexes and the outbox
   * @param sites the folder sites by name; empty when folder mode is off
   * @param clock the clock of placements and attempts
   */
  public ItemStore(Path records, List<Site> sites, Clock clock) {
    this.sites = new HashMap<>();
    sites.forEach(site -> this.sites.put(site.name(), site));
    this.clock = clock;
    this.meta = records.toAbsolutePath().normalize();
    this.items = meta.resolve("items");
    this.keys = meta.resolve("keys");
    this.latest = meta.resolve("latest");
    this.outbox = meta.resolve("outbox");
    this.byCompany = meta.resolve("companies");
    this.pending = meta.resolve("pending");
    try {
      for (Path directory : List.of(meta, items, keys, latest, outbox, byCompany, pending)) {
        if (!Files.isDirectory(directory)) {
          Files.createDirectories(directory);
        }
        if (!Files.getPosixFilePermissions(directory).equals(PRIVATE_DIRECTORY)) {
          Files.setPosixFilePermissions(directory, PRIVATE_DIRECTORY);
        }
      }
      reconcile();
    } catch (IOException e) {
      throw new UncheckedIOException("cannot open " + meta, e);
    }
  }

  private void reconcile() throws IOException {
    // Which staged files were linked into a watched folder (marked, or a link count of two) is read
    // before the staging folders go: a file that was linked may have been uploaded since.
    Map<String, Set<String>> linked = new HashMap<>();
    List<Path> stages = new ArrayList<>();
    for (Site site : sites.values()) {
      if (!Files.isDirectory(site.staging())) {
        continue;
      }
      try (Stream<Path> listed = Files.list(site.staging())) {
        stages.addAll(listed.toList());
      }
    }
    for (Path stage : stages) {
      if (stage.getFileName().toString().endsWith(REMOVING)) {
        // Removal starts only once a write is done, so its item had every file linked.
        continue;
      }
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
        if (!FileState.PLACING.json().equals(item.path(STATE).asString())) {
          continue;
        }
        if (Mode.MAIL.json().equals(item.path(MODE).asString())) {
          settleMail(item);
        } else {
          settle(item, linked.get(item.path("id").asString()));
        }
      }
    }
    // Only after every item is settled: a stop during this start finds the same staging again.
    // Staging folders no record names, left by a stop before the record was written, go too.
    for (Path stage : stages) {
      removeStage(stage);
    }
    // Copies a mail will never be sent from: their item has nothing left to send, or there is no
    // item, because the connector stopped before its record was written.
    try (Stream<Path> folders = Files.list(outbox)) {
      for (Path copies : folders.toList()) {
        if (!Files.exists(pending.resolve(copies.getFileName().toString()))) {
          try (Stream<Path> children = Files.list(copies)) {
            for (Path child : children.toList()) {
              Files.delete(child);
            }
          }
          Files.delete(copies);
        }
      }
    }
  }

  /**
   * Removes a staging folder. It is renamed first, so that a stop while its files are deleted never
   * leaves a folder that seems to hold files that were not linked.
   */
  private static void removeStage(Path stage) throws IOException {
    if (!stage.getFileName().toString().endsWith(REMOVING)) {
      Path renamed = stage.resolveSibling(stage.getFileName() + REMOVING);
      Files.move(stage, renamed, StandardCopyOption.ATOMIC_MOVE);
      stage = renamed;
    }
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
    Site site = sites.get(item.path("site").asString());
    List<FileState> states = new ArrayList<>();
    for (JsonNode node : item.withArray("files")) {
      ObjectNode file = (ObjectNode) node;
      String name = file.path("name").asString();
      boolean present =
          site != null
              && matches(site.root().resolve(item.path("folder").asString()).resolve(name), file);
      FileState state =
          present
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
   * Settles a mailed item a stop left while it was being queued: when its key was written, every
   * step before it was too, and its mails are sent; otherwise nothing was promised to the caller,
   * the item is not sent and its copies go.
   */
  private void settleMail(ObjectNode item) throws IOException {
    String id = item.path("id").asString();
    Path keyFile = keys.resolve(item.path(KEY_DIGEST).asString());
    boolean promised = Files.exists(keyFile) && id.equals(Files.readString(keyFile).strip());
    if (promised) {
      index(item);
      Files.write(pending.resolve(id), new byte[0]);
      setAll(item, FileState.SENDING);
      save(item);
      return;
    }
    setAll(item, FileState.NOT_SENT);
    item.put("error", "interrupted");
    finishMailItem(item);
  }

  private static void createShared(Path directory) throws IOException {
    if (!Files.isDirectory(directory)) {
      Files.createDirectories(directory);
      shareDirectory(directory);
    }
  }

  private Path keyFile(String company, String idempotencyKey) {
    return keys.resolve(
        Digests.sha256Hex((company + "\0" + idempotencyKey).getBytes(StandardCharsets.UTF_8)));
  }

  /**
   * The item the company created before with the key, when it was for the same request. A key is
   * free when it is damaged, leads to no item, to an item of another company or to one that was not
   * placed.
   */
  private Optional<Placed> existing(Path keyFile, String company, String requestDigest)
      throws IOException {
    if (!Files.exists(keyFile)) {
      return Optional.empty();
    }
    String id = Files.readString(keyFile).strip();
    if (!ITEM_ID.matcher(id).matches() || !Files.exists(items.resolve(id + ".json"))) {
      return Optional.empty();
    }
    ObjectNode item = load(id);
    if (!company.equals(item.path("company").asString())
        || FileState.NOT_PLACED.json().equals(item.path(STATE).asString())) {
      return Optional.empty();
    }
    if (!requestDigest.equals(item.path("request_digest").asString())) {
      throw new Refusal(
          409, "idempotency_conflict", "idempotency key was used for a different request");
    }
    return Optional.of(new Placed(refresh(item, new HashMap<>()), false));
  }

  private ObjectNode newItem(
      String company, Kind kind, Mode mode, List<Document> documents, String requestDigest) {
    ObjectNode item = JSON.createObjectNode();
    item.put("id", UUID.randomUUID().toString().replace("-", ""));
    item.put("company", company);
    item.put("kind", kind.key());
    item.put(MODE, mode.json());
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
    return item;
  }

  /**
   * Places the documents in the folder of a kind the company offers; returns the existing item when
   * the company used the key before for the same request.
   */
  public Placed place(
      String idempotencyKey, Route.Folder route, List<Document> documents, String requestDigest) {
    return place(idempotencyKey, route, documents, requestDigest, () -> {});
  }

  /**
   * Places like {@link #place(String, Route.Folder, List, String)}, running {@code beforeNew} only
   * when the key leads to no item, so that a retry of a placed item is answered even when the check
   * would refuse a new one.
   */
  public Placed place(
      String idempotencyKey,
      Route.Folder route,
      List<Document> documents,
      String requestDigest,
      Runnable beforeNew) {
    Path keyFile = keyFile(route.company(), idempotencyKey);
    Kind kind = route.kind();
    Site site = route.target().site();
    lock.lock();
    try {
      Optional<Placed> before = existing(keyFile, route.company(), requestDigest);
      if (before.isPresent()) {
        return before.get();
      }
      beforeNew.run();
      Path folder = route.folder();
      for (Document document : documents) {
        if (Files.exists(folder.resolve(document.name()))) {
          throw new Refusal(
              409, "name_in_use", document.name() + " is still waiting in " + kind.key());
        }
      }
      ObjectNode item = newItem(route.company(), kind, Mode.FOLDER, documents, requestDigest);
      item.put("site", site.name());
      item.put("folder", site.root().relativize(folder).toString());
      // The record and the key are on disk before anything is linked, so that a stop in between
      // leaves an item the next start can settle, and the key leads to it.
      createShared(site.staging().getParent());
      createShared(site.staging());
      Path stage = site.staging().resolve(item.path("id").asString());
      Files.createDirectory(stage);
      shareDirectory(stage);
      setAll(item, FileState.PLACING);
      save(item);
      index(item);
      writePrivately(keyFile, item.path("id").asString());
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
                          + item.path("site").asString()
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
    boolean done = false;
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
      done = true;
    } catch (FileAlreadyExistsException e) {
      // The record is saved before linked files go: if saving fails, the next start finds the
      // item placing with its staging folder and the links, and settles it from them.
      setAll(item, FileState.NOT_PLACED);
      item.put("error", "name_in_use");
      save(item);
      remove(placed);
      done = true;
      throw new Refusal(
          409, "name_in_use", "a file with the same name appeared in the target folder", e);
    } catch (IOException e) {
      setAll(item, FileState.NOT_PLACED);
      // A key that leads to an item not placed is free, so the caller can retry with it.
      item.put("error", crossDevice(e) ? "folder_not_usable" : e.getClass().getSimpleName());
      save(item);
      remove(placed);
      done = true;
      if (crossDevice(e)) {
        throw new Refusal(
            503,
            "folder_not_usable",
            "the folder is on another mount than the staging folder; no file can be linked there",
            e);
      }
      throw new Refusal(500, "write_failed", "item " + id + " could not be written", e);
    } finally {
      // Left for the next start when the write neither linked every file nor saved its failure.
      if (done) {
        removeStage(stage);
      }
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
          ? Optional.of(refresh(item, new HashMap<>()))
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
      Map<String, Results> read = new HashMap<>();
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
    Files.write(
        index.resolve(
            "0".repeat(15 - created.length()) + created + "-" + item.path("id").asString()),
        new byte[0]);
  }

  /**
   * Derives each file's state of a folder item from its site's result log and its watched folder;
   * the logs read are kept in {@code read} for the other items of the same call. A mailed item is
   * returned as the outbox left it.
   */
  ObjectNode refresh(ObjectNode item, Map<String, Results> read) {
    if (Mode.MAIL.json().equals(item.path(MODE).asString())
        || FileState.NOT_PLACED.json().equals(item.path(STATE).asString())
        || FileState.PLACING.json().equals(item.path(STATE).asString())) {
      return item;
    }
    Site site = sites.get(item.path("site").asString());
    Results results =
        read.computeIfAbsent(
            item.path("site").asString(), name -> (site == null ? NO_LOG : site.log()).read());
    Instant since =
        Instant.parse(item.path("created_at").asString())
            .truncatedTo(ChronoUnit.SECONDS)
            .minus(LOG_TOLERANCE);
    String folderName = Path.of(item.path("folder").asString()).getFileName().toString();
    boolean movedCounts = !Kind.PACKAGE.key().equals(item.path("kind").asString());
    String client = item.path("company").asString();
    Path folder = site == null ? null : site.root().resolve(item.path("folder").asString());
    boolean changed = false;
    List<FileState> states = new ArrayList<>();
    for (JsonNode node : item.withArray("files")) {
      ObjectNode file = (ObjectNode) node;
      String name = file.path("name").asString();
      if (FileState.NOT_PLACED.json().equals(file.path(STATE).asString())) {
        continue;
      }
      Optional<ResultEntry> entry =
          results
              .latest(
                  client,
                  name,
                  folderName,
                  since,
                  until(file),
                  movedCounts,
                  refusalsFrom(item, file))
              .filter(e -> replacesStoredResult(file, e));
      entry.ifPresent(e -> record(file, e));
      if (folder != null && entry.isPresent() && entry.get().outcome() == Outcome.REFUSED) {
        takeBackRefused(folder.resolve(name), file);
      }
      Optional<ResultEntry> problem =
          results.latestProblem(client, name, folderName, since, until(file));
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
              : folder != null && matches(folder.resolve(name), file)
                      || !movedCounts
                          && protocolDue(results, client, name, folderName, since, item, file)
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

  /** A link across two mounts, which fails even on one file system (EXDEV). */
  static boolean crossDevice(IOException e) {
    return e instanceof FileSystemException failure
        && failure.getReason() != null
        && failure.getReason().contains("cross-device");
  }

  private static Instant until(ObjectNode file) {
    return file.has(UNTIL)
        ? Instant.parse(file.path(UNTIL).asString())
            .truncatedTo(ChronoUnit.SECONDS)
            .minus(LOG_TOLERANCE)
        : null;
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
   * Stores the item and a copy of each document for the outbox, one mail per document; returns the
   * existing item when the company used the key before for the same request, so that a repeated
   * call never sends a second mail.
   */
  public Placed queueMail(
      String idempotencyKey, Route.Mail route, List<Document> documents, String requestDigest) {
    Path keyFile = keyFile(route.company(), idempotencyKey);
    lock.lock();
    try {
      Optional<Placed> before = existing(keyFile, route.company(), requestDigest);
      if (before.isPresent()) {
        return before.get();
      }
      ObjectNode item = newItem(route.company(), route.kind(), Mode.MAIL, documents, requestDigest);
      String id = item.path("id").asString();
      Path copies = outbox.resolve(id);
      Files.createDirectory(copies);
      Files.setPosixFilePermissions(copies, PRIVATE_DIRECTORY);
      for (Document document : documents) {
        Path copy = copies.resolve(document.name());
        try (var in = document.content().open()) {
          Files.copy(in, copy);
        }
        Files.setPosixFilePermissions(copy, PRIVATE_FILE);
        sync(copy);
      }
      sync(copies);
      String now = clock.instant().toString();
      for (JsonNode file : item.withArray("files")) {
        ((ObjectNode) file).put("attempts", 0).put(NEXT_ATTEMPT, now);
      }
      // Record, index and key first, the mark that makes the outbox send last: a stop in between
      // leaves an item the next start either sends (its key was written) or drops (it was not).
      item.put(KEY_DIGEST, keyFile.getFileName().toString());
      setAll(item, FileState.PLACING);
      save(item);
      index(item);
      writePrivately(keyFile, id);
      Files.write(pending.resolve(id), new byte[0]);
      setAll(item, FileState.SENDING);
      save(item);
      return new Placed(item, true);
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    } finally {
      lock.unlock();
    }
  }

  /** The files of mailed items that wait for an attempt and whose time has come. */
  public List<MailTask> dueMail() {
    Instant now = clock.instant();
    List<MailTask> due = new ArrayList<>();
    lock.lock();
    try {
      for (ObjectNode item : mailItems()) {
        String id = item.path("id").asString();
        for (JsonNode file : item.withArray("files")) {
          boolean sending = FileState.SENDING.json().equals(file.path(STATE).asString());
          if (sending
              && !file.has(ATTEMPT_STARTED)
              && !Instant.parse(file.path(NEXT_ATTEMPT).asString()).isAfter(now)) {
            String name = file.path("name").asString();
            due.add(
                new MailTask(
                    id,
                    item.path("company").asString(),
                    item.path("kind").asString(),
                    name,
                    file.path("attempts").asInt(),
                    outbox.resolve(id).resolve(name)));
          }
        }
      }
      return due;
    } finally {
      lock.unlock();
    }
  }

  /** Marks the attempt as begun before the mail goes out. */
  public void startAttempt(MailTask task) {
    updateMailFile(task, file -> file.put(ATTEMPT_STARTED, clock.instant().toString()));
  }

  /**
   * Records what the server said. An accepted mail is done; a 5xx refusal is final; a 4xx refusal
   * or no reply is tried again after the backoff, doubled after each attempt, until the attempts
   * are used up.
   */
  public void finishAttempt(MailTask task, MailOutcome outcome, int maxAttempts, Duration backoff) {
    Instant now = clock.instant();
    int attempts = task.attempts() + 1;
    updateMailFile(
        task,
        file -> {
          file.remove(List.of(ATTEMPT_STARTED, NEXT_ATTEMPT, "reply_code", "reply", "reason"));
          file.put("attempts", attempts);
          FileState state;
          switch (outcome) {
            case MailOutcome.Accepted accepted -> {
              state = FileState.ACCEPTED;
              file.put("accepted_at", now.truncatedTo(ChronoUnit.SECONDS).toString());
            }
            case MailOutcome.Refused refused -> {
              file.put("reply_code", refused.code());
              file.put("reply", refused.text());
              state =
                  refused.transientFailure() && attempts < maxAttempts
                      ? FileState.SENDING
                      : FileState.FAILED;
            }
            case MailOutcome.NotReached notReached -> {
              file.put("reason", notReached.reason());
              state = attempts < maxAttempts ? FileState.SENDING : FileState.NOT_SENT;
            }
          }
          if (state == FileState.SENDING) {
            Duration wait = backoff.multipliedBy(1L << Math.min(attempts - 1, 20));
            file.put(
                NEXT_ATTEMPT,
                now.plus(wait.compareTo(MAX_BACKOFF) > 0 ? MAX_BACKOFF : wait).toString());
          }
          file.put(STATE, state.json());
        });
  }

  /**
   * Marks every attempt that a stop interrupted: whether its mail was accepted is not known, so it
   * is never sent again.
   */
  public void interruptOpenAttempts() {
    lock.lock();
    try {
      for (ObjectNode item : mailItems()) {
        boolean changed = false;
        for (JsonNode node : item.withArray("files")) {
          ObjectNode file = (ObjectNode) node;
          if (file.has(ATTEMPT_STARTED)) {
            file.remove(List.of(ATTEMPT_STARTED, NEXT_ATTEMPT));
            file.put(STATE, FileState.INTERRUPTED.json());
            file.put(
                "reason",
                "the connector stopped during the attempt; whether the server accepted the mail is"
                    + " not known");
            changed = true;
          }
        }
        if (changed) {
          finishMailItem(item);
        }
      }
    } finally {
      lock.unlock();
    }
  }

  private void updateMailFile(MailTask task, java.util.function.Consumer<ObjectNode> change) {
    lock.lock();
    try {
      ObjectNode item = load(task.item());
      for (JsonNode file : item.withArray("files")) {
        if (task.file().equals(file.path("name").asString())) {
          change.accept((ObjectNode) file);
        }
      }
      finishMailItem(item);
    } finally {
      lock.unlock();
    }
  }

  /** Sets the item's state, drops the copies of files that are done, and saves it. */
  private void finishMailItem(ObjectNode item) {
    List<FileState> states = new ArrayList<>();
    Path copies = outbox.resolve(item.path("id").asString());
    for (JsonNode file : item.withArray("files")) {
      FileState state = FileState.ofJson(file.path(STATE).asString());
      states.add(state);
      if (state != FileState.SENDING) {
        copies.resolve(file.path("name").asString()).toFile().delete();
      }
    }
    if (!states.contains(FileState.SENDING)) {
      copies.toFile().delete();
      pending.resolve(item.path("id").asString()).toFile().delete();
    }
    item.put(STATE, aggregate(states).json());
    save(item);
  }

  /** The mailed items that still have a mail to send, from the pending index. */
  private List<ObjectNode> mailItems() {
    try (Stream<Path> files = Files.list(pending)) {
      return files.map(p -> load(p.getFileName().toString())).toList();
    } catch (IOException e) {
      throw new UncheckedIOException(e);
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
    sync(temporary);
    Files.move(
        temporary, target, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    sync(target.getParent());
  }

  /** Forces a file or a folder to the disk. */
  private static void sync(Path path) throws IOException {
    try (FileChannel channel =
        FileChannel.open(
            path, Files.isDirectory(path) ? StandardOpenOption.READ : StandardOpenOption.WRITE)) {
      channel.force(true);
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
