package com.encircle360.oss.kanzleibote.config;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.mail.MailSettings;
import java.nio.file.Path;
import java.time.Duration;
import java.time.ZoneId;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.util.unit.DataSize;

class ModesTest {

  private static final Path ROOT = Path.of("/data/docs");

  private static KanzleiboteProperties.Mail.Smtp smtp(
      String host, String tls, boolean plain, String from) {
    return new KanzleiboteProperties.Mail.Smtp(host, 587, tls, plain, null, from);
  }

  private static KanzleiboteProperties.Mail mail(
      KanzleiboteProperties.Mail.Smtp smtp,
      Map<String, KanzleiboteProperties.Mail.MailCompany> companies) {
    return mail(smtp, 10, 5, Duration.ofMinutes(1), Duration.ofSeconds(5), companies);
  }

  private static KanzleiboteProperties.Mail mail(
      KanzleiboteProperties.Mail.Smtp smtp,
      int attachments,
      int attempts,
      Duration backoff,
      Duration poll,
      Map<String, KanzleiboteProperties.Mail.MailCompany> companies) {
    return new KanzleiboteProperties.Mail(
        true,
        smtp,
        new KanzleiboteProperties.Mail.Limits(DataSize.ofMegabytes(20), attachments),
        new KanzleiboteProperties.Mail.Retry(attempts, backoff),
        poll,
        companies);
  }

  private static KanzleiboteProperties.Mail.MailCompany kinds(String kind, String address) {
    return new KanzleiboteProperties.Mail.MailCompany(Map.of(kind, address));
  }

  private static final KanzleiboteProperties.Mail.Smtp GOOD =
      smtp("smtp.invalid", "starttls", false, "connector@example.invalid");

  @Test
  void folderModeIsOnAndMailModeOffByDefault() {
    KanzleiboteProperties properties = new KanzleiboteProperties(ROOT, null, null, null);

    assertThat(properties.modes().folder().enabled()).isTrue();
    assertThat(properties.modes().folder().sites()).isEmpty();
    assertThat(properties.modes().mail().enabled()).isFalse();
    assertThat(properties.modes().mail().addresses()).isEmpty();
  }

  @Test
  void refusesToRunWithBothModesOff() {
    assertThatThrownBy(() ->
            new KanzleiboteProperties.Modes(
                new KanzleiboteProperties.Folder(false, null),
                KanzleiboteProperties.Modes.DEFAULT.mail()))
        .hasMessage(
            "kanzleibote.modes.folder.enabled and kanzleibote.modes.mail.enabled are both false");
  }

  @Test
  void normalisesTheUploadAddressesOfAllowedCompaniesForMailMode() {
    KanzleiboteProperties properties =
        new KanzleiboteProperties(
            ROOT,
            new KanzleiboteProperties.Companies(null, List.of("1001-1", "29098-55003"), null),
            null,
            new KanzleiboteProperties.Modes(
                new KanzleiboteProperties.Folder(false, null),
                mail(
                    GOOD,
                    Map.of(
                        "01001-1", kinds("invoice-in", " Rechnungen <invoices-a@upload.invalid> "),
                        "29098-55003", kinds("cash", "cash-b@upload.invalid")))));

    assertThat(properties.modes().mail().addresses())
        .containsEntry("1001-1", Map.of(Kind.INVOICE_IN, "invoices-a@upload.invalid"))
        .containsEntry("29098-55003", Map.of(Kind.CASH, "cash-b@upload.invalid"));
    assertThat(GOOD.tlsMode()).isEqualTo(MailSettings.Tls.STARTTLS);
    assertThat(smtp("h", " Implicit ", false, "a@b.invalid").tlsMode())
        .isEqualTo(MailSettings.Tls.IMPLICIT);
    assertThat(new KanzleiboteProperties.Mail.MailCompany(null).kinds()).isEmpty();
  }

