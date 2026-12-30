package com.encircle360.oss.kanzleibote.mail;

import java.util.Optional;
import org.springframework.beans.factory.DisposableBean;

/**
 * The outbox of mail mode and its schedule, or nothing while mail mode is off. Whether mail mode is
 * on is decided when the connector starts, not when the native image is built.
 */
public final class MailDelivery implements DisposableBean {

  private final Outbox outbox;
  private final OutboxSchedule schedule;

  private MailDelivery(Outbox outbox, OutboxSchedule schedule) {
    this.outbox = outbox;
    this.schedule = schedule;
  }

  public static MailDelivery off() {
    return new MailDelivery(null, null);
  }

  public static MailDelivery running(Outbox outbox, java.time.Duration interval) {
    return new MailDelivery(outbox, new OutboxSchedule(outbox, interval));
  }

  public Optional<Outbox> outbox() {
    return Optional.ofNullable(outbox);
  }

  @Override
  public void destroy() {
    if (schedule != null) {
      schedule.destroy();
    }
  }
}
