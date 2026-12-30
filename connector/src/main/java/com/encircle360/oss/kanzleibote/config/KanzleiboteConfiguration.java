package com.encircle360.oss.kanzleibote.config;

import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.result.ResultLog;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import java.time.Clock;
import java.util.TreeSet;
import org.springframework.beans.factory.annotation.Value;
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
  ItemStore itemStore(
      KanzleiboteProperties properties,
      @Value("${kanzleibote.records:/data/records}") java.nio.file.Path records) {
    KanzleiboteProperties.Watcher watcher = properties.watcher();
    return new ItemStore(
        properties.root(),
        records,
        new ResultLog(watcher.logDirectory(), watcher.zone()),
        Clock.systemUTC());
  }
}
