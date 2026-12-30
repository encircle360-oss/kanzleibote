package com.encircle360.oss.kanzleibote.watcher;

import com.encircle360.oss.kanzleibote.folder.Site;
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
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.health.contributor.Health;
import org.springframework.boot.health.contributor.HealthIndicator;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * The health component {@code watcher}, with folder mode only: per folder site whether its upload
 * program runs (when the connector shares the desktop's PID namespace), whether a sign-in is stored
 * and an estimate of when it ends, and the desktop's setup state. Down while a site's program does
 * not run; a site without a process check shows only its status files. Liveness and readiness do
 * not depend on it.
 */
@Component("watcher")
@ConditionalOnProperty(
    name = "kanzleibote.modes.folder.enabled",
    havingValue = "true",
    matchIfMissing = true)
public class WatcherHealthIndicator implements HealthIndicator {

  private static final JsonMapper JSON = JsonMapper.builder().build();

  private final List<Site> sites;

  public WatcherHealthIndicator(List<Site> sites) {
    this.sites = sites;
  }

  @Override
  public Health health() {
    boolean up = true;
    Map<String, Object> details = new TreeMap<>();
    for (Site site : sites) {
      Map<String, Object> detail = new LinkedHashMap<>();
      if (site.proc() != null) {
        List<Long> pids = ProcessScan.pids(site.proc(), site.processName());
        up &= !pids.isEmpty();
        detail.put("running", !pids.isEmpty());
        detail.put("pids", pids);
      } else {
        detail.put("running", null);
      }
      detail.put("session", session(site));
      detail.put("setup", setup(site));
      details.put(site.name(), detail);
    }
    return (up ? Health.up() : Health.down()).withDetail("sites", details).build();
  }

  private static Map<String, Object> session(Site site) {
    JsonNode status = read(site, "session.json");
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
                .plus(Duration.ofDays(site.sessionDays()))
                .truncatedTo(ChronoUnit.SECONDS)
                .toString());
    session.put("statusUpdatedAt", status.path("updatedAt").asString(null));
    session.put(
        "basis",
        "credential entries in the Wine registry as reported by the desktop; end = last write"
            + " + session days");
    return session;
  }

  private static Map<String, Object> setup(Site site) {
    JsonNode status = read(site, "setup.json");
    Map<String, Object> setup = new LinkedHashMap<>();
    setup.put("state", status == null ? "unknown" : status.path("state").asString("unknown"));
    if (status != null) {
      setup.put("message", status.path("message").asString(""));
    }
    return setup;
  }

  private static JsonNode read(Site site, String name) {
    if (site.status() == null) {
      return null;
    }
    Path file = site.status().resolve(name);
    try {
      return Files.isRegularFile(file) ? JSON.readTree(Files.readString(file)) : null;
    } catch (IOException | RuntimeException e) {
      return null;
    }
  }
}
