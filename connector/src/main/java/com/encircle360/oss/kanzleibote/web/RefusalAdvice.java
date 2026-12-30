package com.encircle360.oss.kanzleibote.web;

import com.encircle360.oss.kanzleibote.check.Refusal;
import java.util.Locale;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.ResponseEntity;
import org.springframework.web.ErrorResponse;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import tools.jackson.databind.node.JsonNodeFactory;
import tools.jackson.databind.node.ObjectNode;

/**
 * Every refusal and every error as {@code {"error": code, "message": text}} with its status: the
 * connector's own refusals with their codes, Spring's errors (unknown route, wrong method, …) with
 * a code from their status, and anything else as {@code internal_error} without details.
 */
@RestControllerAdvice
public class RefusalAdvice {

  private static final Logger LOG = LoggerFactory.getLogger(RefusalAdvice.class);

  @ExceptionHandler(Refusal.class)
  public ResponseEntity<ObjectNode> refused(Refusal refusal) {
    return body(refusal.status(), refusal.code(), refusal.getMessage());
  }

  @ExceptionHandler(Exception.class)
  public ResponseEntity<ObjectNode> failed(Exception failure) {
    if (failure instanceof ErrorResponse response) {
      HttpStatusCode status = response.getStatusCode();
      return body(status.value(), code(status), "the request cannot be served");
    }
    LOG.error("the request failed: {}", failure.getClass().getSimpleName(), failure);
    return body(500, "internal_error", "the request failed");
  }

  /** A code from a status, such as {@code not_found} or {@code method_not_allowed}. */
  static String code(HttpStatusCode status) {
    HttpStatus known = HttpStatus.resolve(status.value());
    return known == null ? "error_" + status.value() : known.name().toLowerCase(Locale.ROOT);
  }

  static ResponseEntity<ObjectNode> body(int status, String code, String message) {
    ObjectNode body = JsonNodeFactory.instance.objectNode();
    body.put("error", code);
    body.put("message", message);
    return ResponseEntity.status(status).body(body);
  }
}
