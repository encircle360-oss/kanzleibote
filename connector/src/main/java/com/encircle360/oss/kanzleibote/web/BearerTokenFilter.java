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

  private final ApiToken token;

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
