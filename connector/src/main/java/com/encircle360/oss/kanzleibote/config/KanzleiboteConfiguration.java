package com.encircle360.oss.kanzleibote.config;

import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.result.ResultLog;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import java.time.Clock;
import java.util.TreeSet;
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
  Companies companies(KanzleiboteProperties properties) {
    return new Companies(
        properties.companies().base(), new TreeSet<>(properties.companies().allowed()));
  }

  @Bean
  ItemStore itemStore(KanzleiboteProperties properties) {
    KanzleiboteProperties.Watcher watcher = properties.watcher();
    return new ItemStore(
        properties.root(),
        new ResultLog(watcher.logDirectory(), watcher.zone()),
        Clock.systemUTC());
  }
}
