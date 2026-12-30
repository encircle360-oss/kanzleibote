package com.encircle360.oss.kanzleibote.config;

import com.encircle360.oss.kanzleibote.store.ItemStore;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.env.Environment;

@Configuration(proxyBeanMethods = false)
public class KanzleiboteConfiguration {

  @Bean
  ApiToken apiToken(Environment environment) {
    return new ApiToken(environment.getProperty(ApiToken.VARIABLE));
  }

  @Bean
  ItemStore itemStore(KanzleiboteProperties properties) {
    return new ItemStore(
        properties.root(), properties.archive(), properties.watcher().logDirectory());
  }
}
