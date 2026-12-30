package com.encircle360.oss.kanzleibote.result;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.testing.ResultLines;
import java.io.IOException;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.FileTime;
import java.time.Instant;
import java.time.ZoneId;
import java.util.Optional;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class ResultLogTest {

  private static final ZoneId BERLIN = ZoneId.of("Europe/Berlin");
  private static final Instant BEFORE = Instant.parse("2026-12-30T13:00:00Z");

  @TempDir Path log;

  private Optional<ResultEntry> parse(String line) {
    return ResultLog.parse(line, BERLIN);
  }

  @Test
  void readsARefusalWithItsReasonAndCode() {
    ResultEntry entry =
        parse(ResultLines.refused("2026-12-30 14:05:12,431", "1001-1", "ER-2026-0041.pdf"))
            .orElseThrow();

    assertThat(entry.time()).isEqualTo(Instant.parse("2026-12-30T13:05:12.431Z"));
    assertThat(entry.client()).isEqualTo("1001-1");
    assertThat(entry.file()).isEqualTo("ER-2026-0041.pdf");
    assertThat(entry.outcome()).isEqualTo(Outcome.REFUSED);
    assertThat(entry.reason()).isEqualTo(ResultLines.REASON);
    assertThat(entry.code()).isEqualTo(ResultLines.CODE);
  }

  @Test
  void readsASuccessAndAFileThatLeftTheFolder() {
    assertThat(parse(ResultLines.succeeded("2026-12-30 14:06:00", "29098-55003", "a.pdf")))
        .get()
        .satisfies(e -> {
          assertThat(e.outcome()).isEqualTo(Outcome.UPLOADED);
          assertThat(e.reason()).isNull();
          assertThat(e.code()).isNull();
        });
    assertThat(parse(ResultLines.moved("2026-12-30 14:06:01", "29098-55003", "a.pdf")))
        .get()
        .extracting(ResultEntry::outcome)
        .isEqualTo(Outcome.DELETED_OR_MOVED);
  }

  @Test
  void takesTheTokensInAnyOrderAndAFileNameWithSpacesOrAPath() {
    ResultEntry entry =
        parse(
                "2026-12-30T14:05:12 state=JobCreationFailed file=D:\\belege\\1001\\Rechnung"
                    + " 7.pdf details=Wert ungültig: betrag=0 @@#DCO01302 mandant=01001-00001")
            .orElseThrow();

    assertThat(entry.file()).isEqualTo("Rechnung 7.pdf");
    assertThat(entry.client()).isEqualTo("1001-1");
    assertThat(entry.reason()).isEqualTo("Wert ungültig: betrag=0");
    assertThat(entry.code()).isEqualTo("DCO01302");
  }

  @Test
  void aReasonWithoutCodeRunsToTheEndOfTheLine() {
    ResultEntry entry =
        parse("2026-12-30 14:05:12 mandant=1001-1 file=a.pdf state=JobCreationFailed details=nein")
            .orElseThrow();

    assertThat(entry.reason()).isEqualTo("nein");
    assertThat(entry.code()).isNull();
  }

  @Test
  void anEmptyReasonOrCodeIsNoReasonOrCode() {
    ResultEntry entry =
        parse("2026-12-30 14:05:12 mandant=1001-1 file=a.pdf state=JobCreationFailed details= @@#")
            .orElseThrow();

    assertThat(entry.reason()).isNull();
    assertThat(entry.code()).isNull();
  }

  @Test
  void understandsTheTimestampsItCanReadAndTheirZones() {
    String tail = " mandant=1001-1 file=a.pdf state=JobProtocolEntriesSuccess";
    assertThat(parse("30.12.2026 14:05:12" + tail).orElseThrow().time())
        .isEqualTo(Instant.parse("2026-12-30T13:05:12Z"));
    assertThat(parse("[30.12.2026 14:05:12.5]" + tail).orElseThrow().time())
        .isEqualTo(Instant.parse("2026-12-30T13:05:12.500Z"));
    assertThat(parse("2026-12-30T14:05:12Z" + tail).orElseThrow().time())
        .isEqualTo(Instant.parse("2026-12-30T14:05:12Z"));
    assertThat(parse("2026-12-30T14:05:12.25+02:00" + tail).orElseThrow().time())
        .isEqualTo(Instant.parse("2026-12-30T12:05:12.250Z"));
    assertThat(parse("2026-12-30 14:05:12-0100" + tail).orElseThrow().time())
        .isEqualTo(Instant.parse("2026-12-30T15:05:12Z"));
    assertThat(ResultLog.parse("2026-12-30 14:05:12" + tail, ZoneId.of("UTC")).orElseThrow().time())
        .isEqualTo(Instant.parse("2026-12-30T14:05:12Z"));
  }

  @Test
  void readsTheObservedShapeOfTheFinalLog() {
    ResultEntry moved =
        parse(
                ResultLines.observed(
                    "30.12.26 13:02:12.525",
                    "1001-1",
                    "other_documents",
                    "Sonstige",
                    "TEST_SO_0001.pdf",
                    "FileDeletedOrMoved",
                    null))
            .orElseThrow();
    assertThat(moved.time()).isEqualTo(Instant.parse("2026-12-30T12:02:12.525Z"));
    assertThat(moved.client()).isEqualTo("1001-1");
    assertThat(moved.file()).isEqualTo("TEST_SO_0001.pdf");
    assertThat(moved.outcome()).isEqualTo(Outcome.DELETED_OR_MOVED);

    ResultEntry refused =
        parse(
                ResultLines.observed(
                    "30.12.26 13:05:40.118",
                    "29098-55003",
                    "",
                    "ohne Belegtyp",
                    "package-x.zip",
                    "JobCreationFailed",
                    "Das Unternehmen nutzt die neue Version der Belegablage. @@#DCO01301"))
            .orElseThrow();
    assertThat(refused.outcome()).isEqualTo(Outcome.REFUSED);
    assertThat(refused.reason())
        .isEqualTo("Das Unternehmen nutzt die neue Version der Belegablage.");
    assertThat(refused.code()).isEqualTo("DCO01301");
    assertThat(
            parse("31.12.99 23:59:59 INF mandant=1001-1 file=a.pdf state=FileDeletedOrMoved")
                .orElseThrow()
                .time())
        .isEqualTo(Instant.parse("2099-12-31T22:59:59Z"));
  }

  @Test
  void readsTheKnownKeysOnlySoThatANameMayHoldSpacesAndEquals() {
    ResultEntry entry =
        parse(
                "30.12.26 14:05:12.100 INF mandant=1001-1 category= documentName=ohne Belegtyp"
                    + " file=Rechnung x=1 Kopie.pdf state=FileDeletedOrMoved")
            .orElseThrow();

    assertThat(entry.file()).isEqualTo("Rechnung x=1 Kopie.pdf");
    assertThat(entry.folder()).isEqualTo("ohne Belegtyp");
    assertThat(
            parse("30.12.26 14:05:12 INF mandant=1001-1 file=a.pdf state=FileDeletedOrMoved")
                .orElseThrow()
                .folder())
        .isNull();
  }

  @Test
  void takesOnlyJobCreationFailedAsARefusalAndOtherFailuresAsProblems() {
    ResultEntry other =
        parse(
                "30.12.26 14:05:12.100 ERR mandant=1001-1 documentName=Kasse file=a.pdf"
                    + " state=UploadFailed details=Zeitüberschreitung @@#DCO09999")
            .orElseThrow();
    assertThat(other.outcome()).isEqualTo(Outcome.PROBLEM);
    assertThat(other.code()).isEqualTo("DCO09999");
    assertThat(
            parse(
                    "30.12.26 13:13:38.352 INF mandant=11111-3333 category= documentName=ohne Belegtyp"
                        + " file=package-test-2026-12.zip state=JobDeletedOrMoved")
                .orElseThrow()
                .outcome())
        .isEqualTo(Outcome.DELETED_OR_MOVED);
    ResultEntry refusal =
        parse(
                "30.12.26 13:06:28.195 INF mandant=11111-2222 category= documentName=ohne Belegtyp"
                    + " file=package-test-2026-12.zip state=JobCreationFailed details=Das Unternehmen ist Nutzer der neuen Version von Belege online. @@#DCO01301 more")
            .orElseThrow();
    assertThat(refusal.outcome()).isEqualTo(Outcome.REFUSED);
    assertThat(refusal.code()).isEqualTo("DCO01301");
    assertThat(refusal.folder()).isEqualTo("ohne Belegtyp");
  }

  @Test
  void namesTheNewestProblemApartFromTheResults() throws IOException {
    write(
        "final20261230.log",
        "30.12.26 14:05:12.100 ERR mandant=1001-1 documentName=Kasse file=a.pdf state=UploadFailed"
            + " details=erst @@#X1\n"
            + "30.12.26 14:05:14.100 ERR mandant=1001-1 documentName=Kasse file=a.pdf state=UploadFailed"
            + " details=dann\n"
            + "30.12.26 14:05:13.100 ERR mandant=1001-1 documentName=Kasse file=a.pdf state=UploadFailed"
            + " details=dazwischen\n",
        1);
    Results results = new ResultLog(log, BERLIN).read();

    assertThat(results.latest("1001-1", "a.pdf", BEFORE)).isEmpty();
    assertThat(results.latestProblem("1001-1", "a.pdf", "Kasse", BEFORE, null))
        .get()
        .extracting(ResultEntry::reason)
        .isEqualTo("dann");
    assertThat(results.latestProblem("1001-1", "a.pdf", "Sonstige", BEFORE, null)).isEmpty();
    assertThat(results.latestProblem("1001-1", "b.pdf", null, BEFORE, null)).isEmpty();
    assertThat(results.latestProblem("29098-55003", "a.pdf", null, BEFORE, null)).isEmpty();
    assertThat(results.latestProblem("1001-1", "a.pdf", null, BEFORE.plusSeconds(3600), null))
        .isEmpty();
    assertThat(results.latestProblem("1001-1", "a.pdf", null, BEFORE, BEFORE)).isEmpty();
    assertThat(results.latestProblem("1001-1", "a.pdf", "Kasse", BEFORE, BEFORE.plusSeconds(3600)))
        .isPresent();
    write(
        "final20261230.log",
        "30.12.26 14:05:12.100 ERR mandant=1001-1 file=a.pdf state=UploadFailed\n",
        1);
    assertThat(
            new ResultLog(log, BERLIN)
                .read()
                .latestProblem("1001-1", "a.pdf", "Kasse", BEFORE, null))
        .isPresent();
  }

  @Test
  void skipsALastLineStillBeingWrittenAndKeepsTheCharactersBeforeIt() throws IOException {
    String complete =
        ResultLines.observed(
            "30.12.26 14:05:12.525",
            "1001-1",
            "",
            "ohne Belegtyp",
            "ä.pdf",
            "JobCreationFailed",
            "Das Unternehmen ist Nutzer der neuen Version von Belege online. @@#DCO01301");
    byte[] partial =
        "30.12.26 14:06:00.000 INF mandant=1001-1 file=b.pdf state=FileDel ü"
            .getBytes(StandardCharsets.UTF_8);
    byte[] content =
        concat(
            (complete + "\n").getBytes(StandardCharsets.UTF_8),
            java.util.Arrays.copyOf(partial, partial.length - 1));
    Files.write(log.resolve("final20261230.log"), content);

    Results results = new ResultLog(log, BERLIN).read();

    assertThat(results.latest("1001-1", "ä.pdf", null, BEFORE, null, true))
        .get()
        .extracting(ResultEntry::reason)
        .isEqualTo("Das Unternehmen ist Nutzer der neuen Version von Belege online.");
    assertThat(results.latest("1001-1", "b.pdf", null, BEFORE, null, true)).isEmpty();
    assertThat(ResultLog.decode(new byte[] {(byte) 0xff, (byte) 0xfe, 'a', 0, '\n', 0, 'b', 0}))
        .isEqualTo("a\n");
  }

  @Test
  void matchesTheFolderWhenTheLineNamesOneAndRespectsTheWindowAndTheKind() throws IOException {
    write(
        "final20261230.log",
        ResultLines.observed(
                "30.12.26 14:05:12.000",
                "1001-1",
                "bank_statements",
                "Kontoauszug",
                "a.pdf",
                "JobCreationFailed",
                "Das Unternehmen ist Nutzer der neuen Version von Belege online. @@#DCO01301")
            + "\n"
            + ResultLines.observed(
                "30.12.26 14:06:12.000",
                "1001-1",
                "",
                "ohne Belegtyp",
                "a.pdf",
                "FileDeletedOrMoved",
                null)
            + "\n",
        1);
    Results results = new ResultLog(log, BERLIN).read();

    assertThat(results.latest("1001-1", "a.pdf", "Rechnungseingang", BEFORE, null, true)).isEmpty();
    assertThat(results.latest("1001-1", "a.pdf", "kontoauszug", BEFORE, null, true))
        .get()
        .extracting(ResultEntry::outcome)
        .isEqualTo(Outcome.REFUSED);
    assertThat(results.latest("1001-1", "a.pdf", "ohne Belegtyp", BEFORE, null, false)).isEmpty();
    assertThat(results.latest("1001-1", "a.pdf", "ohne Belegtyp", BEFORE, null, true)).isPresent();
    assertThat(
            results.latest(
                "1001-1", "a.pdf", null, BEFORE, Instant.parse("2026-12-30T13:05:12Z"), true))
        .isEmpty();
  }

  @Test
  void takesResultsFromTheFinalLogOnly() throws IOException {
    String success = ResultLines.succeeded("2026-12-30 14:05:12", "1001-1", "a.pdf");
    write("state20261230.log", success, 1);
    write("details20261230.log", success, 2);

    assertThat(new ResultLog(log, BERLIN).read().latest("1001-1", "a.pdf", BEFORE)).isEmpty();
  }

  @Test
  void ignoresLinesItCannotReadCompletely() {
    String[] malformed = {
      "",
      "garbage",
      "INFO mandant=1001-1 file=a.pdf state=JobProtocolEntriesSuccess",
      "2026-13-45 14:05:12 mandant=1001-1 file=a.pdf state=JobProtocolEntriesSuccess",
      "31.02.2026 14:05:12 mandant=1001-1 file=a.pdf state=JobProtocolEntriesSuccess",
      "2026-12-30 14:05:12 file=a.pdf state=JobProtocolEntriesSuccess",
      "2026-12-30 14:05:12 mandant=1001 file=a.pdf state=JobProtocolEntriesSuccess",
      "2026-12-30 14:05:12 mandant=1001-1 state=JobProtocolEntriesSuccess",
      "2026-12-30 14:05:12 mandant=1001-1 file= state=JobProtocolEntriesSuccess",
      "2026-12-30 14:05:12 mandant=1001-1 file=a.pdf",
      "2026-12-30 14:05:12 mandant=1001-1 file=a.pdf state=UploadStarted",
      "2026-12-30 14:05:12 mandant=1001-1 file=D:\\belege\\ state=JobProtocolEntriesSuccess",
    };
    for (String line : malformed) {
      assertThat(parse(line)).as(line).isEmpty();
    }
  }

  @Test
  void normalisesClientNumbersAndRefusesOthers() {
    assertThat(ClientNumber.normalise("29098-55003")).contains("29098-55003");
    assertThat(ClientNumber.normalise(" 0001001-00001 ")).contains("1001-1");
    assertThat(ClientNumber.normalise("0-0")).contains("0-0");
    assertThat(ClientNumber.normalise(null)).isEmpty();
    assertThat(ClientNumber.normalise("1001")).isEmpty();
    assertThat(ClientNumber.normalise("12345678-1")).isEmpty();
    assertThat(ClientNumber.normalise("1001-123456")).isEmpty();
    assertThat(ClientNumber.normalise("a-b")).isEmpty();
  }

  @Test
  void nothingWithoutALogFolder() {
    assertThat(new ResultLog(null, BERLIN).read().latest("1001-1", "a.pdf", BEFORE)).isEmpty();
    assertThat(
            new ResultLog(log.resolve("missing"), BERLIN).read().latest("1001-1", "a.pdf", BEFORE))
        .isEmpty();
  }

  @Test
  void readsOnlyLogFilesAndSkipsWhatItCannotRead() throws IOException {
    Files.writeString(
        log.resolve("notes.txt"), ResultLines.succeeded("2026-12-30 14:05:12", "1001-1", "a.pdf"));
    Files.createDirectory(log.resolve("final-folder.log"));

    assertThat(new ResultLog(log, BERLIN).read().latest("1001-1", "a.pdf", BEFORE)).isEmpty();
  }

  @Test
  void theNewestEntryWinsAcrossRotatedFiles() throws IOException {
    write("final20261229.log", ResultLines.refused("2026-12-30 14:05:12", "1001-1", "a.pdf"), 1);
    write("final20261230.log", ResultLines.succeeded("2026-12-30 14:20:00", "1001-1", "a.pdf"), 2);
    write("final20261231.log", ResultLines.succeeded("2026-12-30 14:21:00", "1001-1", "b.pdf"), 3);

    assertThat(new ResultLog(log, BERLIN).read().latest("1001-1", "a.pdf", BEFORE))
        .get()
        .extracting(ResultEntry::outcome)
        .isEqualTo(Outcome.UPLOADED);
  }

  @Test
  void aRefusalWrittenAfterASuccessWins() throws IOException {
    write(
        "final20261230.log",
        ResultLines.succeeded("2026-12-30 14:05:12", "1001-1", "a.pdf")
            + "\r\n"
            + ResultLines.refused("2026-12-30 14:06:00", "1001-1", "a.pdf")
            + "\r\n",
        1);

    assertThat(new ResultLog(log, BERLIN).read().latest("1001-1", "a.pdf", BEFORE))
        .get()
        .extracting(ResultEntry::outcome)
        .isEqualTo(Outcome.REFUSED);
  }

  @Test
  void ofTwoEntriesAtTheSameTimeTheOneReadLaterWins() throws IOException {
    write("final20261231.log", ResultLines.succeeded("2026-12-30 14:05:12", "1001-1", "a.pdf"), 2);
    write("final20261228.log", ResultLines.refused("2026-12-30 14:05:12", "1001-1", "a.pdf"), 1);

    assertThat(new ResultLog(log, BERLIN).read().latest("1001-1", "a.pdf", BEFORE))
        .get()
        .extracting(ResultEntry::outcome)
        .isEqualTo(Outcome.UPLOADED);
  }

  @Test
  void aFileThatLeftTheFolderNeverOutweighsARefusalOrASuccess() throws IOException {
    write(
        "final20261230.log",
        ResultLines.refused("2026-12-30 14:05:12", "1001-1", "a.pdf")
            + "\n"
            + ResultLines.moved("2026-12-30 14:05:13", "1001-1", "a.pdf")
            + "\n"
            + ResultLines.moved("2026-12-30 14:05:14", "1001-1", "b.pdf")
            + "\n"
            + ResultLines.moved("2026-12-30 14:05:10", "1001-1", "b.pdf")
            + "\n",
        1);
    Results results = new ResultLog(log, BERLIN).read();

    assertThat(results.latest("1001-1", "a.pdf", BEFORE))
        .get()
        .extracting(ResultEntry::outcome)
        .isEqualTo(Outcome.REFUSED);
    assertThat(results.latest("1001-1", "b.pdf", BEFORE))
        .get()
        .extracting(ResultEntry::time)
        .isEqualTo(Instant.parse("2026-12-30T13:05:14Z"));
  }

  @Test
  void entriesBeforeTheGivenTimeForAnotherClientOrAnotherFileDoNotCount() throws IOException {
    write(
        "final20261230.log",
        ResultLines.refused("2026-12-30 13:59:59", "1001-1", "a.pdf")
            + "\n"
            + ResultLines.succeeded("2026-12-30 14:05:12", "29098-55003", "a.pdf")
            + "\n"
            + ResultLines.succeeded("2026-12-30 14:05:12", "1001-1", "other.pdf")
            + "\n",
        1);
    Results results = new ResultLog(log, BERLIN).read();

    assertThat(results.latest("1001-1", "a.pdf", BEFORE)).isEmpty();
    assertThat(results.latest("1001-1", "A.PDF", BEFORE.minusSeconds(1))).isPresent();
    assertThat(results.latest("29098-55003", "a.pdf", BEFORE)).isPresent();
  }

  @Test
  void decodesUtf8Utf16AndTheWindowsCodePage() throws IOException {
    String line = ResultLines.refused("2026-12-30 14:05:12", "1001-1", "a.pdf") + "\n";
    byte[][] encodings = {
      line.getBytes(StandardCharsets.UTF_8),
      concat(
          new byte[] {(byte) 0xef, (byte) 0xbb, (byte) 0xbf},
          line.getBytes(StandardCharsets.UTF_8)),
      concat(new byte[] {(byte) 0xff, (byte) 0xfe}, line.getBytes(StandardCharsets.UTF_16LE)),
      concat(new byte[] {(byte) 0xfe, (byte) 0xff}, line.getBytes(StandardCharsets.UTF_16BE)),
      line.getBytes(Charset.forName("windows-1252")),
    };
    for (byte[] content : encodings) {
      Files.write(log.resolve("final20261230.log"), content);

      assertThat(new ResultLog(log, BERLIN).read().latest("1001-1", "a.pdf", BEFORE))
          .get()
          .extracting(ResultEntry::reason)
          .isEqualTo(ResultLines.REASON);
    }
  }

  @Test
  void aLogFolderItMayNotListGivesNoEntries() throws IOException {
    write("final20261230.log", ResultLines.succeeded("2026-12-30 14:05:12", "1001-1", "a.pdf"), 1);
    log.toFile().setReadable(false);
    try {
      assertThat(new ResultLog(log, BERLIN).read().latest("1001-1", "a.pdf", BEFORE)).isEmpty();
    } finally {
      log.toFile().setReadable(true);
    }
  }

  @Test
  void decodesFilesShorterThanAByteOrderMark() {
    assertThat(ResultLog.decode(new byte[] {'x'})).isEmpty();
    assertThat(ResultLog.decode(new byte[] {'x', '\n'})).isEqualTo("x\n");
    assertThat(ResultLog.decode(new byte[0])).isEmpty();
  }

  private void write(String name, String content, int minute) throws IOException {
    Path file = log.resolve(name);
    Files.writeString(file, content.endsWith("\n") ? content : content + "\n");
    Files.setLastModifiedTime(file, FileTime.from(BEFORE.plusSeconds(60L * minute)));
  }

  private static byte[] concat(byte[] a, byte[] b) {
    byte[] result = new byte[a.length + b.length];
    System.arraycopy(a, 0, result, 0, a.length);
    System.arraycopy(b, 0, result, a.length, b.length);
    return result;
  }
}
