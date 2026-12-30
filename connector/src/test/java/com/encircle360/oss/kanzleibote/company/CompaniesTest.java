package com.encircle360.oss.kanzleibote.company;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.testing.CompanyFolders;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Set;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class CompaniesTest {

  @TempDir Path temp;
  private Path base;
  private Companies companies;

  @BeforeEach
  void setUp() throws IOException {
    base = CompanyFolders.create(temp.resolve("belege"));
    companies = new Companies(base, Set.of(CompanyFolders.A, CompanyFolders.B, "7777-7"));
  }

  @Test
  void discoversEveryCompanyFolderOfTheNamingSchemeWithItsKinds() {
    Discovery discovery = companies.discover();

    assertThat(discovery.companies().keySet())
        .containsExactly(CompanyFolders.A, CompanyFolders.NOT_ALLOWED, CompanyFolders.B);
    Company a = discovery.companies().get(CompanyFolders.A);
    assertThat(a.folder()).isEqualTo(base.resolve(CompanyFolders.A));
    assertThat(a.kinds().keySet())
        .containsExactly(Kind.INVOICE_IN, Kind.BANK_STATEMENT, Kind.NO_TYPE, Kind.PACKAGE);
    assertThat(a.kinds().get(Kind.BANK_STATEMENT)).isEqualTo(base.resolve("1001-1/Kontoauszug"));
    assertThat(a.kinds().get(Kind.PACKAGE)).isEqualTo(base.resolve("1001-1/ohne Belegtyp"));
    assertThat(a.kinds().get(Kind.PACKAGE)).isEqualTo(a.kinds().get(Kind.NO_TYPE));
    assertThat(discovery.companies().get(CompanyFolders.NOT_ALLOWED).kinds().keySet())
        .containsExactly(Kind.INVOICE_IN);
    assertThat(a.unknownFolders()).containsExactly("Sonderordner");
    Company b = discovery.companies().get(CompanyFolders.B);
    assertThat(b.kinds().keySet())
        .containsExactly(Kind.INVOICE_IN, Kind.CREDIT_NOTE_IN, Kind.NO_TYPE, Kind.PACKAGE);
    assertThat(discovery.ignored()).containsExactly("Muster GmbH");
  }

  @Test
  void usesOnlyAllowedCompaniesAndTellsUnknownFromNotAllowed() {
    assertThat(companies.allowed(CompanyFolders.A).key()).isEqualTo(CompanyFolders.A);
    assertThat(companies.allowed("01001-0001").key()).isEqualTo(CompanyFolders.A);
    assertRefused(() -> companies.allowed(CompanyFolders.NOT_ALLOWED), 403, "company_not_allowed");
    assertRefused(() -> companies.allowed("7777-7"), 404, "unknown_company");
    assertRefused(() -> companies.allowed("4242-42"), 404, "unknown_company");
    assertRefused(() -> companies.allowed("Muster GmbH"), 404, "unknown_company");
  }

  @Test
  void offersOnlyTheKindsOfTheCompanysFolders() {
    Company a = companies.allowed(CompanyFolders.A);
    Company b = companies.allowed(CompanyFolders.B);

    assertThat(companies.folder(a, "bank-statement")).isEqualTo(base.resolve("1001-1/Kontoauszug"));
    assertThat(companies.folder(b, "credit-note-in"))
        .isEqualTo(base.resolve("29098-55003/Gutschriftseingang"));
    assertRefused(() -> companies.folder(a, "credit-note-in"), 404, "kind_not_offered");
    assertRefused(() -> companies.folder(b, "bank-statement"), 404, "kind_not_offered");
    assertRefused(() -> companies.folder(a, "Kontoauszug"), 404, "kind_not_offered");
  }

  @Test
  void namesAllowedCompaniesWithoutAFolder() {
    assertThat(companies.allowedKeys())
        .containsExactly(CompanyFolders.A, CompanyFolders.B, "7777-7");
    assertThat(companies.missing()).containsExactly("7777-7");
  }

  @Test
  void nothingIsAllowedByDefaultAndNothingIsFoundWithoutABase() {
    assertRefused(
        () -> new Companies(base, Set.of()).allowed(CompanyFolders.A), 403, "company_not_allowed");
    assertThat(new Companies(temp.resolve("missing"), Set.of()).discover().companies()).isEmpty();
  }

  @Test
  void followsNoSymbolicLinkAndSkipsUnreadableFolders() throws IOException {
    Path outside = Files.createDirectories(temp.resolve("outside/Rechnungseingang"));
    Files.createSymbolicLink(base.resolve("4242-42"), outside.getParent());
    Files.createSymbolicLink(base.resolve(CompanyFolders.B).resolve("Kasse"), outside);

    Discovery discovery = companies.discover();

    assertThat(discovery.companies()).doesNotContainKey("4242-42");
    assertThat(discovery.companies().get(CompanyFolders.B).kinds()).doesNotContainKey(Kind.CASH);
    base.resolve(CompanyFolders.B).toFile().setReadable(false);
    try {
      assertThat(companies.discover().companies().get(CompanyFolders.B).kinds()).isEmpty();
    } finally {
      base.resolve(CompanyFolders.B).toFile().setReadable(true);
    }
    base.toFile().setReadable(false);
    try {
      assertThat(companies.discover().companies()).isEmpty();
    } finally {
      base.toFile().setReadable(true);
    }
  }

  @Test
  void kindsHaveStableKeysTheirFolderNamesAndWhatTheyTake() {
    assertThat(Kind.ofFolderName("Rechnungsausgang")).contains(Kind.INVOICE_OUT);
    assertThat(Kind.ofFolderName("kasse")).contains(Kind.CASH);
    assertThat(Kind.ofFolderName("Sonstige")).contains(Kind.OTHER);
    assertThat(Kind.ofFolderName("Sonderordner")).isEmpty();
    assertThat(Kind.ofKey("package")).contains(Kind.PACKAGE);
    assertThat(Kind.ofKey("Kasse")).isEmpty();
    assertThat(Kind.PACKAGE.folderName()).isNull();
    assertThat(Kind.PACKAGE.accepts()).isEqualTo(List.of("zip"));
    assertThat(Kind.PACKAGE.zip()).isEqualTo("placed unopened, with document.xml at its root");
    assertThat(Kind.CASH.accepts()).contains("pdf", "zip");
    assertThat(Kind.CASH.zip()).isEqualTo("unpacked");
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
