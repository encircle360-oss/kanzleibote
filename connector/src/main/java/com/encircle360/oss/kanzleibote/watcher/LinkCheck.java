package com.encircle360.oss.kanzleibote.watcher;

import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.company.Company;
import com.encircle360.oss.kanzleibote.store.ItemStore;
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
 * The health component {@code links}, part of readiness: whether a file in the staging folder could
 * be hard-linked into every folder of every allowed company, judged without creating anything in
 * those folders: same device and writable. Placement depends on it; when the staging folder and a
 * company folder are on different file systems or mounts, the connector is not ready, and the
 * component names each folder and the reason. It is checked at start, with the result in the log,
 * and then at most once a minute.
 */
@Component("links")
public class LinkCheck implements HealthIndicator, ApplicationRunner {

  private static final Logger LOG = LoggerFactory.getLogger(LinkCheck.class);
  static final Duration CACHE = Duration.ofMinutes(1);

  private final Companies companies;
  private final ItemStore store;
  private final Clock clock;
  private Health last;
  private Instant checked = Instant.MIN;

  @Autowired
  public LinkCheck(Companies companies, ItemStore store) {
    this(companies, store, Clock.systemUTC());
  }

  LinkCheck(Companies companies, ItemStore store, Clock clock) {
    this.companies = companies;
    this.store = store;
    this.clock = clock;
  }

  @Override
  public void run(ApplicationArguments arguments) {
    Health health = health();
    if (!health.getStatus().equals(org.springframework.boot.health.contributor.Status.UP)) {
      LOG.warn("files cannot be linked into these folders: {}", health.getDetails().get("failed"));
    }
  }

  @Override
  public synchronized Health health() {
    Instant now = clock.instant();
    if (last != null && now.isBefore(checked.plus(CACHE))) {
      return last;
    }
    Map<String, String> failed = new TreeMap<>();
    int folders = 0;
    for (Company company : companies.discover().companies().values()) {
      if (!companies.allowedKeys().contains(company.key())) {
        continue;
      }
      for (Path folder : new TreeSet<>(company.kinds().values())) {
        folders++;
        String problem = problem(store.staging(), folder);
        if (problem != null) {
          failed.put(company.key() + "/" + folder.getFileName(), problem);
        }
      }
    }
    last =
        (failed.isEmpty() ? Health.up() : Health.down())
            .withDetail("folders", folders)
            .withDetail("failed", failed)
            .build();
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
