package com.encircle360.oss.kanzleibote.mail;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.check.Document;
import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.delivery.Route;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import com.encircle360.oss.kanzleibote.store.MailTask;
import com.encircle360.oss.kanzleibote.store.Placed;
import com.encircle360.oss.kanzleibote.testing.FakeSmtp;
import com.encircle360.oss.kanzleibote.testing.MovableClock;
import com.encircle360.oss.kanzleibote.testing.Samples;
import java.io.IOException;
import java.net.ServerSocket;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;

class OutboxTest {

  private static final String A = "1001-1";
  private static final String B = "29098-55003";
  private static final String ADDRESS_A = "invoices-a@upload.invalid";
  private static final String ADDRESS_B = "invoices-b@upload.invalid";
  private static final Map<String, Map<Kind, String>> ADDRESSES =
      Map.of(A, Map.of(Kind.INVOICE_IN, ADDRESS_A), B, Map.of(Kind.INVOICE_IN, ADDRESS_B));

  @TempDir Path temp;
  private FakeSmtp smtp;
  private MovableClock clock;
  private ItemStore store;

  @BeforeEach
  void setUp() throws IOException {
    smtp = new FakeSmtp();
    clock = new MovableClock(Instant.parse("2026-12-30T13:00:00Z"));
    store = new ItemStore(temp.resolve("records"), List.of(), clock);
  }

  @AfterEach
  void tearDown() throws IOException {
    smtp.close();
  }

  private Outbox outbox(int port, Map<String, Map<Kind, String>> addresses) {
    MailSettings settings = MailerTest.settings(port, MailSettings.Tls.NONE, null);
    return new Outbox(store, new Mailer(settings), settings, addresses);
  }

  private Outbox outbox() {
    return outbox(smtp.port(), ADDRESSES);
  }

  private Placed queue(String company, String key, String... names) {
    List<Document> documents =
        java.util.Arrays.stream(names).map(name -> new Document(name, Samples.PDF)).toList();
    return store.queueMail(
        key,
        new Route.Mail(company, Kind.INVOICE_IN, ADDRESSES.get(company).get(Kind.INVOICE_IN)),
        documents,
        key + String.join(",", names));
  }

  private ObjectNode item(Placed placed) {
    return store
        .get(placed.item().path("company").asString(), placed.item().path("id").asString())
        .orElseThrow();
  }

  private JsonNode file(Placed placed) {
    return item(placed).path("files").get(0);
  }

  private Path outboxFolder() {
    return temp.resolve("records/outbox");
  }

  @Test
  void sendsOneMailPerDocumentAndRecordsTheServersAcceptance() throws IOException {
    Placed placed = queue(A, "k1", "a.pdf", "b.pdf");
    assertThat(placed.item().path("state").asString()).isEqualTo("sending");
    assertThat(placed.item().path("mode").asString()).isEqualTo("mail");
    assertThat(
            java.nio.file.attribute.PosixFilePermissions.toString(
                Files.getPosixFilePermissions(outboxFolder())))
        .isEqualTo("rwx------");

    outbox().process();

    ObjectNode item = item(placed);
    assertThat(item.path("state").asString()).isEqualTo("accepted");
    assertThat(item.path("files").get(0).path("accepted_at").asString())
        .isEqualTo("2026-12-30T13:00:00Z");
    assertThat(smtp.accepted()).hasSize(2);
    assertThat(smtp.recipients()).containsOnly("<" + ADDRESS_A + ">");
    try (var left = Files.list(outboxFolder())) {
      assertThat(left).isEmpty();
    }
    assertThat(item.toString()).doesNotContain(ADDRESS_A);
  }

  @Test
  void aRepeatedCallNeverSendsASecondMail() {
    Placed first = queue(A, "k1", "a.pdf");
    outbox().process();

    Placed again = queue(A, "k1", "a.pdf");
    outbox().process();

    assertThat(again.created()).isFalse();
    assertThat(again.item().path("id")).isEqualTo(first.item().path("id"));
    assertThat(smtp.accepted()).hasSize(1);
  }

