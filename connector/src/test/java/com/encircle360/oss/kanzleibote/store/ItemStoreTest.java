package com.encircle360.oss.kanzleibote.store;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.check.Document;
import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.company.Company;
import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.delivery.Route;
import com.encircle360.oss.kanzleibote.folder.Site;
import com.encircle360.oss.kanzleibote.testing.MovableClock;
import com.encircle360.oss.kanzleibote.testing.ResultLines;
import com.encircle360.oss.kanzleibote.testing.Samples;
import com.encircle360.oss.kanzleibote.testing.Sites;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneId;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;

class ItemStoreTest {

  private static final ZoneId BERLIN = ZoneId.of("Europe/Berlin");
  // 14:00:00.250 in Berlin; the log lines of the tests name Berlin's local time.
  private static final Instant PLACED = Instant.parse("2026-12-30T13:00:00.250Z");
  private static final String FOLDER_A = "belege/1001-1/Rechnungseingang";
  private static final String FOLDER_B = "belege/29098-55003/Rechnungseingang";
  private static final String CLIENT_A = "1001-1";
  private static final String CLIENT_B = "29098-55003";

  @TempDir Path temp;
  private Path root;
  private Path log;
  private ItemStore store;
  private MovableClock clock;
  private Path records;
  private Company a;
  private Company b;

  @BeforeEach
  void setUp() throws IOException {
    root = temp.resolve("docs");
    log = temp.resolve("log");
    Files.createDirectories(root.resolve(FOLDER_A));
    Files.createDirectories(root.resolve(FOLDER_B));
    Files.createDirectories(root.resolve("belege/1001-1/Kontoauszug"));
    Files.createDirectories(root.resolve("belege/1001-1/ohne Belegtyp"));
    Files.createDirectories(root.resolve("archiv"));
    Files.createDirectories(log);
    clock = new MovableClock(PLACED);
    records = temp.resolve("records");
    Site site = Sites.site("default", root, log, BERLIN);
    store = new ItemStore(records, List.of(site), clock);
    var found = new Companies(List.of(site)).discover().companies();
    a = found.get(CLIENT_A);
    b = found.get(CLIENT_B);
  }

  private Placed place(String key, String name, byte[] data) {
    return place(key, a, name, data);
  }

  private Placed place(String key, Company company, String name, byte[] data) {
    return store.place(key, route(company), List.of(new Document(name, data)), key + name);
  }

  private static Route.Folder route(Company company) {
    return new Route.Folder(company, Kind.INVOICE_IN, company.kinds().get(Kind.INVOICE_IN));
  }

  private Placed placeAs(String key, Kind kind, String name) {
    byte[] data =
        kind == Kind.PACKAGE
            ? Samples.zip(java.util.Map.of("document.xml", Samples.XML))
            : Samples.PDF;
    return store.place(
        key,
        new Route.Folder(a, kind, a.kinds().get(kind)),
        List.of(new Document(name, data)),
        key + name);
  }

  private void logLines(String name, String... lines) throws IOException {
    Files.writeString(log.resolve(name), String.join("\n", lines) + "\n");
  }

  private ObjectNode read(Placed placed) {
    return store
        .get(placed.item().path("company").asString(), placed.item().path("id").asString())
        .orElseThrow();
  }

  private String state(Placed placed) {
    return read(placed).path("state").asString();
  }

