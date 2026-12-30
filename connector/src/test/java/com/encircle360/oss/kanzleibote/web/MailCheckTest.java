package com.encircle360.oss.kanzleibote.web;

import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.check.Document;
import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.testing.Samples;
import java.util.List;
import org.junit.jupiter.api.Test;

class MailCheckTest {

  private static final byte[] TIFF = {'I', 'I', '*', 0, 8, 0, 0, 0};

  @Test
  void takesPdfAndTiffWithinTheEncodedSize() {
    assertThatCode(() ->
            MailCheck.check(
                List.of(new Document("a.pdf", Samples.PDF), new Document("b.tif", TIFF)),
                1024 * 1024))
        .doesNotThrowAnyException();
  }

  @Test
  void refusesOtherTypesAndMailsLargerThanTheLimitOnceEncoded() {
    assertThatThrownBy(
            () -> MailCheck.check(List.of(new Document("a.xml", Samples.XML)), 1024 * 1024))
        .isInstanceOfSatisfying(
            Refusal.class,
            r ->
                org.assertj.core.api.Assertions.assertThat(r.code())
                    .isEqualTo("unsupported_type_for_mail"));
    byte[] large = new byte[3 * 1024];
    long limit = MailCheck.OVERHEAD_BYTES + 4 * 1024 - 1;
    assertThatThrownBy(() -> MailCheck.check(List.of(new Document("a.pdf", large)), limit))
        .isInstanceOfSatisfying(
            Refusal.class,
            r -> org.assertj.core.api.Assertions.assertThat(r.status()).isEqualTo(413));
    assertThatCode(() -> MailCheck.check(List.of(new Document("a.pdf", large)), limit + 1))
        .doesNotThrowAnyException();
  }
}
