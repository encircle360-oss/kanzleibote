package com.encircle360.oss.kanzleibote.web;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.store.FileState;
import java.io.IOException;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.yaml.snakeyaml.Yaml;

/** connector/openapi.yaml describes the routes, states and targets the code has. */
class OpenApiTest {

  private static Map<String, Object> api;

  @BeforeAll
  static void read() throws IOException {
    api = new Yaml().load(Files.readString(Path.of(System.getProperty("kanzleibote.openapi"))));
  }

  @SuppressWarnings("unchecked")
  private static Map<String, Object> map(Object node, String... keys) {
    Object current = node;
    for (String key : keys) {
      current = ((Map<String, Object>) current).get(key);
    }
    return (Map<String, Object>) current;
  }

  @Test
  void describesEveryRouteOfTheInterfaceAndNoOther() {
    Set<String> routes = new TreeSet<>();
    for (Method method : ItemController.class.getDeclaredMethods()) {
      GetMapping get = method.getAnnotation(GetMapping.class);
      PostMapping post = method.getAnnotation(PostMapping.class);
      if (get != null) {
        Arrays.stream(get.value()).forEach(path -> routes.add("get " + path));
      }
      if (post != null) {
        Arrays.stream(post.value()).forEach(path -> routes.add("post " + path));
      }
    }
    Set<String> described = new TreeSet<>();
    map(api, "paths")
        .forEach((path, operations) -> {
          if (path.startsWith("/v1")) {
            map(operations).keySet().forEach(method -> described.add(method + " " + path));
          }
        });

    assertThat(described).isEqualTo(routes);
  }

  @Test
  void namesTheStatesKindsAndRefusalsOfTheCode() {
    assertThat(map(api, "components", "schemas", "State").get("enum"))
        .isEqualTo(Arrays.stream(FileState.values()).map(FileState::json).toList());
    assertThat(map(api, "components", "schemas", "Kind").get("enum"))
        .isEqualTo(Arrays.stream(Kind.values()).map(Kind::key).toList());
  }

  @Test
  @SuppressWarnings("unchecked")
  void namesEveryRefusalCodeOfTheCode() throws IOException {
    Set<String> used = new TreeSet<>(Set.of("unauthorized", "internal_error"));
    java.util.regex.Pattern code =
        java.util.regex.Pattern.compile("new Refusal\\(\\s*\\d+,\\s*\"([a-z_]+)\"");
    try (var sources = Files.walk(Path.of("src/main/java"))) {
      for (Path source : sources.filter(p -> p.toString().endsWith(".java")).toList()) {
        java.util.regex.Matcher matcher = code.matcher(Files.readString(source));
        while (matcher.find()) {
          used.add(matcher.group(1));
        }
      }
    }
    Map<String, Object> error = map(api, "components", "schemas", "Refusal", "properties", "error");
    List<Object> options = (List<Object>) error.get("anyOf");
    assertThat(new TreeSet<>((List<String>) ((Map<String, Object>) options.get(0)).get("enum")))
        .isEqualTo(used);
  }

  @Test
  void carriesTheNumberOfTheInterface() {
    assertThat(map(api, "info").get("version")).isEqualTo(String.valueOf(ItemController.INTERFACE));
    assertThat(
            map(api, "components", "schemas", "Description", "properties", "interface")
                .get("const"))
        .isEqualTo(ItemController.INTERFACE);
  }
}
