package com.encircle360.oss.kanzleibote.company;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.testing.CompanyFolders;
import com.encircle360.oss.kanzleibote.testing.Sites;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class CompaniesTest {

  private static final ZoneOffset UTC = ZoneOffset.UTC;

  @TempDir Path temp;
  private Path base;
  private Companies companies;

  @BeforeEach
  void setUp() throws IOException {
    base = CompanyFolders.create(temp.resolve("docs/belege"));
    companies = new Companies(List.of(Sites.site("default", temp.resolve("docs"), null, UTC)));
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
  void nothingIsFoundWithoutABase() {
    assertThat(
            new Companies(List.of(Sites.site("default", temp.resolve("missing"), null, UTC)))
                .discover()
                .companies())
        .isEmpty();
  }

  @Test
  void aCompanyOnTwoSitesIsAConflictAndUsedOnNeither() throws IOException {
    Path other = temp.resolve("other");
    Files.createDirectories(other.resolve("belege").resolve(CompanyFolders.A).resolve("Kasse"));
    Files.createDirectories(other.resolve("belege/4242-42/Kasse"));
    Companies two =
        new Companies(
            List.of(
                Sites.site("default", temp.resolve("docs"), null, UTC),
                Sites.site("second", other, null, UTC)));

    Discovery discovery = two.discover();

    assertThat(discovery.conflicts()).containsExactly(CompanyFolders.A);
    assertThat(discovery.companies()).doesNotContainKey(CompanyFolders.A);
    assertThat(discovery.companies().get("4242-42").site().name()).isEqualTo("second");
    assertThat(discovery.companies().get(CompanyFolders.B).site().name()).isEqualTo("default");
    assertThat(two.sites()).hasSize(2);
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
}
