package com.encircle360.oss.kanzleibote.config;

import com.encircle360.oss.kanzleibote.result.ResultLog;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import java.time.Clock;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.env.Environment;

@Configuration(proxyBeanMethods = false)
public class KanzleiboteConfiguration {

  @Bean
  ApiToken apiToken(Environment environment) {
    return ApiToken.configured(
        environment.getProperty("kanzleibote.api-token"),
        environment.getProperty("kanzleibote.api-token-file"));
  }

  @Bean
  ItemStore itemStore(KanzleiboteProperties properties) {
    KanzleiboteProperties.Watcher watcher = properties.watcher();
    return new ItemStore(
        properties.root(),
        properties.archive(),
        new ResultLog(watcher.logDirectory(), watcher.zone()),
        Clock.systemUTC());
  }
}
