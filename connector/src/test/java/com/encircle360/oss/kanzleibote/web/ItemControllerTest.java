package com.encircle360.oss.kanzleibote.web;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.testing.Samples;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;

class ItemControllerTest {

  @Test
  void findsTheFileNameAmongOtherParameters() {
    assertThat(ItemController.filename("=x&novalue&other=1&filename=a%20b.pdf"))
        .isEqualTo("a b.pdf");
  }

  @Test
  void readsABodyOfItsDeclaredLength() throws Exception {
    MockHttpServletRequest request = new MockHttpServletRequest();
    request.setContent(Samples.PDF);

    assertThat(ItemController.body(request)).isEqualTo(Samples.PDF);
  }

  @Test
  void refusesABodyWithoutLengthEmptyOrShorterThanDeclared() {
    MockHttpServletRequest chunked = new MockHttpServletRequest();
    assertRefused(chunked, "length_required");

    MockHttpServletRequest empty = new MockHttpServletRequest();
    empty.setContent(new byte[0]);
    assertRefused(empty, "empty");

    MockHttpServletRequest shorter =
        new MockHttpServletRequest() {
          @Override
          public long getContentLengthLong() {
            return Samples.PDF.length + 10L;
          }
        };
    shorter.setContent(Samples.PDF);
    assertRefused(shorter, "incomplete_body");
  }

  private static void assertRefused(MockHttpServletRequest request, String code) {
    assertThatThrownBy(() -> ItemController.body(request))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.code()).isEqualTo(code));
  }
}
