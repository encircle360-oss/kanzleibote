package com.encircle360.oss.kanzleibote.config;

import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.result.ClientNumber;
import jakarta.mail.internet.AddressException;
import jakarta.mail.internet.InternetAddress;
import java.nio.file.Path;
import java.time.DateTimeException;
import java.time.Duration;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.EnumMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;
import org.springframework.util.unit.DataSize;

/**
 * The configuration under {@code kanzleibote.*}. The access token is read apart from these keys,
 * from {@code kanzleibote.api-token} or the file {@code kanzleibote.api-token-file} (see {@link
 * ApiToken}), so that it never becomes part of a bound configuration object.
 *
 * @param root the documents folder shared with the upload program; the company folders and the
 *     connector's own records live below it
 * @param companies where the company folders are and which companies may be used
 * @param watcher what the connector reads about the program on the default folder site
 * @param modes which modes are on, the further folder sites and the mail settings
 */
@ConfigurationProperties("kanzleibote")
public record KanzleiboteProperties(
    @DefaultValue("/data/docs") Path root,
    Companies companies,
    @DefaultValue Watcher watcher,
    Modes modes) {

  public KanzleiboteProperties {
    root = root.toAbsolutePath().normalize();
    companies = Companies.below(root, companies);
    modes = modes == null ? Modes.DEFAULT : modes;
    for (String company : modes.mail().addresses().keySet()) {
      if (!companies.allowed().contains(company)) {
        throw new InvalidConfigurationException(
            "kanzleibote.modes.mail.companies names "
                + company
                + ", which is not in kanzleibote.companies.allowed");
      }
    }
  }

  /**
   * @param base the folder in which the upload program creates one folder per company, inside the
   *     root, so that files can be hard-linked from the staging folder; {@code <root>/belege} when
   *     unset
   * @param allowed the companies the connector may use, as {@code adviser-client}; none when unset
   * @param previousStore the companies whose document store is on the previous version, the only
   *     ones that take the package kind
   */
  public record Companies(Path base, List<String> allowed, List<String> previousStore) {

    static Companies below(Path root, Companies configured) {
      Path base =
          configured == null || configured.base() == null
              ? root.resolve("belege")
              : configured.base().toAbsolutePath().normalize();
      if (!base.startsWith(root)) {
        throw new InvalidConfigurationException(
            "kanzleibote.companies.base " + base + " is not inside kanzleibote.root " + root);
      }
      return new Companies(
          base,
          clients(
              "kanzleibote.companies.allowed", configured == null ? null : configured.allowed()),
          clients(
              "kanzleibote.companies.previous-store",
              configured == null ? null : configured.previousStore()));
    }
  }

  static List<String> clients(String setting, List<String> values) {
    List<String> clients = new ArrayList<>();
    for (String company : values == null ? List.<String>of() : values) {
      clients.add(
          ClientNumber.normalise(company)
              .orElseThrow(() ->
                  new InvalidConfigurationException(
                      setting
                          + " names "
                          + company.strip()
                          + ", which is no adviser-client such as 1001-1")));
    }
    return List.copyOf(clients);
  }

  /**
   * @param folder folder mode: files to the folders an upload program watches
   * @param mail mail mode: the connector sends each document by e-mail to the store's upload
   *     address
   */
  public record Modes(@DefaultValue Folder folder, @DefaultValue Mail mail) {

    static final Modes DEFAULT =
        new Modes(
            new Folder(true, null),
            new Mail(
                false,
                new Mail.Smtp(null, 587, "starttls", false, null, null),
                new Mail.Limits(DataSize.ofMegabytes(20), 10),
                new Mail.Retry(5, Duration.ofMinutes(1)),
                Duration.ofSeconds(5),
                null));

    public Modes {
      if (!folder.enabled() && !mail.enabled()) {
        throw new InvalidConfigurationException(
            "kanzleibote.modes.folder.enabled and kanzleibote.modes.mail.enabled are both false");
      }
    }
  }

  /**
   * @param enabled whether folder mode is on; the default site comes from kanzleibote.root,
   *     kanzleibote.companies.base and kanzleibote.watcher.*
   * @param sites further folder sites, one per desktop and signed-in person
   */
  public record Folder(@DefaultValue("true") boolean enabled, List<Site> sites) {

    public Folder {
      sites = sites == null ? List.of() : List.copyOf(sites);
      Set<String> names = new HashSet<>(Set.of(DEFAULT_SITE));
      for (Site site : sites) {
        if (!names.add(site.name())) {
          throw new InvalidConfigurationException(
              "kanzleibote.modes.folder.sites names the site " + site.name() + " twice");
        }
      }
    }
  }

  /** The name of the folder site of kanzleibote.root. */
  public static final String DEFAULT_SITE = "default";

  /**
   * A further folder site.
   *
   * @param name its name, lower-case letters, digits and hyphens
   * @param root its documents folder
   * @param companiesBase the folder with one folder per company; {@code <root>/belege} when unset
   * @param status its desktop's status folder
   * @param logDirectory the folder with the copies of its program's result log
   * @param logTimeZone the zone of log timestamps without offset; the connector's own when unset
   * @param proc the proc file system of its desktop's PID namespace; without it the health shows
   *     only the status files
   * @param processName the program's executable in a process command line
   * @param sessionDays how long a sign-in lasts according to the vendor
   */
  public record Site(
      String name,
      Path root,
      Path companiesBase,
      Path status,
      Path logDirectory,
      String logTimeZone,
      Path proc,
      @DefaultValue("BTTMain.exe") String processName,
      @DefaultValue("30") int sessionDays) {

    private static final java.util.regex.Pattern NAME =
        java.util.regex.Pattern.compile("^[a-z0-9][a-z0-9-]{0,31}$");

    public Site {
      if (name == null || !NAME.matcher(name).matches()) {
        throw new InvalidConfigurationException(
            "a folder site needs a name of lower-case letters, digits and hyphens, not " + name);
      }
      if (root == null) {
        throw new InvalidConfigurationException("the folder site " + name + " needs a root");
      }
      root = root.toAbsolutePath().normalize();
      companiesBase =
          companiesBase == null
              ? root.resolve("belege")
              : companiesBase.toAbsolutePath().normalize();
      if (!companiesBase.startsWith(root)) {
        throw new InvalidConfigurationException(
            "the companies base of the folder site " + name + " is not inside its root");
      }
    }

    /** The zone of {@link #logTimeZone}. */
    public ZoneId zone() {
      return Watcher.zone(logTimeZone, "kanzleibote.modes.folder.sites." + name + ".log-time-zone");
    }
  }

  /**
   * @param enabled whether mail mode is on
   * @param smtp the mail server
   * @param limits what the store is said to take per mail; not confirmed by the vendor
   * @param retry how often and how far apart a mail is tried
   * @param pollInterval how often the outbox looks for due mails
   * @param companies per company the upload address of each kind it sends by mail
   */
  public record Mail(
      @DefaultValue("false") boolean enabled,
      @DefaultValue Smtp smtp,
      @DefaultValue Limits limits,
      @DefaultValue Retry retry,
      @DefaultValue("5s") Duration pollInterval,
      Map<String, MailCompany> companies) {

    public Mail {
      companies = companies == null ? Map.of() : Map.copyOf(companies);
      if (enabled) {
        check(smtp, limits, retry, pollInterval);
        addresses(companies);
      }
    }

    private static void check(Smtp smtp, Limits limits, Retry retry, Duration pollInterval) {
      if (smtp.host() == null || smtp.host().isBlank()) {
        throw new InvalidConfigurationException("kanzleibote.modes.mail.smtp.host is missing");
      }
      address("kanzleibote.modes.mail.smtp.from", smtp.from());
      if (smtp.tlsMode() == com.encircle360.oss.kanzleibote.mail.MailSettings.Tls.NONE
          && !smtp.allowPlain()) {
        throw new InvalidConfigurationException(
            "kanzleibote.modes.mail.smtp.tls none sends without encryption; set"
                + " kanzleibote.modes.mail.smtp.allow-plain to allow it");
      }
      if (limits.maxAttachments() < 1 || limits.maxBytes().toBytes() < 1) {
        throw new InvalidConfigurationException(
            "kanzleibote.modes.mail.limits must allow at least one attachment and one byte");
      }
      if (retry.attempts() < 1
          || retry.backoff().isNegative()
          || pollInterval.isNegative()
          || pollInterval.isZero()) {
        throw new InvalidConfigurationException(
            "kanzleibote.modes.mail.retry.attempts must be at least 1, the backoff and the poll"
                + " interval positive");
      }
    }

    /** The upload addresses by normalised company and kind; empty when mail mode is off. */
    public Map<String, Map<Kind, String>> addresses() {
      return enabled ? addresses(companies) : Map.of();
    }

    private static Map<String, Map<Kind, String>> addresses(Map<String, MailCompany> companies) {
      Map<String, Map<Kind, String>> result = new TreeMap<>();
      for (Map.Entry<String, MailCompany> company : companies.entrySet()) {
        String key =
            clients("kanzleibote.modes.mail.companies", List.of(company.getKey())).getFirst();
        Map<Kind, String> kinds = new EnumMap<>(Kind.class);
        for (Map.Entry<String, String> kind : company.getValue().kinds().entrySet()) {
          Kind resolved =
              Kind.ofKey(kind.getKey())
                  .filter(k -> k != Kind.PACKAGE)
                  .orElseThrow(() ->
                      new InvalidConfigurationException(
                          "kanzleibote.modes.mail.companies."
                              + key
                              + " names the kind "
                              + kind.getKey()
                              + ", which mail mode does not offer"));
          kinds.put(
              resolved,
              address("the upload address of " + key + " " + resolved.key(), kind.getValue()));
        }
        result.put(key, kinds);
      }
      return result;
    }

    private static String address(String setting, String value) {
      try {
        InternetAddress address = new InternetAddress(value == null ? "" : value.strip(), true);
        address.validate();
        return address.getAddress();
      } catch (AddressException e) {
        throw new InvalidConfigurationException(setting + " is no e-mail address");
      }
    }

    /**
     * @param host the SMTP server
     * @param port its port
     * @param tls {@code starttls} (default), {@code implicit} or {@code none}
     * @param allowPlain whether {@code none} is allowed
     * @param username the sign-in at the server; none when unset. The password comes from
     *     kanzleibote.modes.mail.smtp.password or the file
     *     kanzleibote.modes.mail.smtp.password-file
     * @param from the sender address
     */
    public record Smtp(
        String host,
        @DefaultValue("587") int port,
        @DefaultValue("starttls") String tls,
        @DefaultValue("false") boolean allowPlain,
        String username,
        String from) {

      /** The protection of the connection; refuses another value. */
      public com.encircle360.oss.kanzleibote.mail.MailSettings.Tls tlsMode() {
        try {
          return com.encircle360.oss.kanzleibote.mail.MailSettings.Tls.valueOf(
              tls.strip().toUpperCase(java.util.Locale.ROOT));
        } catch (IllegalArgumentException e) {
          throw new InvalidConfigurationException(
              "kanzleibote.modes.mail.smtp.tls must be starttls, implicit or none, not " + tls);
        }
      }
    }

    /**
     * @param maxBytes the largest mail, encoded with its attachment
     * @param maxAttachments the most attachments per mail
     */
    public record Limits(
        @DefaultValue("20MB") DataSize maxBytes, @DefaultValue("10") int maxAttachments) {}

    /**
     * @param attempts how often a mail is tried before it counts as failed or not sent
     * @param backoff the wait after the first failed attempt, doubled after each further one
     */
    public record Retry(@DefaultValue("5") int attempts, @DefaultValue("1m") Duration backoff) {}

    /**
     * @param kinds the upload address per kind key
     */
    public record MailCompany(Map<String, String> kinds) {
      public MailCompany {
        kinds = kinds == null ? Map.of() : Map.copyOf(kinds);
      }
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
      return zone(logTimeZone, "kanzleibote.watcher.log-time-zone");
    }

    static ZoneId zone(String name, String setting) {
      if (name == null || name.isBlank()) {
        throw new InvalidConfigurationException(
            setting + " is missing: set it to the time zone of the desktop, such as Europe/Berlin");
      }
      try {
        return ZoneId.of(name.strip());
      } catch (DateTimeException e) {
        throw new InvalidConfigurationException(setting + " " + name + " is no time zone");
      }
    }
  }
}
