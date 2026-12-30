package com.encircle360.oss.kanzleibote.web;

import static org.assertj.core.api.Assertions.assertThat;

import jakarta.servlet.RequestDispatcher;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatusCode;
import org.springframework.mock.web.MockHttpServletRequest;

class RefusalAdviceTest {

  @Test
  void anUnexpectedFailureIsAnInternalErrorWithoutDetails() {
    var answer = new RefusalAdvice().failed(new IllegalStateException("secret detail"));

    assertThat(answer.getStatusCode().value()).isEqualTo(500);
    assertThat(answer.getBody().path("error").asString()).isEqualTo("internal_error");
    assertThat(answer.getBody().toString()).doesNotContain("secret detail");
  }

  @Test
  void namesAStatusWithoutANameByItsNumber() {
    assertThat(RefusalAdvice.code(HttpStatusCode.valueOf(299))).isEqualTo("error_299");
    assertThat(RefusalAdvice.code(HttpStatusCode.valueOf(405))).isEqualTo("method_not_allowed");
  }

  @Test
  void theErrorPageAnswersInTheSameShape() {
    MockHttpServletRequest request = new MockHttpServletRequest();
    request.setAttribute(RequestDispatcher.ERROR_STATUS_CODE, 400);
    var answer = new JsonErrorController().error(request);
    assertThat(answer.getStatusCode().value()).isEqualTo(400);
    assertThat(answer.getBody().path("error").asString()).isEqualTo("bad_request");

    var unknown = new JsonErrorController().error(new MockHttpServletRequest());
    assertThat(unknown.getStatusCode().value()).isEqualTo(500);
  }
}
