package com.encircle360.oss.kanzleibote.config;

import com.encircle360.oss.kanzleibote.result.ClientNumber;
import java.nio.file.Path;
import java.time.DateTimeException;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.List;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * The configuration under {@code kanzleibote.*}. The access token is read apart from these keys,
 * from {@code kanzleibote.api-token} or the file {@code kanzleibote.api-token-file} (see {@link
 * ApiToken}), so that it never becomes part of a bound configuration object.
 *
 * @param root the documents folder shared with the upload program; the company folders and the
 *     connector's own records live below it
 * @param companies where the company folders are and which companies may be used
 * @param watcher what the connector reads about the program next to it
 */
@ConfigurationProperties("kanzleibote")
public record KanzleiboteProperties(
    @DefaultValue("/data/docs") Path root, Companies companies, @DefaultValue Watcher watcher) {

  public KanzleiboteProperties {
    root = root.toAbsolutePath().normalize();
    companies = Companies.below(root, companies);
  }

  /**
   * @param base the folder in which the upload program creates one folder per company, inside the
   *     root, so that files can be hard-linked from the staging folder; {@code <root>/belege} when
   *     unset
   * @param allowed the companies the connector may use, as {@code adviser-client}; none when unset
   */
  public record Companies(Path base, List<String> allowed) {

    static Companies below(Path root, Companies configured) {
      Path base =
          configured == null || configured.base() == null
              ? root.resolve("belege")
              : configured.base().toAbsolutePath().normalize();
      if (!base.startsWith(root)) {
        throw new InvalidConfigurationException(
            "kanzleibote.companies.base " + base + " is not inside kanzleibote.root " + root);
      }
      List<String> allowed = new ArrayList<>();
      for (String company :
          configured == null || configured.allowed() == null
              ? List.<String>of()
              : configured.allowed()) {
        allowed.add(
            ClientNumber.normalise(company)
                .orElseThrow(() ->
                    new InvalidConfigurationException(
                        "kanzleibote.companies.allowed names "
                            + company.strip()
                            + ", which is no adviser-client such as 1001-1")));
      }
      return new Companies(base, List.copyOf(allowed));
    }
  }

  /**
   * @param processName the program's executable as it appears in a process command line
   * @param proc the proc file system of the program's PID namespace
   * @param status the desktop's status folder (setup.json, session.json), mounted read-only; the
   *     Wine prefix with the stored sign-in is never mounted into the connector
   * @param logDirectory the folder with the copies of the program's result log, mounted read-only;
   *     null when none is mounted
   * @param logTimeZone the time zone of the desktop, in which the program's log names its times;
   *     required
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
        throw new InvalidConfigurationException(
            "kanzleibote.watcher.log-time-zone is missing: set it to the time zone of the desktop,"
                + " such as Europe/Berlin");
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
