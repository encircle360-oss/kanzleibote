package com.encircle360.oss.kanzleibote.web;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.yaml.snakeyaml.Yaml;
import tools.jackson.databind.JsonNode;

/**
 * Checks a JSON answer against a schema of connector/openapi.yaml: required properties present, no
 * property the schema does not name, enums and the basic types. Enough for the shapes of this
 * interface; no general JSON Schema validator.
 */
final class OpenApiSchema {

  private static final Map<String, Object> API = load();

  private OpenApiSchema() {}

  @SuppressWarnings("unchecked")
  private static Map<String, Object> load() {
    try {
      return new Yaml().load(Files.readString(Path.of(System.getProperty("kanzleibote.openapi"))));
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    }
  }

  /** The problems of the answer against the named schema; empty when it fits. */
  static List<String> problems(String schema, JsonNode answer) {
    List<String> problems = new ArrayList<>();
    check(ref("#/components/schemas/" + schema), answer, schema, problems);
    return problems;
  }

  @SuppressWarnings("unchecked")
  private static Map<String, Object> ref(String ref) {
    Object node = API;
    for (String part : ref.substring(2).split("/")) {
      node = ((Map<String, Object>) node).get(part);
    }
    return (Map<String, Object>) node;
  }

  @SuppressWarnings("unchecked")
  private static void check(
      Map<String, Object> schema, JsonNode value, String at, List<String> problems) {
    if (schema.containsKey("$ref")) {
      check(ref((String) schema.get("$ref")), value, at, problems);
      return;
    }
    if (schema.containsKey("anyOf")) {
      for (Object option : (List<Object>) schema.get("anyOf")) {
        List<String> found = new ArrayList<>();
        check((Map<String, Object>) option, value, at, found);
        if (found.isEmpty()) {
          return;
        }
      }
      problems.add(at + ": fits no option");
      return;
    }
    Object type = schema.get("type");
    if (type instanceof List<?> types && value.isNull() && types.contains("null")) {
      return;
    }
    if (schema.containsKey("enum")
        && !((List<Object>) schema.get("enum")).contains(value.asString())) {
      problems.add(at + ": " + value + " is not in the enum");
    }
    if (schema.containsKey("const")
        && !String.valueOf(schema.get("const")).equals(value.asString())) {
      problems.add(at + ": " + value + " is not " + schema.get("const"));
    }
    if ("object".equals(type) || schema.containsKey("properties")) {
      if (!value.isObject()) {
        problems.add(at + ": not an object");
        return;
      }
      Map<String, Object> properties =
          (Map<String, Object>) schema.getOrDefault("properties", Map.of());
      for (Object required : (List<Object>) schema.getOrDefault("required", List.of())) {
        if (!value.has((String) required)) {
          problems.add(at + ": " + required + " is missing");
        }
      }
      if (!properties.isEmpty()) {
        for (String name : value.propertyNames()) {
          if (!properties.containsKey(name)) {
            problems.add(at + ": " + name + " is not described");
          } else {
            check(
                (Map<String, Object>) properties.get(name),
                value.get(name),
                at + "." + name,
                problems);
          }
        }
      }
    } else if ("array".equals(type)) {
      if (!value.isArray()) {
        problems.add(at + ": not an array");
        return;
      }
      for (int i = 0; i < value.size(); i++) {
        check(
            (Map<String, Object>) schema.get("items"), value.get(i), at + "[" + i + "]", problems);
      }
    } else if ("string".equals(type) && !value.isString()) {
      problems.add(at + ": not a string");
    } else if ("integer".equals(type) && !value.isIntegralNumber()) {
      problems.add(at + ": not an integer");
    } else if ("boolean".equals(type) && !value.isBoolean()) {
      problems.add(at + ": not a boolean");
    }
  }
}
