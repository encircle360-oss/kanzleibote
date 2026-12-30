package com.encircle360.oss.kanzleibote.mail;

import java.time.Duration;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.DisposableBean;

/** Runs the outbox at a fixed delay on a thread of its own; a failed run never stops the next. */
public class OutboxSchedule implements DisposableBean {

  private static final Logger LOG = LoggerFactory.getLogger(OutboxSchedule.class);

  private final ScheduledExecutorService executor;

  public OutboxSchedule(Outbox outbox, Duration interval) {
    executor =
        Executors.newSingleThreadScheduledExecutor(
            runnable -> Thread.ofPlatform().name("outbox").daemon().unstarted(runnable));
    executor.scheduleWithFixedDelay(
        () -> run(outbox), interval.toMillis(), interval.toMillis(), TimeUnit.MILLISECONDS);
  }

  static void run(Outbox outbox) {
    try {
      outbox.process();
    } catch (RuntimeException e) {
      LOG.warn("the outbox run failed: {}", e.getClass().getSimpleName());
    }
  }

  @Override
  public void destroy() {
    executor.shutdownNow();
  }
}