  @Test
  void theSameKeyAndContentForTwoCompaniesAreTwoMailsToTwoAddresses() {
    Placed a = queue(A, "k1", "a.pdf");
    Placed b = queue(B, "k1", "a.pdf");

    outbox().process();

    assertThat(b.item().path("id")).isNotEqualTo(a.item().path("id"));
    assertThat(smtp.recipients())
        .containsExactlyInAnyOrder("<" + ADDRESS_A + ">", "<" + ADDRESS_B + ">");
    assertThat(store.get(B, a.item().path("id").asString())).isEmpty();
  }

  @Test
  void aPermanentRefusalFailsWithTheServersCodeAndText() {
    smtp.reply("550 5.7.1 attachment refused");
    Placed placed = queue(A, "k1", "a.pdf");

    outbox().process();

    JsonNode file = file(placed);
    assertThat(file.path("state").asString()).isEqualTo("failed");
    assertThat(file.path("reply_code").asInt()).isEqualTo(550);
    assertThat(file.path("reply").asString()).isEqualTo("550 5.7.1 attachment refused");
    assertThat(file.path("attempts").asInt()).isEqualTo(1);
  }

  @Test
  void aTransientRefusalIsTriedAgainAfterTheBackoff() {
    smtp.reply("451 4.3.0 try again later");
    Placed placed = queue(A, "k1", "a.pdf");
    Outbox outbox = outbox();

    outbox.process();
    JsonNode waiting = file(placed);
    assertThat(waiting.path("state").asString()).isEqualTo("sending");
    assertThat(waiting.path("reply_code").asInt()).isEqualTo(451);
    assertThat(waiting.path("next_attempt_at").asString()).isEqualTo("2026-12-30T13:01:00Z");

    outbox.process();
    assertThat(smtp.accepted()).isEmpty();

    clock.advance(Duration.ofMinutes(1));
    outbox.process();
    JsonNode accepted = file(placed);
    assertThat(accepted.path("state").asString()).isEqualTo("accepted");
    assertThat(accepted.path("attempts").asInt()).isEqualTo(2);
    assertThat(accepted.has("reply_code")).isFalse();
    assertThat(smtp.accepted()).hasSize(1);
  }

  @Test
  void transientRefusalsUntilTheLastAttemptFail() {
    smtp.reply("451 4.3.0 later").reply("452 4.3.1 full").reply("421 4.4.2 bye");
    Placed placed = queue(A, "k1", "a.pdf");
    Outbox outbox = outbox();

    outbox.process();
    clock.advance(Duration.ofMinutes(1));
    outbox.process();
    assertThat(file(placed).path("next_attempt_at").asString()).isEqualTo("2026-12-30T13:03:00Z");
    clock.advance(Duration.ofMinutes(2));
    outbox.process();

    JsonNode file = file(placed);
    assertThat(file.path("state").asString()).isEqualTo("failed");
    assertThat(file.path("reply_code").asInt()).isEqualTo(421);
    assertThat(file.path("attempts").asInt()).isEqualTo(3);
  }

  @Test
  void aServerThatNeverAnswersLeavesTheMailNotSent() throws IOException {
    int port;
    try (ServerSocket socket = new ServerSocket(0)) {
      port = socket.getLocalPort();
    }
    Placed placed = queue(A, "k1", "a.pdf");
    Outbox outbox = outbox(port, ADDRESSES);

    for (int attempt = 0; attempt < 3; attempt++) {
      outbox.process();
      clock.advance(Duration.ofMinutes(10));
    }

    JsonNode file = file(placed);
    assertThat(file.path("state").asString()).isEqualTo("not_sent");
    assertThat(file.path("reason").asString()).startsWith("no reply from the mail server");
    assertThat(item(placed).path("state").asString()).isEqualTo("not_sent");
  }

