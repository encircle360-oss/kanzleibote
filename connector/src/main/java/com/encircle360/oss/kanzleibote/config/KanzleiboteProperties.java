package com.encircle360.oss.kanzleibote.config;

import java.nio.file.Path;
import java.time.DateTimeException;
import java.time.ZoneId;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * The configuration under {@code kanzleibote.*}. The access token is read apart from these keys,
 * from {@code kanzleibote.api-token} or the file {@code kanzleibote.api-token-file} (see {@link
 * ApiToken}), so that it never becomes part of a bound configuration object.
 *
 * @param root the documents folder shared with the upload program; watched folders, the archive and
 *     the connector's own records live below it
 * @param archive the folder the program moves uploaded files to, which is never a target; {@code
 *     <root>/archiv} when unset
 * @param watcher what the connector reads about the program next to it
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
   *     Wine prefix with the stored sign-in is never mounted into the connector
   * @param logDirectory the folder with the copies of the program's result log, mounted read-only;
   *     null when none is mounted
   * @param logTimeZone the time zone of log timestamps that name none; the connector's own zone
   *     when unset
   * @param sessionDays how long a sign-in lasts according to the vendor
   */
  public record Watcher(
      @DefaultValue("BTTMain.exe") String processName,
      @DefaultValue("/proc") Path proc,
      Path status,
      Path logDirectory,
      String logTimeZone,
      @DefaultValue("30") int sessionDays) {

    /** The zone of {@link #logTimeZone}; refuses a name that is no time zone. */
    public ZoneId zone() {
      if (logTimeZone == null || logTimeZone.isBlank()) {
        return ZoneId.systemDefault();
      }
      try {
        return ZoneId.of(logTimeZone.strip());
      } catch (DateTimeException e) {
        throw new InvalidConfigurationException(
            "kanzleibote.watcher.log-time-zone " + logTimeZone + " is no time zone");
      }
    }
  }
}
