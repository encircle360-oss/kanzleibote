package com.encircle360.oss.kanzleibote.web;

import com.encircle360.oss.kanzleibote.check.Refusal;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import tools.jackson.databind.node.JsonNodeFactory;
import tools.jackson.databind.node.ObjectNode;

/** Every refusal as {@code {"error": code, "message": text}} with its status. */
@RestControllerAdvice
public class RefusalAdvice {

  @ExceptionHandler(Refusal.class)
  public ResponseEntity<ObjectNode> refused(Refusal refusal) {
    ObjectNode body = JsonNodeFactory.instance.objectNode();
    body.put("error", refusal.code());
    body.put("message", refusal.getMessage());
    return ResponseEntity.status(refusal.status()).body(body);
  }
}
