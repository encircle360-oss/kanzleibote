package com.encircle360.oss.kanzleibote.mail;

import com.encircle360.oss.kanzleibote.config.KanzleiboteProperties;
import com.encircle360.oss.kanzleibote.config.Secrets;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.env.Environment;

/**
 * The outbox of mail mode. It is decided at start whether mail mode is on, as conditions on beans
 * are fixed when the native image is built.
 */
@Configuration(proxyBeanMethods = false)
public class MailConfiguration {

  @Bean
  MailDelivery mailDelivery(
      ItemStore store, KanzleiboteProperties properties, Environment environment) {
    KanzleiboteProperties.Mail mail = properties.modes().mail();
    if (!mail.enabled()) {
      return MailDelivery.off();
    }
    MailSettings settings =
        new MailSettings(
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
    return MailDelivery.running(
        new Outbox(store, new Mailer(settings), settings, mail.addresses()), mail.pollInterval());
  }
}