  @Test
  void refusesAMailCompanyThatIsNotAllowed() {
    assertThatThrownBy(() ->
            new KanzleiboteProperties(
                ROOT,
                null,
                null,
                new KanzleiboteProperties.Modes(
                    new KanzleiboteProperties.Folder(true, null),
                    mail(GOOD, Map.of("1001-1", kinds("cash", "cash@upload.invalid"))))))
        .hasMessage(
            "kanzleibote.modes.mail.companies names 1001-1, which is not in"
                + " kanzleibote.companies.allowed");
  }

  @Test
  void refusesAnIncompleteOrUnsafeMailServer() {
    assertConfig(
        () -> mail(smtp(null, "starttls", false, "a@b.invalid"), null),
        "kanzleibote.modes.mail.smtp.host is missing");
    assertConfig(
        () -> mail(smtp(" ", "starttls", false, "a@b.invalid"), null),
        "kanzleibote.modes.mail.smtp.host is missing");
    assertConfig(
        () -> mail(smtp("h", "starttls", false, null), null),
        "kanzleibote.modes.mail.smtp.from is no e-mail address");
    assertConfig(
        () -> mail(smtp("h", "starttls", false, "no address"), null),
        "kanzleibote.modes.mail.smtp.from is no e-mail address");
    assertConfig(
        () -> mail(smtp("h", "none", false, "a@b.invalid"), null),
        "kanzleibote.modes.mail.smtp.tls none sends without encryption; set"
            + " kanzleibote.modes.mail.smtp.allow-plain to allow it");
    assertThat(mail(smtp("h", "none", true, "a@b.invalid"), null).enabled()).isTrue();
    assertConfig(
        () -> mail(smtp("h", "ssl", false, "a@b.invalid"), null),
        "kanzleibote.modes.mail.smtp.tls must be starttls, implicit or none, not ssl");
  }

  @Test
  void refusesLimitsAndRetriesThatCannotWork() {
    String limits = "kanzleibote.modes.mail.limits must allow at least one attachment and one byte";
    String retry =
        "kanzleibote.modes.mail.retry.attempts must be at least 1, the backoff and the poll interval"
            + " positive";
    assertConfig(
        () -> mail(GOOD, 0, 5, Duration.ofMinutes(1), Duration.ofSeconds(5), null), limits);
    assertConfig(
        () ->
            new KanzleiboteProperties.Mail(
                true,
                GOOD,
                new KanzleiboteProperties.Mail.Limits(DataSize.ofBytes(0), 10),
                new KanzleiboteProperties.Mail.Retry(5, Duration.ofMinutes(1)),
                Duration.ofSeconds(5),
                null),
        limits);
    assertConfig(
        () -> mail(GOOD, 10, 0, Duration.ofMinutes(1), Duration.ofSeconds(5), null), retry);
    assertConfig(
        () -> mail(GOOD, 10, 5, Duration.ofMinutes(-1), Duration.ofSeconds(5), null), retry);
    assertConfig(
        () -> mail(GOOD, 10, 5, Duration.ofMinutes(1), Duration.ofSeconds(-5), null), retry);
    assertConfig(() -> mail(GOOD, 10, 5, Duration.ofMinutes(1), Duration.ZERO, null), retry);
  }

  @Test
  void refusesAMailCompanyOrKindOrAddressItCannotUse() {
    assertConfig(
        () -> mail(GOOD, Map.of("Muster GmbH", kinds("cash", "a@b.invalid"))),
        "kanzleibote.modes.mail.companies names Muster GmbH, which is no adviser-client such as"
            + " 1001-1");
    assertConfig(
        () -> mail(GOOD, Map.of("1001-1", kinds("package", "a@b.invalid"))),
        "kanzleibote.modes.mail.companies.1001-1 names the kind package, which mail mode does not"
            + " offer");
    assertConfig(
        () -> mail(GOOD, Map.of("1001-1", kinds("Kasse", "a@b.invalid"))),
        "kanzleibote.modes.mail.companies.1001-1 names the kind Kasse, which mail mode does not"
            + " offer");
    assertConfig(
        () -> mail(GOOD, Map.of("1001-1", kinds("cash", "not an address"))),
        "the upload address of 1001-1 cash is no e-mail address");
  }