  @Test
  void anAddressRemovedFromTheConfigurationLeavesTheMailNotSentAfterItsAttempts() {
    Placed placed = queue(A, "k1", "a.pdf");
    Outbox outbox = outbox(smtp.port(), Map.of());

    for (int attempt = 0; attempt < 3; attempt++) {
      outbox.process();
      clock.advance(Duration.ofMinutes(10));
    }

    assertThat(file(placed).path("state").asString()).isEqualTo("not_sent");
    assertThat(file(placed).path("reason").asString())
        .isEqualTo("no upload address is configured for the kind any more");
    assertThat(smtp.recipients()).isEmpty();
  }

  @Test
  void aRestartDuringAnAttemptNeverSendsTheMailAgain() {
    Placed interrupted = queue(A, "k1", "a.pdf");
    Placed untouched = queue(A, "k2", "b.pdf");
    MailTask task =
        store.dueMail().stream().filter(t -> t.file().equals("a.pdf")).findFirst().orElseThrow();
    store.startAttempt(task);

    Outbox restarted = outbox();
    restarted.process();

    JsonNode file = file(interrupted);
    assertThat(file.path("state").asString()).isEqualTo("interrupted");
    assertThat(file.path("reason").asString())
        .isEqualTo(
            "the connector stopped during the attempt; whether the server accepted the mail is not"
                + " known");
    assertThat(file.has("attempt_started_at")).isFalse();
    assertThat(item(untouched).path("state").asString()).isEqualTo("accepted");
    assertThat(smtp.accepted()).hasSize(1);
    assertThat(item(interrupted).path("state").asString()).isEqualTo("interrupted");
  }

  @Test
  void aStopWhileQueueingSendsWhenTheKeyWasWrittenAndDropsTheMailOtherwise()
      throws java.io.IOException {
    Placed promised = queue(A, "k1", "a.pdf", "a2.pdf");
    Placed withoutKey = queue(A, "k2", "b.pdf");
    Placed otherKey = queue(A, "k3", "c.pdf");
    Path records = temp.resolve("records");
    for (Placed placed : List.of(promised, withoutKey, otherKey)) {
      String id = placed.item().path("id").asString();
      Path record = records.resolve("items").resolve(id + ".json");
      java.nio.file.Files.writeString(
          record, java.nio.file.Files.readString(record).replace("\"sending\"", "\"placing\""));
      java.nio.file.Files.delete(records.resolve("pending").resolve(id));
    }
    try (var entries = java.nio.file.Files.list(records.resolve("companies").resolve(A))) {
      for (Path entry : entries.toList()) {
        java.nio.file.Files.delete(entry);
      }
    }
    Path key = records.resolve("keys").resolve(item(withoutKey).path("key_digest").asString());
    java.nio.file.Files.delete(key);
    java.nio.file.Files.writeString(
        records.resolve("keys").resolve(item(otherKey).path("key_digest").asString()), "other");

    ItemStore reopened = new ItemStore(records, List.of(), clock);

    assertThat(item(promised).path("state").asString()).isEqualTo("sending");
    assertThat(item(withoutKey).path("state").asString()).isEqualTo("not_sent");
    assertThat(item(withoutKey).path("error").asString()).isEqualTo("interrupted");
    assertThat(item(otherKey).path("state").asString()).isEqualTo("not_sent");
    assertThat(reopened.list(A, 10))
        .extracting(listed -> listed.path("id").asString())
        .contains(promised.item().path("id").asString());
    List<MailTask> due = reopened.dueMail();
    assertThat(due).extracting(MailTask::file).containsExactlyInAnyOrder("a.pdf", "a2.pdf");
    reopened.startAttempt(due.getFirst());
    reopened.finishAttempt(due.getFirst(), new MailOutcome.Accepted(), 3, Duration.ofMinutes(1));
    assertThat(reopened.dueMail()).hasSize(1);
  }

