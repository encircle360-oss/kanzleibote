package com.encircle360.oss.kanzleibote.watcher;

import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.company.Company;
import com.encircle360.oss.kanzleibote.config.KanzleiboteProperties;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import org.springframework.boot.health.contributor.Health;
import org.springframework.boot.health.contributor.HealthIndicator;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * The health component {@code watcher}: whether the program runs, whether a sign-in is stored and
 * an estimate of when it ends, the desktop's setup state, the allowed companies that have a folder
 * with their kinds and folder names, and the allowed companies without a folder. Up while the
 * program runs; liveness and readiness do not depend on it.
 */
@Component("watcher")
public class WatcherHealthIndicator implements HealthIndicator {

  private static final JsonMapper JSON = JsonMapper.builder().build();

  private final KanzleiboteProperties.Watcher watcher;
  private final Companies companies;

  public WatcherHealthIndicator(KanzleiboteProperties properties, Companies companies) {
    this.watcher = properties.watcher();
    this.companies = companies;
  }

  @Override
  public Health health() {
    List<Long> pids = ProcessScan.pids(watcher.proc(), watcher.processName());
    Health.Builder health = pids.isEmpty() ? Health.down() : Health.up();
    health.withDetail("running", !pids.isEmpty());
    health.withDetail("pids", pids);
    health.withDetail("session", session());
    health.withDetail("setup", setup());
    Map<String, Map<String, String>> allowed = new TreeMap<>();
    for (Company company : companies.discover().companies().values()) {
      if (companies.allowedKeys().contains(company.key())) {
        Map<String, String> kinds = new LinkedHashMap<>();
        company
            .kinds()
            .forEach((kind, folder) -> kinds.put(kind.key(), folder.getFileName().toString()));
        allowed.put(company.key(), kinds);
      }
    }
    health.withDetail("companies", allowed);
    health.withDetail("missingCompanies", companies.missing());
    return health.build();
  }

  private Map<String, Object> session() {
    JsonNode status = read("session.json");
    Map<String, Object> session = new LinkedHashMap<>();
    if (status == null) {
      session.put("signedIn", null);
      session.put("basis", "no session.json from the desktop yet");
      return session;
    }
    int entries = status.path("credentialEntries").asInt(0);
    String written = status.path("credentialWrittenAt").asString(null);
    session.put("signedIn", entries > 0);
    session.put("credentialEntries", entries);
    session.put("credentialWrittenAt", written);
    session.put(
        "estimatedSessionEnd",
        written == null
            ? null
            : Instant.parse(written)
                .plus(Duration.ofDays(watcher.sessionDays()))
                .truncatedTo(ChronoUnit.SECONDS)
                .toString());
    session.put("statusUpdatedAt", status.path("updatedAt").asString(null));
    session.put(
        "basis",
        "credential entries in the Wine registry as reported by the desktop; end = last write"
            + " + session days");
    return session;
  }

  private Map<String, Object> setup() {
    JsonNode status = read("setup.json");
    Map<String, Object> setup = new LinkedHashMap<>();
    setup.put("state", status == null ? "unknown" : status.path("state").asString("unknown"));
    if (status != null) {
      setup.put("message", status.path("message").asString(""));
    }
    return setup;
  }

  private JsonNode read(String name) {
    if (watcher.status() == null) {
      return null;
    }
    Path file = watcher.status().resolve(name);
    try {
      return Files.isRegularFile(file) ? JSON.readTree(Files.readString(file)) : null;
    } catch (IOException | RuntimeException e) {
      return null;
    }
  }
}
