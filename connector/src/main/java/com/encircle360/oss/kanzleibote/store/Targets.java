package com.encircle360.oss.kanzleibote.store;

import com.encircle360.oss.kanzleibote.result.ClientNumber;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.TreeMap;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * The mapping of targets to watched folders and clients, from {@code targets.json}:
 *
 * <pre>
 * {"invoice-in": {"folder": "belege/1001-1/Rechnungseingang", "client": "1001-1"}, …}
 * </pre>
 *
 * <p>A target is usable when its folder exists below the documents root, outside the reserved
 * folders, and it names its client. Every other entry is refused with a reason, which the health
 * output shows.
 *
 * @param usable the targets files may be placed in
 * @param refused the entries that cannot be used, with the reason
 */
public record Targets(Map<Target, TargetFolder> usable, Map<String, String> refused) {

  private static final JsonMapper JSON = JsonMapper.builder().build();
  private static final String WHOLE = "targets.json";

  /** Reads the mapping; no file yet means no targets and no complaint. */
  public static Targets read(Path file, Path root, List<Path> reserved) {
    Map<Target, TargetFolder> usable = new EnumMap<>(Target.class);
    Map<String, String> refused = new TreeMap<>();
    if (!Files.isRegularFile(file)) {
      return new Targets(usable, refused);
    }
    JsonNode mapping;
    try {
      mapping = JSON.readTree(Files.readString(file));
    } catch (IOException | JacksonException e) {
      refused.put(WHOLE, "is not valid JSON");
      return new Targets(usable, refused);
    }
    if (!mapping.isObject()) {
      refused.put(WHOLE, "must be a JSON object");
      return new Targets(usable, refused);
    }
    for (Map.Entry<String, JsonNode> entry : mapping.properties()) {
      Optional<Target> target = Target.ofKey(entry.getKey());
      String problem =
          target.isEmpty() ? "is no known target" : problem(entry.getValue(), root, reserved);
      if (problem != null) {
        refused.put(entry.getKey(), problem);
        continue;
      }
      usable.put(
          target.get(),
          new TargetFolder(
              folder(entry.getValue(), root),
              ClientNumber.normalise(entry.getValue().path("client").asString()).orElseThrow()));
    }
    return new Targets(usable, refused);
  }

  private static String problem(JsonNode value, Path root, List<Path> reserved) {
    if (!value.isObject()) {
      return "needs an object with folder and client";
    }
    if (!value.path("folder").isString()) {
      return "names no folder";
    }
    if (!value.path("client").isString()) {
      return "names no client";
    }
    if (ClientNumber.normalise(value.path("client").asString()).isEmpty()) {
      return "client must be adviser-client, such as 1001-1";
    }
    Path folder = folder(value, root);
    boolean inside = folder.startsWith(root) && !folder.equals(root);
    if (!inside || reserved.stream().anyMatch(folder::startsWith)) {
      return "folder is outside the documents folder or reserved";
    }
    return Files.isDirectory(folder) ? null : "folder does not exist";
  }

  private static Path folder(JsonNode value, Path root) {
    return root.resolve(value.path("folder").asString()).normalize();
  }
}
