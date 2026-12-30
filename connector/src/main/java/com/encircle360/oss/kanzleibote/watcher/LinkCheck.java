package com.encircle360.oss.kanzleibote.watcher;

import com.encircle360.oss.kanzleibote.company.Company;
import com.encircle360.oss.kanzleibote.delivery.Routing;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Map;
import java.util.TreeMap;
import java.util.TreeSet;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.health.contributor.Health;
import org.springframework.boot.health.contributor.HealthIndicator;
import org.springframework.stereotype.Component;

/**
 * The health component {@code links}: per allowed company the folders on its folder site into which
 * a file from the site's staging folder could not be hard-linked, judged without creating anything
 * in them: same device and writable. Always up, and not part of readiness: a company with such a
 * folder is refused with {@code folder_not_usable} for its folder kinds, every other company goes
 * on. The same device does not prove that a link works, as two mounts of one file system refuse it
 * too; placement then refuses with the same code. Checked at start, with the result in the log, and
 * then at most once a minute.
 */
@Component("links")
public class LinkCheck implements HealthIndicator, ApplicationRunner {

  /** The start of the name under which a site's staging folder that cannot be made is reported. */
  public static final String STAGING = "staging of ";

  private static final Logger LOG = LoggerFactory.getLogger(LinkCheck.class);
  static final Duration CACHE = Duration.ofMinutes(1);

  private final Routing routing;
  private final Clock clock;
  private Health last;
  private Instant checked = Instant.MIN;

  @Autowired
  public LinkCheck(Routing routing) {
    this(routing, Clock.systemUTC());
  }

  LinkCheck(Routing routing, Clock clock) {
    this.routing = routing;
    this.clock = clock;
  }

  @Override
  public void run(ApplicationArguments arguments) {
    Map<String, Map<String, String>> failed = failed();
    if (!failed.isEmpty()) {
      LOG.warn("files cannot be linked into these folders: {}", failed);
    }
  }

  /** The folders of a company that cannot take a file, with the reason; empty when all can. */
  public Map<String, String> problems(String company) {
    return failed().getOrDefault(company, Map.of());
  }

  @SuppressWarnings("unchecked")
  private Map<String, Map<String, String>> failed() {
    return (Map<String, Map<String, String>>) health().getDetails().get("failed");
  }

  @Override
  public synchronized Health health() {
    Instant now = clock.instant();
    if (last != null && now.isBefore(checked.plus(CACHE))) {
      return last;
    }
    Map<String, Map<String, String>> failed = new TreeMap<>();
    int folders = 0;
    for (Company company : routing.allowedFolders()) {
      Path staging = company.site().staging();
      try {
        Files.createDirectories(staging);
      } catch (IOException e) {
        failed
            .computeIfAbsent(company.key(), key -> new TreeMap<>())
            .put(STAGING + company.site().name(), e.getClass().getSimpleName());
        continue;
      }
      for (Path folder : new TreeSet<>(company.kinds().values())) {
        folders++;
        String problem = problem(staging, folder);
        if (problem != null) {
          failed
              .computeIfAbsent(company.key(), key -> new TreeMap<>())
              .put(folder.getFileName().toString(), problem);
        }
      }
    }
    last = Health.up().withDetail("folders", folders).withDetail("failed", failed).build();
    checked = now;
    return last;
  }

  /**
   * Why a file in staging could not be linked into the folder; null when it could. Nothing is
   * created in the folder, which the upload program watches: the staging folder and the folder must
   * be on the same device, and the folder must be writable for the connector.
   */
  static String problem(Path staging, Path folder) {
    return problem(staging, folder, path -> Files.getAttribute(path, "unix:dev"));
  }

  /** The device a path lies on. */
  @FunctionalInterface
  interface Device {
    Object of(Path path) throws IOException;
  }

  static String problem(Path staging, Path folder, Device device) {
    try {
      if (!device.of(staging).equals(device.of(folder))) {
        return "not on the file system of the staging folder";
      }
    } catch (IOException e) {
      return e.getClass().getSimpleName();
    }
    return Files.isWritable(folder) ? null : "not writable for the connector";
  }
}
