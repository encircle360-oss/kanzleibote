package com.encircle360.oss.kanzleibote.watcher;

import com.encircle360.oss.kanzleibote.delivery.CompanyView;
import com.encircle360.oss.kanzleibote.delivery.Offer;
import com.encircle360.oss.kanzleibote.delivery.Routing;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.TreeMap;
import org.springframework.boot.health.contributor.Health;
import org.springframework.boot.health.contributor.HealthIndicator;
import org.springframework.stereotype.Component;

/**
 * The health component {@code delivery}: the enabled modes and, per allowed company and kind, which
 * mode serves it (with the folder site and folder in folder mode, never an address); the allowed
 * companies nothing knows, and the companies found on two folder sites. Always up: a problem of one
 * company never blocks another.
 */
@Component("delivery")
public class DeliveryHealthIndicator implements HealthIndicator {

  private final Routing routing;

  public DeliveryHealthIndicator(Routing routing) {
    this.routing = routing;
  }

  @Override
  public Health health() {
    Map<String, Object> companies = new TreeMap<>();
    for (CompanyView company : routing.companies().values()) {
      if (!company.allowed()) {
        continue;
      }
      Map<String, Object> kinds = new LinkedHashMap<>();
      for (Offer offer : company.offers()) {
        Map<String, Object> kind = new LinkedHashMap<>();
        kind.put("mode", offer.mode().json());
        if (offer.folder() != null) {
          kind.put("site", company.site());
          kind.put("folder", offer.folder());
        }
        kinds.put(offer.kind().key(), kind);
      }
      companies.put(company.company(), kinds);
    }
    return Health.up()
        .withDetail("modes", routing.modes().stream().map(mode -> mode.json()).toList())
        .withDetail("companies", companies)
        .withDetail("missingCompanies", routing.missing())
        .withDetail("conflictingCompanies", routing.conflicts())
        .build();
  }
}
