package com.encircle360.oss.kanzleibote.web;

import jakarta.servlet.RequestDispatcher;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.boot.webmvc.error.ErrorController;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.node.ObjectNode;

/** Errors that reach the servlet container's error page answer in the same shape as refusals. */
@RestController
public class JsonErrorController implements ErrorController {

  @RequestMapping("/error")
  public ResponseEntity<ObjectNode> error(HttpServletRequest request) {
    Object status = request.getAttribute(RequestDispatcher.ERROR_STATUS_CODE);
    int code = status instanceof Integer value ? value : 500;
    return RefusalAdvice.body(
        code, RefusalAdvice.code(HttpStatusCode.valueOf(code)), "the request cannot be served");
  }
}
