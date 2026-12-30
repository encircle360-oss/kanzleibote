package com.encircle360.oss.kanzleibote.config;

import java.nio.file.Path;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * The configuration under {@code kanzleibote.*}. The access token is not a property: it comes from
 * the environment variable {@code KANZLEIBOTE_API_TOKEN} only (see {@link ApiToken}).
 *
 * @param root the documents folder shared with the desktop program; watched folders, the archive
 *     and the service's own records live below it
 * @param archive the folder the program moves uploaded files to; {@code <root>/archiv} when unset
 * @param watcher what the service reads about the program next to it
 */
@ConfigurationProperties("kanzleibote")
public record KanzleiboteProperties(
    @DefaultValue("/data/docs") Path root, Path archive, @DefaultValue Watcher watcher) {

  public KanzleiboteProperties {
    root = root.toAbsolutePath().normalize();
    archive = archive == null ? root.resolve("archiv") : archive.toAbsolutePath().normalize();
  }

  /**
   * @param processName the program's executable as it appears in a process command line
   * @param proc the proc file system of the program's PID namespace
   * @param status the desktop's status folder (setup.json, session.json), mounted read-only; the
   *     Wine prefix with the stored sign-in is never mounted into the service
   * @param logDirectory the program's log folder, mounted read-only; null when not mounted
   * @param sessionDays how long a sign-in lasts according to the vendor
   */
  public record Watcher(
      @DefaultValue("BTTMain.exe") String processName,
      @DefaultValue("/proc") Path proc,
      Path status,
      Path logDirectory,
      @DefaultValue("30") int sessionDays) {}
}
