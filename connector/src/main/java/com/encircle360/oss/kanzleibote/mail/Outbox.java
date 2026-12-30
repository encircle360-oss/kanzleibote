package com.encircle360.oss.kanzleibote.mail;

import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import com.encircle360.oss.kanzleibote.store.MailTask;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Sends the mails of mail mode, one document per mail, with bounded retries. It logs the item, the
 * file name, the company and the kind with the outcome, never an address or content.
 */
public class Outbox {

  private static final Logger LOG = LoggerFactory.getLogger(Outbox.class);

  private final ItemStore store;
  private final Mailer mailer;
  private final MailSettings settings;
  private final Map<String, Map<Kind, String>> addresses;

  /**
   * Marks attempts a stop interrupted before anything else is sent.
   *
   * @param addresses the upload address per company and kind, read at the time of each attempt
   */
  public Outbox(
      ItemStore store,
      Mailer mailer,
      MailSettings settings,
      Map<String, Map<Kind, String>> addresses) {
    this.store = store;
    this.mailer = mailer;
    this.settings = settings;
    this.addresses = addresses;
    store.interruptOpenAttempts();
  }

  /** Makes one attempt for every file whose time has come. */
  public synchronized void process() {
    // An attempt still marked at the start of a run did not finish: whether its mail was accepted
    // is not known, so it is never sent again.
    store.interruptOpenAttempts();
    for (MailTask task : store.dueMail()) {
      String address =
          addresses
              .getOrDefault(task.company(), Map.of())
              .get(Kind.ofKey(task.kind()).orElseThrow());
      store.startAttempt(task);
      MailOutcome outcome =
          address == null
              ? new MailOutcome.NotReached("no upload address is configured for the kind any more")
              : mailer.send(address, task.file(), task.attachment());
      store.finishAttempt(task, outcome, settings.attempts(), settings.backoff());
      LOG.info(
          "mail of item {} file {} for company {} kind {}, attempt {}: {}",
          task.item(),
          task.file(),
          task.company(),
          task.kind(),
          task.attempts() + 1,
          describe(outcome));
    }
  }

  private static String describe(MailOutcome outcome) {
    return switch (outcome) {
      case MailOutcome.Accepted accepted -> "accepted by the mail server";
      case MailOutcome.Refused refused -> "refused with " + refused.code();
      case MailOutcome.NotReached notReached -> notReached.reason();
    };
  }
}
