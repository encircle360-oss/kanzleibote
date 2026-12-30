package com.encircle360.oss.kanzleibote.store;

import com.encircle360.oss.kanzleibote.check.Document;
import com.encircle360.oss.kanzleibote.check.Refusal;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.EnumMap;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.locks.ReentrantLock;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/**
 * Item records and the atomic placement of files into watched folders. Layout below the documents
 * root, one file system shared with the desktop program:
 *
 * <pre>
 * root/belege/...            client folders with document-type subfolders, made and watched by the program
 * root/archiv/               the program's archive folder
 * root/.kanzleibote/targets.json  target -> watched folder, relative to root
 * root/.kanzleibote/staging/      files being written, never watched
 * root/.kanzleibote/items/        one JSON record per item
 * root/.kanzleibote/keys/         idempotency key digest -> item id
 * </pre>
 *
 * <p>A file is written and synced in the staging folder, then hard-linked into the watched folder:
 * the program never sees a partly written file, and an existing file of the same name is never
 * replaced. A target without an entry in targets.json is refused, so nothing is placed before the
 * folders exist in the program and are mapped.
 */
public class ItemStore {

  private static final Pattern ITEM_ID = Pattern.compile("^[0-9a-f]{32}$");
  private static final JsonMapper JSON = JsonMapper.builder().build();

  private final Path root;
  private final Path archive;
  private final Path logDirectory;
  private final Path meta;
  private final Path staging;
  private final Path items;
  private final Path keys;
  private final Path targetsFile;
  private final ReentrantLock lock = new ReentrantLock();

  public ItemStore(Path root, Path archive, Path logDirectory) {
    this.root = root.toAbsolutePath().normalize();
    this.archive = archive.toAbsolutePath().normalize();
    this.logDirectory = logDirectory;
    this.meta = this.root.resolve(".kanzleibote");
    this.staging = meta.resolve("staging");
    this.items = meta.resolve("items");
    this.keys = meta.resolve("keys");
    this.targetsFile = meta.resolve("targets.json");
    try {
      for (Path directory : List.of(staging, items, keys)) {
        Files.createDirectories(directory);
      }
    } catch (IOException e) {
      throw new UncheckedIOException("cannot create " + meta, e);
    }
  }

  public Path root() {
    return root;
  }

  public Path targetsFile() {
    return targetsFile;
  }

  /** The configured targets whose folder exists inside the root and outside reserved folders. */
  public Map<Target, Path> targets() {
    Map<Target, Path> result = new EnumMap<>(Target.class);
    JsonNode mapping;
    try {
      mapping = JSON.readTree(Files.readString(targetsFile));
    } catch (IOException | JacksonException e) {
      return result;
    }
    for (Map.Entry<String, JsonNode> entry : mapping.properties()) {
      Optional<Target> target = Target.ofKey(entry.getKey());
      if (target.isEmpty() || !entry.getValue().isString()) {
        continue;
      }
      Path folder = root.resolve(entry.getValue().asString()).normalize();
      boolean inside = folder.startsWith(root) && !folder.equals(root);
      boolean reserved = folder.startsWith(meta) || folder.startsWith(archive);
      if (inside && !reserved && Files.isDirectory(folder)) {
        result.put(target.get(), folder);
      }
    }
    return result;
  }

  private Path watched(Target target) {
    Path folder = targets().get(target);
    if (folder == null) {
      throw new Refusal(
          503, "target_not_configured", "target " + target.key() + " has no watched folder yet");
    }
    return folder;
  }

  public Placed place(
      String idempotencyKey, Target target, List<Document> documents, String requestDigest) {
    Path keyFile = keys.resolve(sha256Hex(idempotencyKey.getBytes(StandardCharsets.UTF_8)));
    lock.lock();
    try {
      if (Files.exists(keyFile)) {
        ObjectNode item = load(Files.readString(keyFile).strip());
        if (!requestDigest.equals(item.path("request_digest").asString())) {
          throw new Refusal(
              409, "idempotency_conflict", "idempotency key was used for a different request");
        }
        return new Placed(refresh(item), false);
      }
      Path folder = watched(target);
      for (Document document : documents) {
        if (Files.exists(folder.resolve(document.name()))) {
          throw new Refusal(
              409, "name_in_use", document.name() + " is still waiting in " + target.key());
        }
      }
      String id = UUID.randomUUID().toString().replace("-", "");
      ObjectNode item = JSON.createObjectNode();
      item.put("id", id);
      item.put("target", target.key());
      item.put("folder", root.relativize(folder).toString());
      item.put("created_at", now());
      item.put("request_digest", requestDigest);
      ArrayNode files = item.putArray("files");
      for (Document document : documents) {
        files
            .addObject()
            .put("name", document.name())
            .put("size", document.data().length)
            .put("sha256", sha256Hex(document.data()))
            .put("state", "staging");
      }
      write(id, folder, documents, item);
      setAll(item, "waiting");
      save(item);
      Files.writeString(keyFile, id);
      return new Placed(item, true);
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    } finally {
      lock.unlock();
    }
  }

