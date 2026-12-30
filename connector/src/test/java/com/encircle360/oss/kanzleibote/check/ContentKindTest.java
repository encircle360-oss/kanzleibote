package com.encircle360.oss.kanzleibote.check;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.testing.Samples;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import org.junit.jupiter.api.Test;

class ContentKindTest {

  @Test
  void recognisesEveryAllowedType() {
    assertThat(ContentKind.sniff(Samples.PDF)).contains(ContentKind.PDF);
    assertThat(ContentKind.sniff(Samples.PNG)).contains(ContentKind.PNG);
    assertThat(ContentKind.sniff(ascii("GIF87a..."))).contains(ContentKind.GIF);
    assertThat(ContentKind.sniff(ascii("GIF89a..."))).contains(ContentKind.GIF);
    assertThat(ContentKind.sniff(new byte[] {(byte) 0xff, (byte) 0xd8, (byte) 0xff, 0}))
        .contains(ContentKind.JPEG);
    assertThat(ContentKind.sniff(new byte[] {'I', 'I', '*', 0})).contains(ContentKind.TIFF);
    assertThat(ContentKind.sniff(new byte[] {'M', 'M', 0, '*'})).contains(ContentKind.TIFF);
    assertThat(ContentKind.sniff(Samples.XML)).contains(ContentKind.XML);
    assertThat(ContentKind.sniff(Samples.zip(Map.of("a.pdf", Samples.PDF))))
        .contains(ContentKind.ZIP);
    assertThat(ContentKind.sniff(new byte[] {'P', 'K', 5, 6})).contains(ContentKind.ZIP);
  }

  @Test
  void acceptsXmlWithByteOrderMark() {
    byte[] bom = {(byte) 0xef, (byte) 0xbb, (byte) 0xbf, '<', 'a', '/', '>'};
    assertThat(ContentKind.sniff(bom)).contains(ContentKind.XML);
  }

  @Test
  void refusesXmlWithDtdOrEntities() {
    assertThat(ContentKind.sniff(ascii("<?xml version=\"1.0\"?><!DOCTYPE x><x/>"))).isEmpty();
    assertThat(ContentKind.sniff(ascii("<x><!ENTITY a \"b\"></x>"))).isEmpty();
  }

  @Test
  void recognisesNothingElse() {
    assertThat(ContentKind.sniff(ascii("MZ\u0090\u0000"))).isEmpty();
    assertThat(ContentKind.sniff(new byte[0])).isEmpty();
  }

  @Test
  void mapsExtensionsCaseInsensitively() {
    assertThat(ContentKind.ofName("a.JPEG")).contains(ContentKind.JPEG);
    assertThat(ContentKind.ofName("a.tif")).contains(ContentKind.TIFF);
    assertThat(ContentKind.ofName("noextension")).isEmpty();
    assertThat(ContentKind.ofName(".pdf")).isEmpty();
  }

  private static byte[] ascii(String text) {
    return text.getBytes(StandardCharsets.ISO_8859_1);
  }
}