  @Test
  void ignoresTheMailSettingsWhileMailModeIsOff() {
    KanzleiboteProperties.Mail off =
        new KanzleiboteProperties.Mail(
            false,
            smtp(null, "ssl", false, null),
            new KanzleiboteProperties.Mail.Limits(DataSize.ofBytes(0), 0),
            new KanzleiboteProperties.Mail.Retry(0, Duration.ZERO),
            Duration.ZERO,
            Map.of("Muster GmbH", kinds("package", "x")));

    assertThat(off.addresses()).isEmpty();
  }

  @Test
  void aFurtherFolderSiteNeedsANameAndARootAndKeepsItsBaseInside() {
    KanzleiboteProperties.Site site =
        new KanzleiboteProperties.Site(
            "second",
            Path.of("/data/second/x/.."),
            null,
            null,
            null,
            "UTC",
            null,
            "Program.exe",
            30);
    assertThat(site.root()).isEqualTo(Path.of("/data/second"));
    assertThat(site.companiesBase()).isEqualTo(Path.of("/data/second/belege"));
    assertThat(site.zone()).isEqualTo(ZoneId.of("UTC"));
    assertThat(
            new KanzleiboteProperties.Site(
                    "s2",
                    Path.of("/data/second"),
                    Path.of("/data/second/up"),
                    null,
                    null,
                    null,
                    null,
                    "P",
                    30)
                .companiesBase())
        .isEqualTo(Path.of("/data/second/up"));
    assertConfig(
        () ->
            new KanzleiboteProperties.Site(
                null, Path.of("/x"), null, null, null, null, null, "P", 30),
        "a folder site needs a name of lower-case letters, digits and hyphens, not null");
    assertConfig(
        () ->
            new KanzleiboteProperties.Site(
                "Zweiter", Path.of("/x"), null, null, null, null, null, "P", 30),
        "a folder site needs a name of lower-case letters, digits and hyphens, not Zweiter");
    assertConfig(
        () -> new KanzleiboteProperties.Site("second", null, null, null, null, null, null, "P", 30),
        "the folder site second needs a root");
    assertConfig(
        () ->
            new KanzleiboteProperties.Site(
                "second",
                Path.of("/data/second"),
                Path.of("/data/other"),
                null,
                null,
                null,
                null,
                "P",
                30),
        "the companies base of the folder site second is not inside its root");
    assertConfig(
        () ->
            new KanzleiboteProperties.Site(
                    "second",
                    Path.of("/data/second"),
                    null,
                    null,
                    null,
                    "Mars/Olympus",
                    null,
                    "P",
                    30)
                .zone(),
        "kanzleibote.modes.folder.sites.second.log-time-zone Mars/Olympus is no time zone");
  }

  @Test
  void refusesTwoSitesOfOneName() {
    KanzleiboteProperties.Site second =
        new KanzleiboteProperties.Site(
            "second", Path.of("/a"), null, null, null, null, null, "P", 30);
    KanzleiboteProperties.Site named =
        new KanzleiboteProperties.Site(
            "default", Path.of("/b"), null, null, null, null, null, "P", 30);

    assertThat(new KanzleiboteProperties.Folder(true, List.of(second)).sites()).hasSize(1);
    assertConfig(
        () -> new KanzleiboteProperties.Folder(true, List.of(second, second)),
        "kanzleibote.modes.folder.sites names the site second twice");
    assertConfig(
        () -> new KanzleiboteProperties.Folder(true, List.of(named)),
        "kanzleibote.modes.folder.sites names the site default twice");
  }

  private static void assertConfig(Runnable call, String message) {
    assertThatThrownBy(call::run)
        .isInstanceOf(InvalidConfigurationException.class)
        .hasMessage(message);
  }
}
