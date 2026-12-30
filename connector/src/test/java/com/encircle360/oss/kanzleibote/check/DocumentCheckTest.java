package com.encircle360.oss.kanzleibote.check;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.testing.Samples;
import java.util.Map;
import org.junit.jupiter.api.Test;

class DocumentCheckTest {

  @Test
  void passesASingleDocument() {
    assertThat(DocumentCheck.documents(Kind.INVOICE_IN, "a.pdf", Samples.PDF))
        .extracting(Document::name)
        .containsExactly("a.pdf");
  }

  @Test
  void unpacksAZipForADocumentFolder() {
    byte[] zip = Samples.zip(Map.of("a.pdf", Samples.PDF));
    assertThat(DocumentCheck.documents(Kind.OTHER, "batch.zip", zip))
        .extracting(Document::name)
        .containsExactly("a.pdf");
  }

  @Test
  void keepsAZipForTheXmlInterfacePacked() {
    byte[] zip = Samples.zip(Map.of("document.xml", Samples.XML));
    var documents = DocumentCheck.documents(Kind.PACKAGE, "export.zip", zip);
    assertThat(documents)
        .singleElement()
        .satisfies(d -> assertThat(d.content().open().readAllBytes()).isEqualTo(zip));
  }

  @Test
  void refusesAnythingButAZipForTheXmlInterface() {
    assertThatThrownBy(() -> DocumentCheck.documents(Kind.PACKAGE, "a.pdf", Samples.PDF))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.code()).isEqualTo("zip_required"));
  }

  @Test
  void refusesEmptyOversizedAndMismatchingFiles() {
    assertThatThrownBy(() -> DocumentCheck.checkSingle("a.pdf", new byte[0]))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.code()).isEqualTo("empty"));
    assertThatThrownBy(
            () -> DocumentCheck.checkSingle("a.pdf", new byte[Limits.MAX_FILE_BYTES + 1]))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.status()).isEqualTo(413));
    assertThatThrownBy(() -> DocumentCheck.checkSingle("a.pdf", Samples.PNG))
        .isInstanceOfSatisfying(
            Refusal.class, r -> assertThat(r.code()).isEqualTo("content_mismatch"));
  }
}
