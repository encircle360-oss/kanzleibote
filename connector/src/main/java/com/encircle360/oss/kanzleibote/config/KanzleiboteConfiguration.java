package com.encircle360.oss.kanzleibote.config;

import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.delivery.Routing;
import com.encircle360.oss.kanzleibote.folder.Site;
import com.encircle360.oss.kanzleibote.result.ResultLog;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import java.time.Clock;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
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

  /**
   * The folder sites: the default one of kanzleibote.root and the further ones; none without folder
   * mode.
   */
  @Bean
  List<Site> sites(KanzleiboteProperties properties) {
    List<Site> sites = new ArrayList<>();
    if (!properties.modes().folder().enabled()) {
      return sites;
    }
    KanzleiboteProperties.Watcher watcher = properties.watcher();
    sites.add(
        new Site(
            KanzleiboteProperties.DEFAULT_SITE,
            properties.root(),
            properties.companies().base(),
            watcher.status(),
            new ResultLog(watcher.logDirectory(), watcher.zone()),
            watcher.proc(),
            watcher.processName(),
            watcher.sessionDays()));
    for (KanzleiboteProperties.Site site : properties.modes().folder().sites()) {
      sites.add(
          new Site(
              site.name(),
              site.root(),
              site.companiesBase(),
              site.status(),
              new ResultLog(site.logDirectory(), site.zone()),
              site.proc(),
              site.processName(),
              site.sessionDays()));
    }
    return sites;
  }

  @Bean
  Routing routing(KanzleiboteProperties properties, List<Site> sites) {
    KanzleiboteProperties.Mail mail = properties.modes().mail();
    return new Routing(
        sites.isEmpty() ? null : new Companies(sites),
        mail.enabled(),
        mail.addresses(),
        new HashSet<>(properties.companies().allowed()),
        new HashSet<>(properties.companies().previousStore()));
  }

  @Bean
  ItemStore itemStore(
      KanzleiboteProperties properties,
      List<Site> sites,
      @Value("${kanzleibote.records:/data/records}") java.nio.file.Path records) {
    try {
      return new ItemStore(records, sites, Clock.systemUTC());
    } catch (java.io.UncheckedIOException e) {
      throw new InvalidConfigurationException(
          "kanzleibote.records "
              + records
              + " must be a folder the connector's user may write ("
              + e.getCause().getClass().getSimpleName()
              + "); a records folder must belong to that user");
    }
  }
}