  @Test
  void placesTheFileCompleteAndLeavesNoStaging() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);

    assertThat(placed.created()).isTrue();
    assertThat(Files.readAllBytes(root.resolve(FOLDER_A).resolve("a.pdf"))).isEqualTo(Samples.PDF);
    assertThat(placed.item().path("state").asString()).isEqualTo("waiting");
    assertThat(placed.item().path("company").asString()).isEqualTo(CLIENT_A);
    assertThat(placed.item().path("kind").asString()).isEqualTo("invoice-in");
    assertThat(placed.item().path("created_at").asString()).isEqualTo("2026-12-30T13:00:00.250Z");
    try (var staging = Files.list(root.resolve(".kanzleibote/staging"))) {
      assertThat(staging).isEmpty();
    }
  }

  @Test
  void everythingItCreatesIsReadableAndWritableForTheGroupOfTheUploadProgram() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    String id = placed.item().path("id").asString();

    for (String folder : List.of(".kanzleibote", ".kanzleibote/staging")) {
      assertThat(mode(root.resolve(folder))).as(folder).isEqualTo(02770);
    }
    assertThat(mode(root.resolve(FOLDER_A).resolve("a.pdf"))).isEqualTo(0660);
    for (String folder : List.of("", "items", "keys", "latest")) {
      assertThat(mode(records.resolve(folder))).as(folder).isEqualTo(0700);
    }
    assertThat(mode(records.resolve("items").resolve(id + ".json"))).isEqualTo(0600);
    try (var keys = Files.list(records.resolve("keys"))) {
      assertThat(keys).allSatisfy(key -> assertThat(mode(key)).isEqualTo(0600));
    }
  }

  @Test
  void leavesTheModeOfFoldersItDidNotCreate() throws IOException {
    Path other = temp.resolve("other");
    Files.createDirectories(other.resolve(".kanzleibote"));
    Files.setPosixFilePermissions(
        other.resolve(".kanzleibote"), PosixFilePermissions.fromString("rwxr-x---"));

    new ItemStore(other.resolve("records"), List.of(), Clock.systemUTC());

    assertThat(mode(other.resolve(".kanzleibote"))).isEqualTo(0750);
    assertThat(mode(other.resolve("records/items"))).isEqualTo(0700);
  }

  private static int mode(Path path) {
    try {
      return (Integer) Files.getAttribute(path, "unix:mode") & 07777;
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    }
  }

  @Test
  void aRepeatedCallReturnsTheItemWithoutASecondCopy() throws IOException {
    Placed first = place("k1", "a.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));

    Placed second = place("k1", "a.pdf", Samples.PDF);

    assertThat(second.created()).isFalse();
    assertThat(second.item().path("id")).isEqualTo(first.item().path("id"));
    assertThat(root.resolve(FOLDER_A).resolve("a.pdf")).doesNotExist();
  }

  @Test
  void theSameKeyForAnotherRequestConflicts() {
    place("k1", "a.pdf", Samples.PDF);

    assertThatThrownBy(() -> place("k1", "b.pdf", Samples.PDF))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.status()).isEqualTo(409));
  }

  @Test
  void aWaitingFileIsNeverReplaced() throws IOException {
    Files.writeString(root.resolve(FOLDER_A).resolve("a.pdf"), "%PDF-other");

    assertThatThrownBy(() -> place("k2", "a.pdf", Samples.PDF))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.code()).isEqualTo("name_in_use"));
    assertThat(Files.readString(root.resolve(FOLDER_A).resolve("a.pdf"))).isEqualTo("%PDF-other");
  }

  @Test
  void waitingWhileTheFileIsInItsFolder() {
    Placed placed = place("k1", "a.pdf", Samples.PDF);

    assertThat(state(placed)).isEqualTo("waiting");
  }

  @Test
  void goneWhenTheFileLeftTheFolderWithoutAResultInTheLog() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));

    assertThat(state(placed)).isEqualTo("gone");
  }

  @Test
  void failedWithReasonAndCodeWhenTheProgramRefusedIt() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));
    logLines(
        "final20261230.log", ResultLines.refused("2026-12-30 14:05:12,431", CLIENT_A, "a.pdf"));

    ObjectNode item = read(placed);

    assertThat(item.path("state").asString()).isEqualTo("failed");
    JsonNode file = item.path("files").get(0);
    assertThat(file.path("state").asString()).isEqualTo("failed");
    assertThat(file.path("reason").asString()).isEqualTo(ResultLines.REASON);
    assertThat(file.path("code").asString()).isEqualTo(ResultLines.CODE);
    assertThat(file.path("result_at").asString()).isEqualTo("2026-12-30T13:05:12.431Z");
  }

  @Test
  void failedForOneClientAlthoughTheSameContentWasArchivedForAnother() throws IOException {
    Placed forB = place("kb", b, "a.pdf", Samples.PDF);
    Placed forA = place("ka", a, "a.pdf", Samples.PDF);
    Path archived = Files.createDirectories(root.resolve("archiv/29098-55003 Beispiel/261230"));
    Files.move(root.resolve(FOLDER_B).resolve("a.pdf"), archived.resolve("a.pdf"));
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));
    logLines(
        "final20261230.log",
        ResultLines.succeeded("2026-12-30 14:05:00", CLIENT_B, "a.pdf"),
        ResultLines.refused("2026-12-30 14:05:12", CLIENT_A, "a.pdf"));

    ObjectNode a = read(forA);

    assertThat(a.path("state").asString()).isEqualTo("failed");
    assertThat(a.path("files").get(0).path("reason").asString()).isEqualTo(ResultLines.REASON);
    assertThat(a.path("files").get(0).path("code").asString()).isEqualTo(ResultLines.CODE);
    assertThat(state(forB)).isEqualTo("uploaded");
  }

  @Test
  void anArchivedCopyAloneDecidesNothing() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    Path archived = Files.createDirectories(root.resolve("archiv/1001-1 Muster/261230"));
    Files.move(root.resolve(FOLDER_A).resolve("a.pdf"), archived.resolve("a.pdf"));

    assertThat(state(placed)).isEqualTo("gone");
  }

  @Test
  void uploadedWhenTheLogReportsSuccess() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    logLines("final20261230.log", ResultLines.succeeded("2026-12-30 14:05:12", CLIENT_A, "a.pdf"));

    assertThat(state(placed)).isEqualTo("uploaded");
  }

  @Test
  void uploadedWhenTheLogReportsTheFileDeletedOrMoved() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));
    logLines("final20261230.log", ResultLines.moved("2026-12-30 14:05:12", CLIENT_A, "a.pdf"));

    assertThat(state(placed)).isEqualTo("uploaded");
  }

  @Test
  void aPlainFileWhoseOnlyFinalLineSaysDeletedOrMovedIsUploaded() throws IOException {
    Placed placed = place("k1", "ER-2026-0041.pdf", Samples.PDF);
    for (String state : new String[] {"Undefined", "WaitForUpload", "Uploading"}) {
      Files.writeString(
          log.resolve("state20261230.log"),
          ResultLines.observed(
                  "30.12.26 14:00:03.101",
                  CLIENT_A,
                  "incoming_invoices",
                  "Rechnungseingang",
                  "ER-2026-0041.pdf",
                  state,
                  null)
              + "\n",
          java.nio.file.StandardOpenOption.CREATE,
          java.nio.file.StandardOpenOption.APPEND);
    }
    Files.delete(root.resolve(FOLDER_A).resolve("ER-2026-0041.pdf"));
    logLines(
        "final20261230.log",
        ResultLines.observed(
            "30.12.26 14:00:09.525",
            CLIENT_A,
            "incoming_invoices",
            "Rechnungseingang",
            "ER-2026-0041.pdf",
            "FileDeletedOrMoved",
            null));

    assertThat(state(placed)).isEqualTo("uploaded");
  }

  @Test
  void aRefusedFileThatStaysInItsFolderIsFailed() throws IOException {
    Placed placed = place("k1", "package-x.pdf", Samples.PDF);
    logLines(
        "final20261230.log",
        ResultLines.observed(
            "30.12.26 14:00:11.004",
            CLIENT_A,
            "incoming_invoices",
            "Rechnungseingang",
            "package-x.pdf",
            "JobCreationFailed",
            "Das Unternehmen nutzt die neue Version der Belegablage. @@#DCO01301"));

    ObjectNode item = read(placed);

    assertThat(root.resolve(FOLDER_A).resolve("package-x.pdf")).doesNotExist();
    assertThat(item.path("files").get(0).path("removed_from_folder").asBoolean()).isTrue();
    assertThat(item.path("state").asString()).isEqualTo("failed");
    assertThat(item.path("files").get(0).path("code").asString()).isEqualTo("DCO01301");
  }

  @Test
  void anAcceptedPackageEndsWithTheProtocolEntriesAfterItLeftTheFolder() throws IOException {
    Placed placed = place("k1", "package-y.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("package-y.pdf"));
    logLines(
        "final20261230.log",
        ResultLines.observed(
            "30.12.26 14:00:08.200",
            CLIENT_A,
            "incoming_invoices",
            "Rechnungseingang",
            "package-y.pdf",
            "FileDeletedOrMoved",
            null),
        ResultLines.observed(
            "30.12.26 14:00:10.740",
            CLIENT_A,
            "incoming_invoices",
            "Rechnungseingang",
            "package-y.pdf",
            "JobProtocolEntriesSuccess",
            null));

    assertThat(state(placed)).isEqualTo("uploaded");
    assertThat(read(placed).path("files").get(0).path("result_at").asString())
        .isEqualTo("2026-12-30T13:00:10.740Z");
  }

  @Test
  void aPackageIsUploadedOnlyWithTheProtocolEntriesAndRefusedWithTheObservedReason()
      throws IOException {
    Placed accepted = placeAs("p1", Kind.PACKAGE, "package-y.zip");
    Placed waiting = placeAs("p2", Kind.PACKAGE, "package-z.zip");
    Placed refused = placeAs("p3", Kind.PACKAGE, "package-x.zip");
    Path noType = root.resolve("belege/1001-1/ohne Belegtyp");
    Files.delete(noType.resolve("package-y.zip"));
    Files.delete(noType.resolve("package-z.zip"));
    logLines(
        "final20261230.log",
        ResultLines.observed(
            "30.12.26 14:00:08.200",
            CLIENT_A,
            "",
            "ohne Belegtyp",
            "package-y.zip",
            "JobDeletedOrMoved",
            null),
        ResultLines.observed(
            "30.12.26 14:00:08.900",
            CLIENT_A,
            "",
            "ohne Belegtyp",
            "package-z.zip",
            "JobDeletedOrMoved",
            null),
        ResultLines.observed(
            "30.12.26 14:00:10.740",
            CLIENT_A,
            "",
            "ohne Belegtyp",
            "package-y.zip",
            "JobProtocolEntriesSuccess",
            null),
        ResultLines.observed(
            "30.12.26 14:00:11.004",
            CLIENT_A,
            "",
            "ohne Belegtyp",
            "package-x.zip",
            "JobCreationFailed",
            "Das Unternehmen ist Nutzer der neuen Version von Belege online. @@#DCO01301"));

    assertThat(state(accepted)).isEqualTo("uploaded");
    assertThat(state(waiting)).isEqualTo("waiting");
    clock.advance(java.time.Duration.ofSeconds(608));
    assertThat(state(waiting)).isEqualTo("waiting");
    clock.advance(java.time.Duration.ofSeconds(1));
    assertThat(state(waiting)).isEqualTo("gone");
    logLines(
        "final20261230.log",
        ResultLines.observed(
            "30.12.26 14:00:08.900",
            CLIENT_A,
            "",
            "ohne Belegtyp",
            "package-z.zip",
            "JobDeletedOrMoved",
            null),
        ResultLines.observed(
            "30.12.26 14:11:00.000",
            CLIENT_A,
            "",
            "ohne Belegtyp",
            "package-z.zip",
            "JobProtocolEntriesSuccess",
            null),
        ResultLines.observed(
            "30.12.26 14:00:11.004",
            CLIENT_A,
            "",
            "ohne Belegtyp",
            "package-x.zip",
            "JobCreationFailed",
            "Das Unternehmen ist Nutzer der neuen Version von Belege online. @@#DCO01301"));
    assertThat(state(waiting)).isEqualTo("uploaded");
    ObjectNode item = read(refused);
    assertThat(item.path("state").asString()).isEqualTo("failed");
    assertThat(item.path("files").get(0).path("reason").asString())
        .isEqualTo("Das Unternehmen ist Nutzer der neuen Version von Belege online.");
  }

  @Test
  void theSameNameInTwoKindsOfOneCompanyIsResolvedPerFolder() throws IOException {
    Placed invoice = place("k1", "a.pdf", Samples.PDF);
    Placed statement = placeAs("k2", Kind.BANK_STATEMENT, "a.pdf");
    logLines(
        "final20261230.log",
        ResultLines.observed(
            "30.12.26 14:00:11.004",
            CLIENT_A,
            "bank_statements",
            "Kontoauszug",
            "a.pdf",
            "JobCreationFailed",
            "Das Unternehmen ist Nutzer der neuen Version von Belege online. @@#DCO01301"));

    assertThat(state(invoice)).isEqualTo("waiting");
    assertThat(state(statement)).isEqualTo("failed");
  }

  @Test
  void aLaterItemOfTheSameNameBoundsTheResultsOfTheEarlierOne() throws IOException {
    Placed first = place("k1", "a.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));
    clock.advance(java.time.Duration.ofMinutes(1));
    Placed second = place("k2", "a.pdf", Samples.PDF);
    logLines(
        "final20261230.log",
        ResultLines.observed(
            "30.12.26 14:00:20.000",
            CLIENT_A,
            "incoming_invoices",
            "Rechnungseingang",
            "a.pdf",
            "FileDeletedOrMoved",
            null),
        ResultLines.observed(
            "30.12.26 14:01:10.000",
            CLIENT_A,
            "incoming_invoices",
            "Rechnungseingang",
            "a.pdf",
            "JobCreationFailed",
            "Das Unternehmen ist Nutzer der neuen Version von Belege online. @@#DCO01301"));

    assertThat(state(first)).isEqualTo("uploaded");
    assertThat(state(second)).isEqualTo("failed");
    assertThat(state(first)).isEqualTo("uploaded");
  }

  @Test
  void aLaterItemBoundsOnlyTheFileOfItsOwnName() throws IOException {
    Placed both =
        store.place(
            "multi",
            route(a),
            List.of(new Document("a.pdf", Samples.PDF), new Document("b.png", Samples.PNG)),
            "multi");
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));
    clock.advance(java.time.Duration.ofMinutes(1));
    place("k2", "a.pdf", Samples.PDF);

    ObjectNode item = read(both);
    assertThat(item.path("files").get(0).has("until")).isTrue();
    assertThat(item.path("files").get(1).has("until")).isFalse();
  }

  @Test
  void aStartSettlesItemsThatWereBeingPlacedAndRemovesLeftoverStaging() throws IOException {
    Placed complete = place("k1", "a.pdf", Samples.PDF);
    Placed partial = place("k2", "b.pdf", Samples.PDF);
    for (Placed placed : List.of(complete, partial)) {
      Path record = records.resolve("items").resolve(placed.item().path("id").asString() + ".json");
      Files.writeString(record, Files.readString(record).replace("\"waiting\"", "\"placing\""));
    }
    place("k0", "z.pdf", Samples.PDF);
    assertThat(state(complete)).isEqualTo("placing");
    Files.delete(root.resolve(FOLDER_A).resolve("b.pdf"));
    Files.createDirectories(root.resolve(".kanzleibote/staging/leftover"));
    Files.writeString(root.resolve(".kanzleibote/staging/leftover/c.pdf"), "x");

    ItemStore reopened =
        new ItemStore(records, List.of(Sites.site("default", root, log, BERLIN)), clock);

    assertThat(
            reopened
                .get(CLIENT_A, complete.item().path("id").asString())
                .orElseThrow()
                .path("state")
                .asString())
        .isEqualTo("waiting");
    ObjectNode settled = reopened.get(CLIENT_A, partial.item().path("id").asString()).orElseThrow();
    assertThat(settled.path("state").asString()).isEqualTo("gone");
    assertThat(root.resolve(".kanzleibote/staging/leftover")).doesNotExist();
    assertThat(place("k2", "b.pdf", Samples.PDF).created()).isFalse();
  }

  @Test
  void aStartUsesTheLinkCountsOfStagedFilesAndFreesTheKeyOnlyWhenNothingWasLinked()
      throws IOException {
    Placed none = place("k1", "a.pdf", Samples.PDF);
    Placed some =
        store.place(
            "k2",
            route(a),
            List.of(new Document("b.pdf", Samples.PDF), new Document("c.pdf", Samples.PDF)),
            "k2");
    for (Placed placed : List.of(none, some)) {
      String id = placed.item().path("id").asString();
      Path record = records.resolve("items").resolve(id + ".json");
      Files.writeString(record, Files.readString(record).replace("\"waiting\"", "\"placing\""));
      Files.createDirectories(root.resolve(".kanzleibote/staging").resolve(id));
    }
    String noneId = none.item().path("id").asString();
    String someId = some.item().path("id").asString();
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));
    Files.write(root.resolve(".kanzleibote/staging").resolve(noneId).resolve("a.pdf"), Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("c.pdf"));
    Files.write(root.resolve(".kanzleibote/staging").resolve(someId).resolve("c.pdf"), Samples.PDF);
    Path staged = root.resolve(".kanzleibote/staging").resolve(someId).resolve("b.pdf");
    Files.createLink(staged, root.resolve(FOLDER_A).resolve("b.pdf"));
    Placed uploaded = place("k3", "d.pdf", Samples.PDF);
    String uploadedId = uploaded.item().path("id").asString();
    Path uploadedRecord = records.resolve("items").resolve(uploadedId + ".json");
    Files.writeString(
        uploadedRecord, Files.readString(uploadedRecord).replace("\"waiting\"", "\"placing\""));
    Files.createDirectories(root.resolve(".kanzleibote/staging").resolve(uploadedId));
    Files.write(
        root.resolve(".kanzleibote/staging")
            .resolve(uploadedId)
            .resolve("d.pdf" + ItemStore.LINKED),
        Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("d.pdf"));

    ItemStore reopened =
        new ItemStore(records, List.of(Sites.site("default", root, log, BERLIN)), clock);

    assertThat(reopened.get(CLIENT_A, uploadedId).orElseThrow().path("state").asString())
        .isEqualTo("gone");
    ObjectNode freed = reopened.get(CLIENT_A, noneId).orElseThrow();
    assertThat(freed.path("state").asString()).isEqualTo("not_placed");
    assertThat(freed.path("error").asString()).isEqualTo("interrupted");
    ObjectNode kept = reopened.get(CLIENT_A, someId).orElseThrow();
    assertThat(kept.path("state").asString()).isEqualTo("waiting");
    assertThat(kept.path("files").get(1).path("state").asString()).isEqualTo("not_placed");
    assertThat(root.resolve(FOLDER_A).resolve("b.pdf")).exists();
    assertThat(
            reopened
                .place("k1", route(a), List.of(new Document("a.pdf", Samples.PDF)), "k1a.pdf")
                .created())
        .isTrue();
  }

  @Test
  void aStartKeepsAnItemOfASiteNoLongerConfiguredAsGone() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    Path record = records.resolve("items").resolve(placed.item().path("id").asString() + ".json");
    Files.writeString(
        record,
        Files.readString(record)
            .replace("\"waiting\"", "\"placing\"")
            .replace("\"site\" : \"default\"", "\"site\" : \"removed\""));

    ItemStore reopened = new ItemStore(records, List.of(), clock);

    assertThat(
            reopened
                .get(CLIENT_A, placed.item().path("id").asString())
                .orElseThrow()
                .path("state")
                .asString())
        .isEqualTo("gone");
  }

  @Test
  void aRefusalOfAnEarlierItemOfTheSameNameNeverTakesBackTheNewFile() throws IOException {
    Placed first = place("k1", "a.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));
    Placed second = place("k2", "a.pdf", Samples.PDF);
    logLines(
        "final20261230.log",
        ResultLines.observed(
            "30.12.26 14:00:01.000",
            CLIENT_A,
            "invoices_received",
            "Rechnungseingang",
            "a.pdf",
            "JobCreationFailed",
            "Das Unternehmen ist Nutzer der neuen Version von Belege online. @@#DCO01301"));

    ObjectNode item = read(second);
    assertThat(item.path("state").asString()).isEqualTo("waiting");
    assertThat(item.path("files").get(0).has("removed_from_folder")).isFalse();
    assertThat(root.resolve(FOLDER_A).resolve("a.pdf")).exists();
    assertThat(read(first).path("state").asString()).isNotEqualTo("failed");
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));
    logLines(
        "final20261230.log",
        ResultLines.observed(
            "30.12.26 14:00:01.000",
            CLIENT_A,
            "invoices_received",
            "Rechnungseingang",
            "a.pdf",
            "JobCreationFailed",
            "Das Unternehmen ist Nutzer der neuen Version von Belege online. @@#DCO01301"),
        ResultLines.observed(
            "30.12.26 14:00:20.000",
            CLIENT_A,
            "invoices_received",
            "Rechnungseingang",
            "a.pdf",
            "FileDeletedOrMoved",
            null));
    assertThat(read(second).path("state").asString()).isEqualTo("uploaded");
  }

  @Test
  void aStagingFolderStoppedWhileBeingRemovedCountsAsFullyLinked() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    String id = placed.item().path("id").asString();
    Path record = records.resolve("items").resolve(id + ".json");
    Files.writeString(record, Files.readString(record).replace("\"waiting\"", "\"placing\""));
    Path removing = root.resolve(".kanzleibote/staging").resolve(id + ItemStore.REMOVING);
    Files.createDirectories(removing);
    Files.write(removing.resolve("a.pdf"), Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));

    ItemStore reopened =
        new ItemStore(records, List.of(Sites.site("default", root, log, BERLIN)), clock);

    assertThat(reopened.get(CLIENT_A, id).orElseThrow().path("state").asString()).isEqualTo("gone");
    assertThat(root.resolve(".kanzleibote/staging")).isEmptyDirectory();
  }

  @Test
  void aFailedWriteWhoseRecordCannotBeSavedLeavesEverythingForTheNextStart() throws IOException {
    Path items = records.resolve("items");
    store.linker =
        (target, source) -> {
          if (target.getFileName().toString().equals("c.pdf")) {
            items.toFile().setWritable(false);
            throw new IOException("invented failure");
          }
          Files.createLink(target, source);
        };
    try {
      assertThatThrownBy(() ->
              store.place(
                  "k1",
                  route(a),
                  List.of(new Document("b.pdf", Samples.PDF), new Document("c.pdf", Samples.PDF)),
                  "k1"))
          .isInstanceOf(java.io.UncheckedIOException.class);
    } finally {
      items.toFile().setWritable(true);
    }
    assertThat(root.resolve(FOLDER_A).resolve("b.pdf")).exists();

    ItemStore reopened =
        new ItemStore(records, List.of(Sites.site("default", root, log, BERLIN)), clock);

    Placed retried =
        reopened.place(
            "k1",
            route(a),
            List.of(new Document("b.pdf", Samples.PDF), new Document("c.pdf", Samples.PDF)),
            "k1");
    assertThat(retried.created()).isFalse();
    assertThat(retried.item().path("state").asString()).isEqualTo("waiting");
    assertThat(retried.item().path("files").get(1).path("state").asString())
        .isEqualTo("not_placed");
  }

  @Test
  void aStopWhileLinkingLeavesWhatWasStagedForTheNextStart() throws IOException {
    store.linker =
        (target, source) -> {
          if (target.getFileName().toString().equals("c.pdf")) {
            throw new StopForTest();
          }
          Files.createLink(target, source);
        };
    assertThatThrownBy(() ->
            store.place(
                "k1",
                route(a),
                List.of(new Document("b.pdf", Samples.PDF), new Document("c.pdf", Samples.PDF)),
                "k1"))
        .isInstanceOf(StopForTest.class);
    store.linker =
        (target, source) -> {
          throw new StopForTest();
        };
    assertThatThrownBy(() -> place("k2", "d.pdf", Samples.PDF)).isInstanceOf(StopForTest.class);
    Files.delete(root.resolve(FOLDER_A).resolve("b.pdf"));

    ItemStore reopened =
        new ItemStore(records, List.of(Sites.site("default", root, log, BERLIN)), clock);

    assertThat(root.resolve(".kanzleibote/staging")).isEmptyDirectory();
    Placed retried =
        reopened.place(
            "k1",
            route(a),
            List.of(new Document("b.pdf", Samples.PDF), new Document("c.pdf", Samples.PDF)),
            "k1");
    assertThat(retried.created()).isFalse();
    assertThat(retried.item().path("state").asString()).isEqualTo("gone");
    assertThat(retried.item().path("files").get(1).path("state").asString())
        .isEqualTo("not_placed");
    assertThat(
            reopened
                .place("k2", route(a), List.of(new Document("d.pdf", Samples.PDF)), "k2d.pdf")
                .created())
        .isTrue();
  }

  /** Stands for the connector stopping in the middle of a step. */
  private static final class StopForTest extends Error {
    private static final long serialVersionUID = 1L;
  }

  @Test
  void anotherFailureIsShownAndTakesNothingBack() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    logLines(
        "final20261230.log",
        "30.12.26 14:00:05.000 ERR mandant=1001-1 documentName=Rechnungseingang file=a.pdf"
            + " state=UploadFailed details=Zeitüberschreitung @@#DCO09999");

    ObjectNode item = read(placed);
    assertThat(item.path("state").asString()).isEqualTo("waiting");
    assertThat(item.path("files").get(0).path("last_problem").path("code").asString())
        .isEqualTo("DCO09999");
    assertThat(item.path("files").get(0).path("last_problem").path("details").asString())
        .isEqualTo("Zeitüberschreitung");
    assertThat(root.resolve(FOLDER_A).resolve("a.pdf")).exists();
    assertThat(read(placed).path("files").get(0).path("last_problem").path("at").asString())
        .isEqualTo("2026-12-30T13:00:05Z");
    logLines(
        "final20261230.log",
        "30.12.26 14:00:06.000 ERR mandant=1001-1 documentName=Rechnungseingang file=a.pdf"
            + " state=UploadFailed");
    assertThat(read(placed).path("files").get(0).path("last_problem").has("code")).isFalse();
  }

  @Test
  void aLinkAcrossTwoMountsLeavesTheItemNotPlacedAndTheFolderUnusable() {
    store.linker =
        (target, source) -> {
          throw new java.nio.file.FileSystemException(
              target.toString(), source.toString(), "Invalid cross-device link");
        };

    assertThatThrownBy(() -> place("k1", "a.pdf", Samples.PDF))
        .isInstanceOfSatisfying(
            Refusal.class,
            r -> {
              assertThat(r.status()).isEqualTo(503);
              assertThat(r.code()).isEqualTo("folder_not_usable");
            });
    assertThat(ItemStore.crossDevice(new IOException("x"))).isFalse();
    assertThat(ItemStore.crossDevice(new java.nio.file.FileSystemException("a"))).isFalse();
    assertThat(ItemStore.crossDevice(new java.nio.file.FileSystemException("a", null, "other")))
        .isFalse();
  }

  @Test
  void aRecordsFolderWithAnotherModeIsSetToTheConnectorsUserOnly() throws IOException {
    Path other = temp.resolve("loose");
    Files.createDirectories(other);
    Files.setPosixFilePermissions(
        other, java.nio.file.attribute.PosixFilePermissions.fromString("rwxr-xr-x"));

    new ItemStore(other, List.of(), clock);

    assertThat(mode(other)).isEqualTo(0700);
  }

  @Test
  void listsTheNewestItemsOfACompanyFromItsIndex() throws IOException {
    Placed first = place("k1", "a.pdf", Samples.PDF);
    clock.advance(java.time.Duration.ofSeconds(5));
    Placed second = place("k2", "b.pdf", Samples.PDF);
    place("k3", b, "c.pdf", Samples.PDF);

    assertThat(store.list(CLIENT_A, 10))
        .extracting(item -> item.path("id"))
        .containsExactly(second.item().path("id"), first.item().path("id"));
    assertThat(store.list(CLIENT_A, 1)).hasSize(1);
    assertThat(store.list("4242-42", 10)).isEmpty();
    Path index = records.resolve("companies").resolve(CLIENT_A);
    index.toFile().setReadable(false);
    try {
      assertThatThrownBy(() -> store.list(CLIENT_A, 10)).isInstanceOf(UncheckedIOException.class);
    } finally {
      index.toFile().setReadable(true);
    }
  }

  @Test
  void aDamagedKeyOrAKeyThatLeadsNowhereIsFree() throws IOException {
    Placed first = place("k1", "a.pdf", Samples.PDF);
    Path keyFile =
        records
            .resolve("keys")
            .resolve(
                Digests.sha256Hex(
                    (CLIENT_A + "\0k2").getBytes(java.nio.charset.StandardCharsets.UTF_8)));
    Files.writeString(keyFile, "not an id");
    assertThat(place("k2", "b.pdf", Samples.PDF).created()).isTrue();

    Path otherCompany =
        records
            .resolve("keys")
            .resolve(
                Digests.sha256Hex(
                    (CLIENT_B + "\0k3").getBytes(java.nio.charset.StandardCharsets.UTF_8)));
    Files.writeString(otherCompany, first.item().path("id").asString());
    assertThat(place("k3", b, "c.pdf", Samples.PDF).created()).isTrue();

    Path missing =
        records
            .resolve("keys")
            .resolve(
                Digests.sha256Hex(
                    (CLIENT_A + "\0k4").getBytes(java.nio.charset.StandardCharsets.UTF_8)));
    Files.writeString(missing, "0".repeat(32));
    assertThat(place("k4", "d.pdf", Samples.PDF).created()).isTrue();
  }

  @Test
  void entriesOlderThanThePlacementAreIgnored() throws IOException {
    logLines(
        "final20261230.log",
        ResultLines.refused("2026-12-30 13:59:50", CLIENT_A, "a.pdf"),
        ResultLines.succeeded("2026-12-30 13:59:57,999", CLIENT_A, "b.pdf"));
    Placed a = place("k1", "a.pdf", Samples.PDF);
    Placed b = place("k2", "b.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("b.pdf"));

    assertThat(state(a)).isEqualTo("waiting");
    assertThat(state(b)).isEqualTo("gone");
  }

  @Test
  void anEntryInTheSecondOfThePlacementCounts() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    logLines("final20261230.log", ResultLines.succeeded("2026-12-30 14:00:00", CLIENT_A, "a.pdf"));

    assertThat(state(placed)).isEqualTo("uploaded");
  }

  @Test
  void theSameFileNameInTwoClientsIsResolvedPerClient() throws IOException {
    Placed forA = place("ka", a, "a.pdf", Samples.PDF);
    Placed forB = place("kb", b, "a.pdf", Samples.PNG);
    logLines("final20261230.log", ResultLines.refused("2026-12-30 14:05:12", CLIENT_B, "a.pdf"));

    assertThat(state(forA)).isEqualTo("waiting");
    assertThat(state(forB)).isEqualTo("failed");
  }

  @Test
  void aResultSurvivesTheRotationOfItsLog() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));
    logLines("final20261229.log", ResultLines.refused("2026-12-30 14:05:12", CLIENT_A, "a.pdf"));
    assertThat(state(placed)).isEqualTo("failed");

    Files.delete(log.resolve("final20261229.log"));
    logLines("final20261230.log", ResultLines.moved("2026-12-30 14:06:00", CLIENT_A, "a.pdf"));

    ObjectNode item = read(placed);
    assertThat(item.path("state").asString()).isEqualTo("failed");
    assertThat(item.path("files").get(0).path("code").asString()).isEqualTo(ResultLines.CODE);
  }

  @Test
  void aLaterSuccessInANewerLogReplacesARefusal() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    logLines("final20261229.log", ResultLines.refused("2026-12-30 14:05:12", CLIENT_A, "a.pdf"));
    assertThat(state(placed)).isEqualTo("failed");

    logLines("final20261230.log", ResultLines.succeeded("2026-12-30 14:30:00", CLIENT_A, "a.pdf"));

    ObjectNode item = read(placed);
    assertThat(item.path("state").asString()).isEqualTo("uploaded");
    assertThat(item.path("files").get(0).has("reason")).isFalse();
    assertThat(item.path("files").get(0).has("code")).isFalse();
  }

  @Test
  void aStoredResultStaysWhenTheSameEntryIsReadAgain() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    logLines("final20261230.log", ResultLines.succeeded("2026-12-30 14:05:12", CLIENT_A, "a.pdf"));
    String first = read(placed).path("files").get(0).path("observed_at").asString();

    assertThat(read(placed).path("files").get(0).path("observed_at").asString()).isEqualTo(first);
  }

  @Test
  void severalFilesAggregate() throws IOException {
    Placed placed =
        store.place(
            "multi",
            route(a),
            List.of(new Document("a.pdf", Samples.PDF), new Document("b.png", Samples.PNG)),
            "multi");
    logLines("final20261230.log", ResultLines.succeeded("2026-12-30 14:05:12", CLIENT_A, "a.pdf"));
    assertThat(state(placed)).isEqualTo("waiting");

    Files.delete(root.resolve(FOLDER_A).resolve("b.png"));
    assertThat(state(placed)).isEqualTo("gone");

    logLines(
        "final20261230.log",
        ResultLines.succeeded("2026-12-30 14:05:12", CLIENT_A, "a.pdf"),
        ResultLines.succeeded("2026-12-30 14:05:13", CLIENT_A, "b.png"));
    assertThat(state(placed)).isEqualTo("uploaded");
    assertThat(store.list(CLIENT_A, 10)).hasSize(1);
  }

  @Test
  void aggregateRules() {
    assertThat(ItemStore.aggregate(List.of(FileState.FAILED, FileState.WAITING)))
        .isEqualTo(FileState.FAILED);
    assertThat(ItemStore.aggregate(List.of(FileState.UPLOADED, FileState.WAITING)))
        .isEqualTo(FileState.WAITING);
    assertThat(ItemStore.aggregate(List.of(FileState.UPLOADED, FileState.GONE)))
        .isEqualTo(FileState.GONE);
    assertThat(ItemStore.aggregate(List.of(FileState.UPLOADED, FileState.UPLOADED)))
        .isEqualTo(FileState.UPLOADED);
  }

  @Test
  void aRootThatIsNoFolderStopsTheStart() throws IOException {
    Path file = Files.writeString(temp.resolve("file"), "x");

    assertThatThrownBy(() -> new ItemStore(file, List.of(), Clock.systemUTC()))
        .isInstanceOf(UncheckedIOException.class);
  }

  @Test
  void twoFilesOfTheSameNameInOneRequestAreRefused() {
    assertThatThrownBy(() ->
            store.place(
                "dup",
                route(a),
                List.of(new Document("a.pdf", Samples.PDF), new Document("a.pdf", Samples.PDF)),
                "dup"))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.code()).isEqualTo("name_in_use"));
    assertThat(root.resolve(FOLDER_A).resolve("a.pdf")).doesNotExist();
  }

  @Test
  void aNameThatAppearsDuringThePlacementTakesBackTheFilesAlreadyLinked() throws IOException {
    Files.createSymbolicLink(root.resolve(FOLDER_A).resolve("b.pdf"), temp.resolve("nowhere"));

    assertThatThrownBy(() ->
            store.place(
                "race",
                route(a),
                List.of(new Document("a.pdf", Samples.PDF), new Document("b.pdf", Samples.PDF)),
                "race"))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.code()).isEqualTo("name_in_use"));
    assertThat(root.resolve(FOLDER_A).resolve("a.pdf")).doesNotExist();
  }

  @Test
  void aFolderTheConnectorCannotWriteLeavesTheItemNotPlacedAndTheKeyFree() throws IOException {
    root.resolve(FOLDER_A).toFile().setWritable(false);
    try {
      assertThatThrownBy(() -> place("k1", "a.pdf", Samples.PDF))
          .isInstanceOfSatisfying(
              Refusal.class,
              r -> {
                assertThat(r.status()).isEqualTo(500);
                assertThat(r.code()).isEqualTo("write_failed");
              });
    } finally {
      root.resolve(FOLDER_A).toFile().setWritable(true);
    }
    ObjectNode item = store.list(CLIENT_A, 10).get(0);
    assertThat(item.path("state").asString()).isEqualTo("not_placed");
    assertThat(item.path("files").get(0).path("state").asString()).isEqualTo("not_placed");
    assertThat(item.path("error").asString()).isEqualTo("AccessDeniedException");
    assertThat(
            store.get(CLIENT_A, item.path("id").asString()).orElseThrow().path("state").asString())
        .isEqualTo("not_placed");
    assertThat(place("k1", "a.pdf", Samples.PDF).created()).isTrue();
  }

  @Test
  void aKeyThatCannotBeStoredIsAnError() {
    Path keys = records.resolve("keys");
    keys.toFile().setWritable(false);
    try {
      assertThatThrownBy(() -> place("k1", "a.pdf", Samples.PDF))
          .isInstanceOf(UncheckedIOException.class);
    } finally {
      keys.toFile().setWritable(true);
    }
  }

  @Test
  void aRecordThatCannotBeReadOrWrittenIsAnError() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    Path items = records.resolve("items");
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));
    items.toFile().setWritable(false);
    try {
      assertThatThrownBy(() -> read(placed)).isInstanceOf(UncheckedIOException.class);
    } finally {
      items.toFile().setWritable(true);
    }
    items.toFile().setReadable(false);
    try {
      assertThatThrownBy(() -> store.list(CLIENT_A, 10)).isInstanceOf(UncheckedIOException.class);
    } finally {
      items.toFile().setReadable(true);
    }
    Files.delete(items.resolve(placed.item().path("id").asString() + ".json"));
    assertThatThrownBy(() -> place("k1", "a.pdf", Samples.PDF))
        .isInstanceOf(UncheckedIOException.class);
  }

  @Test
  void aFileOfTheSameNameButOtherContentOrUnreadableIsNotTheWaitingFile() throws IOException {
    Placed changed = place("k1", "a.pdf", Samples.PDF);
    Placed unreadable = place("k2", "b.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER_A).resolve("a.pdf"));
    Files.writeString(root.resolve(FOLDER_A).resolve("a.pdf"), "%PDF-1.7 other content");
    root.resolve(FOLDER_A).resolve("b.pdf").toFile().setReadable(false);
    Placed sameSize = place("k3", "c.pdf", Samples.PDF);
    byte[] other = Samples.PDF.clone();
    other[other.length - 2] = 'X';
    Files.delete(root.resolve(FOLDER_A).resolve("c.pdf"));
    Files.write(root.resolve(FOLDER_A).resolve("c.pdf"), other);

    assertThat(state(changed)).isEqualTo("gone");
    assertThat(state(unreadable)).isEqualTo("gone");
    assertThat(state(sameSize)).isEqualTo("gone");
  }

  @Test
  void anItemOfASiteNoLongerConfiguredIsGone() {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    ItemStore withoutSites = new ItemStore(records, List.of(), clock);

    ObjectNode item = withoutSites.get(CLIENT_A, placed.item().path("id").asString()).orElseThrow();

    assertThat(item.path("state").asString()).isEqualTo("gone");
  }

  @Test
  void unknownOrMalformedIdsFindNothing() {
    assertThat(store.get(CLIENT_A, "../../etc/passwd")).isEmpty();
    assertThat(store.get(CLIENT_A, "0".repeat(32))).isEmpty();
  }

  @Test
  void anItemIsFoundOnlyForItsOwnCompany() {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    String id = placed.item().path("id").asString();

    assertThat(store.get(CLIENT_B, id)).isEmpty();
    assertThat(store.list(CLIENT_B, 10)).isEmpty();
    assertThat(store.get(CLIENT_A, id)).isPresent();
  }

  @Test
  void theSameKeyMayBeUsedByTwoCompanies() {
    assertThat(place("k1", a, "a.pdf", Samples.PDF).created()).isTrue();
    assertThat(place("k1", b, "a.pdf", Samples.PDF).created()).isTrue();
  }
}
