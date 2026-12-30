package com.encircle360.oss.kanzleibote.web;

import com.encircle360.oss.kanzleibote.config.ApiToken;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Set;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

/** Every request but the two probes needs the bearer token; nothing else is shown without it. */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
public class BearerTokenFilter extends OncePerRequestFilter {

  static final Set<String> OPEN = Set.of("/actuator/health/liveness", "/actuator/health/readiness");

  private static final org.slf4j.Logger LOG =
      org.slf4j.LoggerFactory.getLogger(BearerTokenFilter.class);

  static final long LOG_EVERY_NANOS = 60_000_000_000L;

  private final ApiToken token;
  private final java.util.concurrent.atomic.AtomicLong refusals =
      new java.util.concurrent.atomic.AtomicLong();
  private long lastLogged = System.nanoTime() - LOG_EVERY_NANOS;

  private synchronized boolean due(long now) {
    if (now - lastLogged < LOG_EVERY_NANOS) {
      return false;
    }
    lastLogged = now;
    return true;
  }

  public BearerTokenFilter(ApiToken token) {
    this.token = token;
  }

  @Override
  protected void doFilterInternal(
      HttpServletRequest request, HttpServletResponse response, FilterChain chain)
      throws ServletException, IOException {
    boolean open = "GET".equals(request.getMethod()) && OPEN.contains(request.getRequestURI());
    if (open || token.matches(request.getHeader("Authorization"))) {
      chain.doFilter(request, response);
      return;
    }
    // The address and the path, never the header: it may hold a token that is nearly right. At
    // most one line a minute, with the number of refusals since the last one.
    long refused = refusals.incrementAndGet();
    if (due(System.nanoTime())) {
      refusals.set(0);
      LOG.warn(
          "refused {} call(s) without a valid token, the last from {} to {} {}",
          refused,
          request.getRemoteAddr(),
          request.getMethod(),
          request.getRequestURI());
    }
    byte[] body =
        "{\"error\":\"unauthorized\",\"message\":\"missing or wrong bearer token\"}"
            .getBytes(StandardCharsets.UTF_8);
    response.setStatus(HttpServletResponse.SC_UNAUTHORIZED);
    response.setHeader("WWW-Authenticate", "Bearer");
    response.setContentType("application/json");
    response.setContentLength(body.length);
    response.getOutputStream().write(body);
  }
}
