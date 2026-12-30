package com.encircle360.oss.kanzleibote.mail;

import com.encircle360.oss.kanzleibote.config.KanzleiboteProperties;
import com.encircle360.oss.kanzleibote.config.Secrets;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.env.Environment;

/** The outbox of mail mode; only with kanzleibote.modes.mail.enabled. */
@Configuration(proxyBeanMethods = false)
@ConditionalOnProperty(name = "kanzleibote.modes.mail.enabled", havingValue = "true")
public class MailConfiguration {

  @Bean
  MailSettings mailSettings(KanzleiboteProperties properties, Environment environment) {
    KanzleiboteProperties.Mail mail = properties.modes().mail();
    return new MailSettings(
        mail.smtp().host(),
        mail.smtp().port(),
        mail.smtp().tlsMode(),
        mail.smtp().username(),
        Secrets.optional(
            environment.getProperty("kanzleibote.modes.mail.smtp.password"),
            environment.getProperty("kanzleibote.modes.mail.smtp.password-file"),
            "KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD"),
        mail.smtp().from(),
        mail.limits().maxBytes().toBytes(),
        mail.limits().maxAttachments(),
        mail.retry().attempts(),
        mail.retry().backoff());
  }

  @Bean
  Outbox outbox(ItemStore store, MailSettings settings, KanzleiboteProperties properties) {
    return new Outbox(store, new Mailer(settings), settings, properties.modes().mail().addresses());
  }

  @Bean
  OutboxSchedule outboxSchedule(Outbox outbox, KanzleiboteProperties properties) {
    return new OutboxSchedule(outbox, properties.modes().mail().pollInterval());
  }
}
