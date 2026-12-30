package com.encircle360.oss.kanzleibote.mail;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.testing.FakeSmtp;
import com.encircle360.oss.kanzleibote.testing.Samples;
import jakarta.mail.MessagingException;
import java.io.IOException;
import java.net.ServerSocket;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.Map;
import org.eclipse.angus.mail.smtp.SMTPAddressFailedException;
import org.eclipse.angus.mail.smtp.SMTPSenderFailedException;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.mail.MailSendException;

class MailerTest {

  @TempDir Path temp;

  static MailSettings settings(int port, MailSettings.Tls tls, String username) {
    return new MailSettings(
        "127.0.0.1",
        port,
        tls,
        username,
        username == null ? null : "invented-password",
        "connector@example.invalid",
        20L * 1024 * 1024,
        10,
        3,
        Duration.ofMinutes(1));
  }

  private Path pdf() throws IOException {
    return Files.write(temp.resolve("ER-2026-0041.pdf"), Samples.PDF);
  }

  @Test
  void sendsTheDocumentAsTheOnlyAttachmentOfOneMail() throws IOException {
    try (FakeSmtp smtp = new FakeSmtp()) {
      Mailer mailer = new Mailer(settings(smtp.port(), MailSettings.Tls.NONE, null));

      MailOutcome outcome = mailer.send("invoices@upload.invalid", "ER-2026-0041.pdf", pdf());

      assertThat(outcome).isEqualTo(new MailOutcome.Accepted());
      assertThat(smtp.recipients()).containsExactly("<invoices@upload.invalid>");
      assertThat(smtp.accepted())
          .singleElement()
          .asString()
          .contains("Subject: ER-2026-0041.pdf")
          .contains("filename=ER-2026-0041.pdf")
          .contains("From: connector@example.invalid");
    }
  }

  @Test
  void reportsTheServersReplyCodeAndText() throws IOException {
    try (FakeSmtp smtp = new FakeSmtp()) {
      smtp.reply("550 5.7.1 attachment refused").reply("451 4.3.0 try again later");
      Mailer mailer = new Mailer(settings(smtp.port(), MailSettings.Tls.NONE, null));

      MailOutcome refused = mailer.send("invoices@upload.invalid", "a.pdf", pdf());
      MailOutcome later = mailer.send("invoices@upload.invalid", "a.pdf", pdf());

      assertThat(refused).isEqualTo(new MailOutcome.Refused(550, "550 5.7.1 attachment refused"));
      assertThat(((MailOutcome.Refused) refused).transientFailure()).isFalse();
      assertThat(((MailOutcome.Refused) later).code()).isEqualTo(451);
      assertThat(((MailOutcome.Refused) later).transientFailure()).isTrue();
    }
  }

  @Test
  void reportsNoReplyWhenNoServerListens() throws IOException {
    int port;
    try (ServerSocket socket = new ServerSocket(0)) {
      port = socket.getLocalPort();
    }
    for (MailSettings.Tls tls : MailSettings.Tls.values()) {
      Mailer mailer = new Mailer(settings(port, tls, "connector"));

      MailOutcome outcome = mailer.send("invoices@upload.invalid", "a.pdf", pdf());

      assertThat(outcome).isInstanceOf(MailOutcome.NotReached.class);
      assertThat(((MailOutcome.NotReached) outcome).reason())
          .startsWith("no reply from the mail server (")
          .doesNotContain("invoices@upload.invalid");
    }
  }

  @Test
  void findsTheReplyCodeAnywhereInTheChainOfCauses() {
    MessagingException address = new MessagingException("sending failed");
    address.setNextException(
        new SMTPAddressFailedException(null, "RCPT", 553, "553 5.1.3 bad recipient"));
    assertThat(Mailer.outcome(new MailSendException(Map.of(new Object(), address))))
        .isEqualTo(new MailOutcome.Refused(553, "553 5.1.3 bad recipient"));
    assertThat(
            Mailer.outcome(
                new MessagingException(
                    "x", new SMTPSenderFailedException(null, "MAIL", 530, "530 5.7.0 sign in"))))
        .isEqualTo(new MailOutcome.Refused(530, "530 5.7.0 sign in"));
    assertThat(Mailer.outcome(new MailSendException("none")))
        .isEqualTo(new MailOutcome.NotReached("no reply from the mail server (MailSendException)"));
    assertThat(Mailer.outcome(new MessagingException("broken")))
        .isEqualTo(
            new MailOutcome.NotReached("no reply from the mail server (MessagingException)"));
  }

  @Test
  void neverShowsThePasswordInItsSettings() {
    assertThat(settings(25, MailSettings.Tls.STARTTLS, "connector").toString())
        .isEqualTo("MailSettings[127.0.0.1:25, STARTTLS]")
        .doesNotContain("invented-password");
  }
}
