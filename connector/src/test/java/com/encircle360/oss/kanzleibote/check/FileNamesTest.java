package com.encircle360.oss.kanzleibote.check;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

class FileNamesTest {

  @Test
  void refusesNamesNotInNfcInvisibleCharactersAndSuperscriptDeviceNames() {
    for (String name :
        new String[] {
          "a\u0308.pdf", "a\u200b.pdf", "abc\u202epdf.exe.pdf", "COM\u00b9.pdf", "lpt\u00b2.pdf"
        }) {
      org.assertj.core.api.Assertions.assertThatThrownBy(() -> FileNames.check(name))
          .as(name)
          .isInstanceOf(Refusal.class);
    }
    org.assertj.core.api.Assertions.assertThat(FileNames.check("\u00e4.pdf"))
        .isEqualTo("\u00e4.pdf");
  }

  @ParameterizedTest
  @ValueSource(
      strings = {
        "../x.pdf",
        "a/b.pdf",
        "a\\b.pdf",
        "C:x.pdf",
        ".hidden.pdf",
        "x.pdf.",
        " x.pdf",
        "con.pdf",
        "LPT1.pdf",
        "a\u0000.pdf",
        "a|b.pdf",
        "a..b.pdf",
        ""
      })
  void refusesDangerousNames(String name) {
    assertThatThrownBy(() -> FileNames.check(name))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.status()).isEqualTo(400));
  }

  @Test
  void refusesNullAndOverlongNames() {
    assertThatThrownBy(() -> FileNames.check(null)).isInstanceOf(Refusal.class);
    assertThatThrownBy(() -> FileNames.check("a".repeat(200) + ".pdf")).isInstanceOf(Refusal.class);
  }

  @ParameterizedTest
  @ValueSource(strings = {"x.exe", "x.docx", "x", "x.pdf.exe"})
  void refusesExtensionsOutsideTheList(String name) {
    assertThatThrownBy(() -> FileNames.check(name))
        .isInstanceOfSatisfying(
            Refusal.class, r -> assertThat(r.code()).isEqualTo("unsupported_type"));
  }

  @Test
  void acceptsUmlautsAndSpaces() {
    assertThat(FileNames.check("Rechnung März 2026.PDF")).isEqualTo("Rechnung März 2026.PDF");
  }
}
