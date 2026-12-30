package com.encircle360.oss.kanzleibote.delivery;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.testing.CompanyFolders;
import com.encircle360.oss.kanzleibote.testing.Sites;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class RoutingTest {

  private static final String A = CompanyFolders.A;
  private static final String B = CompanyFolders.B;
  private static final String MAIL_ONLY = "4711-12";

  @TempDir Path temp;
  private Path base;
  private Companies folders;
  private Map<String, Map<Kind, String>> mail;

  @BeforeEach
  void setUp() throws IOException {
    base = CompanyFolders.create(temp.resolve("docs/belege"));
    folders =
        new Companies(List.of(Sites.site("default", temp.resolve("docs"), null, ZoneOffset.UTC)));
    mail =
        Map.of(
            B, Map.of(Kind.INVOICE_IN, "invoices-b@upload.invalid"),
            MAIL_ONLY, Map.of(Kind.CASH, "cash@upload.invalid"));
  }

  private Routing routing(boolean mailEnabled, Set<String> previousStore) {
    return new Routing(
        folders, mailEnabled, mail, Set.of(A, B, MAIL_ONLY, "7777-7"), previousStore);
  }

  @Test
  void servesAFolderKindByTheFolderAndAMailKindByMailForCompaniesOfDifferentAdvisers() {
    Routing routing = routing(true, Set.of());

    Route a = routing.route(A, "bank-statement");
    assertThat(a).isInstanceOf(Route.Folder.class);
    assertThat(a.company()).isEqualTo(A);
    assertThat(((Route.Folder) a).folder()).isEqualTo(base.resolve("1001-1/Kontoauszug"));
    Route b = routing.route("029098-55003", "invoice-in");
    assertThat(b).isEqualTo(new Route.Mail(B, Kind.INVOICE_IN, "invoices-b@upload.invalid"));
    assertThat(routing.route(B, "credit-note-in")).isInstanceOf(Route.Folder.class);
    assertThat(routing.route(MAIL_ONLY, "cash")).isInstanceOf(Route.Mail.class);
  }

  @Test
  void refusesUnknownNotAllowedAndOfferedNowhere() {
    Routing routing = routing(true, Set.of());

    assertRefused(() -> routing.route("4242-42", "cash"), 404, "unknown_company");
    assertRefused(() -> routing.route("7777-7", "cash"), 404, "unknown_company");
    assertRefused(() -> routing.route("Muster GmbH", "cash"), 404, "unknown_company");
    assertRefused(
        () -> routing.route(CompanyFolders.NOT_ALLOWED, "invoice-in"), 403, "company_not_allowed");
    assertRefused(() -> routing.route(A, "credit-note-in"), 404, "kind_not_offered");
    assertRefused(() -> routing.route(A, "Kontoauszug"), 404, "kind_not_offered");
    assertRefused(() -> routing.route(MAIL_ONLY, "invoice-in"), 404, "kind_not_offered");
  }

  @Test
  void offersThePackageOnlyForACompanyOnThePreviousStore() {
    assertRefused(
        () -> routing(true, Set.of()).route(A, "package"), 409, "kind_not_supported_by_store");
    assertThat(routing(true, Set.of(A)).route(A, "package")).isInstanceOf(Route.Folder.class);
    assertThat(routing(true, Set.of()).companies().get(A).offers())
        .extracting(Offer::kind)
        .doesNotContain(Kind.PACKAGE);
    assertThat(routing(true, Set.of(A)).companies().get(A).offers())
        .extracting(Offer::kind)
        .contains(Kind.PACKAGE);
  }

  @Test
  void ignoresTheMailConfigurationWhileMailModeIsOff() {
    Routing routing = routing(false, Set.of());

    assertThat(routing.modes()).containsExactly(Mode.FOLDER);
    assertThat(routing.route(B, "invoice-in")).isInstanceOf(Route.Folder.class);
    assertRefused(() -> routing.route(MAIL_ONLY, "cash"), 404, "unknown_company");
  }

  @Test
  void knowsMailOnlyCompaniesWithoutAnyFolderSite() {
    Routing routing = new Routing(null, true, mail, Set.of(B, MAIL_ONLY), Set.of());

    assertThat(routing.modes()).containsExactly(Mode.MAIL);
    assertThat(routing.companies().keySet()).containsExactly(B, MAIL_ONLY);
    assertThat(routing.conflicts()).isEmpty();
    assertRefused(() -> routing.route(B, "credit-note-in"), 404, "kind_not_offered");
    CompanyView view = routing.companies().get(MAIL_ONLY);
    assertThat(view.site()).isNull();
    assertThat(view.unknownFolders()).isEmpty();
    assertThat(view.offers()).containsExactly(new Offer(Kind.CASH, Mode.MAIL, null));
  }

  @Test
  void viewsEveryKnownCompanyWithItsModesAndNamesTheMissingOnes() {
    Routing routing = routing(true, Set.of());

    assertThat(routing.modes()).containsExactly(Mode.FOLDER, Mode.MAIL);
    assertThat(routing.companies().keySet())
        .containsExactly(A, CompanyFolders.NOT_ALLOWED, B, MAIL_ONLY);
    CompanyView b = routing.companies().get(B);
    assertThat(b.allowed()).isTrue();
    assertThat(b.site()).isEqualTo("default");
    assertThat(b.offers())
        .containsExactly(
            new Offer(Kind.INVOICE_IN, Mode.MAIL, null),
            new Offer(Kind.CREDIT_NOTE_IN, Mode.FOLDER, "Gutschriftseingang"),
            new Offer(Kind.NO_TYPE, Mode.FOLDER, "ohne Belegtyp"));
    assertThat(routing.companies().get(CompanyFolders.NOT_ALLOWED).allowed()).isFalse();
    assertThat(routing.missing()).containsExactly("7777-7");
    assertThat(routing.allowed()).contains(A, B);
  }

  @Test
  void refusesACompanyFoundOnTwoSites() throws IOException {
    Path other = temp.resolve("other");
    Files.createDirectories(other.resolve("belege").resolve(A).resolve("Kasse"));
    Routing routing =
        new Routing(
            new Companies(
                List.of(
                    Sites.site("default", temp.resolve("docs"), null, ZoneOffset.UTC),
                    Sites.site("second", other, null, ZoneOffset.UTC))),
            false,
            Map.of(),
            Set.of(A, B),
            Set.of());

    assertRefused(() -> routing.route(A, "cash"), 409, "company_on_two_sites");
    assertThat(routing.conflicts()).containsExactly(A);
    assertThat(routing.route(B, "invoice-in")).isInstanceOf(Route.Folder.class);
  }

  private static void assertRefused(Runnable call, int status, String code) {
    assertThatThrownBy(call::run)
        .isInstanceOfSatisfying(
            Refusal.class,
            r -> {
              assertThat(r.status()).isEqualTo(status);
              assertThat(r.code()).isEqualTo(code);
            });
  }
}