  @Test
  void aStartRemovesCopiesNoMailWillSend() throws java.io.IOException {
    Placed sent = queue(A, "k1", "a.pdf");
    outbox().process();
    Placed open = queue(A, "k2", "b.pdf");
    Path copies = temp.resolve("records/outbox");
    Path orphan = java.nio.file.Files.createDirectories(copies.resolve("0".repeat(32)));
    java.nio.file.Files.write(orphan.resolve("x.pdf"), Samples.PDF);
    Path leftover =
        java.nio.file.Files.createDirectories(copies.resolve(sent.item().path("id").asString()));
    java.nio.file.Files.write(leftover.resolve("a.pdf"), Samples.PDF);

    new ItemStore(temp.resolve("records"), List.of(), clock);

    assertThat(orphan).doesNotExist();
    assertThat(leftover).doesNotExist();
    assertThat(copies.resolve(open.item().path("id").asString()).resolve("b.pdf")).exists();
  }

  @Test
  void aQueuedMailSurvivesARestart() {
    Placed placed = queue(A, "k1", "a.pdf");

    ItemStore reopened = new ItemStore(temp.resolve("records"), List.of(), clock);
    MailSettings settings = MailerTest.settings(smtp.port(), MailSettings.Tls.NONE, null);
    new Outbox(reopened, new Mailer(settings), settings, ADDRESSES).process();

    assertThat(item(placed).path("state").asString()).isEqualTo("accepted");
    assertThat(smtp.accepted()).hasSize(1);
  }

  @Test
  void aFailingRunDoesNotStopTheSchedule() throws Exception {
    Outbox broken =
        new Outbox(store, null, MailerTest.settings(1, MailSettings.Tls.NONE, null), ADDRESSES) {
          @Override
          public synchronized void process() {
            throw new IllegalStateException("invented failure");
          }
        };
    OutboxSchedule.run(broken);

    queue(A, "k1", "a.pdf");
    MailDelivery delivery = MailDelivery.running(outbox(), Duration.ofMillis(20));
    try {
      for (int i = 0; i < 200 && smtp.accepted().isEmpty(); i++) {
        Thread.sleep(25);
      }
    } finally {
      delivery.destroy();
    }
    assertThat(smtp.accepted()).hasSize(1);
    assertThat(delivery.outbox()).isPresent();
    MailDelivery off = MailDelivery.off();
    off.destroy();
    assertThat(off.outbox()).isEmpty();
  }

  @Test
  void aMailInFlightIsNotDueAgain() {
    queue(A, "k1", "a.pdf");
    MailTask task = store.dueMail().getFirst();
    store.startAttempt(task);

    assertThat(store.dueMail()).isEmpty();
  }

  @Test
  void anOutboxOrRecordsItCannotWriteOrReadAreErrors() {
    Path outboxFolder = outboxFolder();
    outboxFolder.toFile().setWritable(false);
    try {
      org.assertj.core.api.Assertions.assertThatThrownBy(() -> queue(A, "k1", "a.pdf"))
          .isInstanceOf(java.io.UncheckedIOException.class);
    } finally {
      outboxFolder.toFile().setWritable(true);
    }
    Path items = temp.resolve("records/pending");
    items.toFile().setReadable(false);
    try {
      org.assertj.core.api.Assertions.assertThatThrownBy(() -> store.dueMail())
          .isInstanceOf(java.io.UncheckedIOException.class);
    } finally {
      items.toFile().setReadable(true);
    }
  }

  @Test
  void aScheduledRunSendsAndTheWaitBetweenAttemptsHasACap() {
    queue(A, "k1", "a.pdf");
    OutboxSchedule.run(outbox());
    assertThat(smtp.accepted()).hasSize(1);

    Placed late = queue(A, "k2", "b.pdf");
    MailTask task = store.dueMail().getFirst();
    store.finishAttempt(
        new MailTask(task.item(), task.company(), task.kind(), task.file(), 30, task.attachment()),
        new MailOutcome.Refused(451, "451 later"),
        40,
        Duration.ofMinutes(1));

    assertThat(file(late).path("next_attempt_at").asString()).isEqualTo("2026-12-30T19:00:00Z");
  }
}