  private void write(String id, Path folder, List<Document> documents, ObjectNode item)
      throws IOException {
    Path stage = staging.resolve(id);
    Files.createDirectory(stage);
    List<Path> placed = new ArrayList<>();
    try {
      for (Document document : documents) {
        Path file = stage.resolve(document.name());
        Files.write(file, document.data(), StandardOpenOption.CREATE_NEW);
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
      setAll(item, "failed");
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

  public Optional<ObjectNode> get(String id) {
    if (!ITEM_ID.matcher(id).matches() || !Files.exists(items.resolve(id + ".json"))) {
      return Optional.empty();
    }
    lock.lock();
    try {
      return Optional.of(refresh(load(id)));
    } finally {
      lock.unlock();
    }
  }

  public List<ObjectNode> list(int limit) {
    lock.lock();
    try (Stream<Path> files = Files.list(items)) {
      List<Path> recent =
          files
              .filter(p -> p.getFileName().toString().endsWith(".json"))
              .sorted(Comparator.comparing(ItemStore::modified).reversed())
              .limit(limit)
              .toList();
      List<ObjectNode> result = new ArrayList<>();
      for (Path path : recent) {
        String name = path.getFileName().toString();
        result.add(refresh(load(name.substring(0, name.length() - 5))));
      }
      return result;
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    } finally {
      lock.unlock();
    }
  }

  /** Derives each file's state from what the program did with it. */
  ObjectNode refresh(ObjectNode item) {
    if ("failed".equals(item.path("state").asString())) {
      return item;
    }
    boolean changed = false;
    List<String> states = new ArrayList<>();
    for (JsonNode node : item.withArray("files")) {
      ObjectNode file = (ObjectNode) node;
      String state = file.path("state").asString();
      if (!List.of("archived", "gone").contains(state)) {
        String observed = observe(item.path("folder").asString(), file);
        if (!observed.equals(state)) {
          file.put("state", observed);
          file.put("observed_at", now());
          state = observed;
          changed = true;
        }
      }
      states.add(state);
    }
    String aggregate = aggregate(states);
    if (!aggregate.equals(item.path("state").asString())) {
      item.put("state", aggregate);
      changed = true;
    }
    if (changed) {
      save(item);
    }
    return item;
  }

  private String observe(String folder, ObjectNode file) {
    if (matches(root.resolve(folder).resolve(file.path("name").asString()), file)) {
      return "waiting";
    }
    if (inArchive(file)) {
      return "archived";
    }
    if (mentionedInLog(file.path("name").asString())) {
      return "taken";
    }
    return "gone";
  }

  /** The program may rename or nest archived files, so the archive is searched by content. */
  private boolean inArchive(ObjectNode file) {
    if (!Files.isDirectory(archive)) {
      return false;
    }
    try (Stream<Path> candidates = Files.walk(archive)) {
      return candidates.filter(Files::isRegularFile).anyMatch(p -> matches(p, file));
    } catch (IOException | UncheckedIOException e) {
      return false;
    }
  }

  private boolean mentionedInLog(String name) {
    if (logDirectory == null || !Files.isDirectory(logDirectory)) {
      return false;
    }
    byte[] needle = name.getBytes(StandardCharsets.UTF_8);
    try (DirectoryStream<Path> logs = Files.newDirectoryStream(logDirectory, "*.log")) {
      for (Path log : logs) {
        if (contains(Files.readAllBytes(log), needle)) {
          return true;
        }
      }
    } catch (IOException e) {
      return false;
    }
    return false;
  }

  private static boolean contains(byte[] haystack, byte[] needle) {
    outer:
    for (int i = 0; i + needle.length <= haystack.length; i++) {
      for (int j = 0; j < needle.length; j++) {
        if (haystack[i + j] != needle[j]) {
          continue outer;
        }
      }
      return true;
    }
    return false;
  }

  private static boolean matches(Path path, ObjectNode file) {
    try {
      return Files.isRegularFile(path)
          && Files.size(path) == file.path("size").asLong()
          && sha256Hex(Files.readAllBytes(path)).equals(file.path("sha256").asString());
    } catch (IOException e) {
      return false;
    }
  }

  static String aggregate(List<String> states) {
    if (states.contains("failed")) {
      return "failed";
    }
    if (states.contains("waiting") || states.contains("staging")) {
      return "waiting";
    }
    if (states.stream().allMatch("archived"::equals)) {
      return "archived";
    }
    if (states.stream().allMatch("gone"::equals)) {
      return "gone";
    }
    return "taken";
  }

  private static void setAll(ObjectNode item, String state) {
    item.put("state", state);
    for (JsonNode file : item.withArray("files")) {
      ((ObjectNode) file).put("state", state);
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
      Files.move(
          temporary,
          items.resolve(id + ".json"),
          StandardCopyOption.REPLACE_EXISTING,
          StandardCopyOption.ATOMIC_MOVE);
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    }
  }

  private static void remove(List<Path> paths) {
    for (Path path : paths) {
      try {
        Files.deleteIfExists(path);
      } catch (IOException e) {
        // The placement failed already; a link that cannot be removed shows as waiting.
      }
    }
  }

  private static Instant modified(Path path) {
    try {
      return Files.getLastModifiedTime(path).toInstant();
    } catch (IOException e) {
      return Instant.EPOCH;
    }
  }

  private static String now() {
    return Instant.now().truncatedTo(ChronoUnit.SECONDS).toString();
  }

  static String sha256Hex(byte[] data) {
    try {
      return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(data));
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException(e);
    }
  }
}
