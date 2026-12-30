package com.encircle360.oss.kanzleibote.mail;

import jakarta.mail.MessagingException;
import jakarta.mail.internet.MimeMessage;
import java.nio.file.Path;
import java.util.Properties;
import org.eclipse.angus.mail.smtp.SMTPAddressFailedException;
import org.eclipse.angus.mail.smtp.SMTPSendFailedException;
import org.eclipse.angus.mail.smtp.SMTPSenderFailedException;
import org.springframework.core.io.FileSystemResource;
import org.springframework.mail.MailException;
import org.springframework.mail.javamail.JavaMailSenderImpl;
import org.springframework.mail.javamail.MimeMessageHelper;

/** Sends one document as the attachment of one mail and reports what the server said. */
public class Mailer {

  private final JavaMailSenderImpl sender;
  private final String from;

  public Mailer(MailSettings settings) {
    this.from = settings.from();
    this.sender = new JavaMailSenderImpl();
    boolean implicit = settings.tls() == MailSettings.Tls.IMPLICIT;
    String protocol = implicit ? "smtps" : "smtp";
    sender.setProtocol(protocol);
    sender.setHost(settings.host());
    sender.setPort(settings.port());
    sender.setUsername(settings.username());
    sender.setPassword(settings.password());
    sender.setDefaultEncoding("UTF-8");
    Properties properties = new Properties();
    String prefix = "mail." + protocol + ".";
    properties.setProperty(prefix + "auth", String.valueOf(settings.username() != null));
    properties.setProperty(prefix + "connectiontimeout", "10000");
    properties.setProperty(prefix + "timeout", "30000");
    properties.setProperty(prefix + "writetimeout", "30000");
    properties.setProperty(prefix + "ssl.checkserveridentity", "true");
    if (settings.tls() == MailSettings.Tls.STARTTLS) {
      properties.setProperty(prefix + "starttls.enable", "true");
      properties.setProperty(prefix + "starttls.required", "true");
    }
    sender.setJavaMailProperties(properties);
  }

  /** Sends the file as the only attachment of a mail to the address. */
  public MailOutcome send(String to, String name, Path attachment) {
    try {
      MimeMessage message = sender.createMimeMessage();
      MimeMessageHelper helper = new MimeMessageHelper(message, true, "UTF-8");
      helper.setFrom(from);
      helper.setTo(to);
      helper.setSubject(name);
      helper.setText(name);
      helper.addAttachment(name, new FileSystemResource(attachment));
      sender.send(message);
      return new MailOutcome.Accepted();
    } catch (MessagingException | MailException e) {
      return outcome(e);
    }
  }

  /** The server's reply in the chain of causes, or no reply. */
  static MailOutcome outcome(Throwable failure) {
    for (Throwable cause = failure; cause != null; cause = next(cause)) {
      int code = code(cause);
      if (code > 0) {
        return new MailOutcome.Refused(code, String.valueOf(cause.getMessage()).strip());
      }
    }
    return new MailOutcome.NotReached(
        "no reply from the mail server (" + root(failure).getClass().getSimpleName() + ")");
  }

  private static int code(Throwable cause) {
    if (cause instanceof SMTPSendFailedException e) {
      return e.getReturnCode();
    }
    if (cause instanceof SMTPAddressFailedException e) {
      return e.getReturnCode();
    }
    if (cause instanceof SMTPSenderFailedException e) {
      return e.getReturnCode();
    }
    return 0;
  }

  private static Throwable next(Throwable cause) {
    if (cause instanceof org.springframework.mail.MailSendException e
        && !e.getFailedMessages().isEmpty()) {
      return e.getFailedMessages().values().iterator().next();
    }
    if (cause instanceof MessagingException e && e.getNextException() != null) {
      return e.getNextException();
    }
    return cause.getCause();
  }

  private static Throwable root(Throwable failure) {
    Throwable root = failure;
    while (next(root) != null) {
      root = next(root);
    }
    return root;
  }
}
