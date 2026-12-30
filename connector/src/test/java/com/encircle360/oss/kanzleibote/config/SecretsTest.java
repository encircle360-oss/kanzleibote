package com.encircle360.oss.kanzleibote.config;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class SecretsTest {

  private static final String VARIABLE = "KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD";

  @TempDir Path temp;

  @Test
  void isOptionalAndComesFromTheValueOrTheFile() throws IOException {
    Path file = Files.writeString(temp.resolve("password"), "invented-password\n");

    assertThat(Secrets.optional(null, null, VARIABLE)).isNull();
    assertThat(Secrets.optional("", "", VARIABLE)).isNull();
    assertThat(Secrets.optional("invented-password", null, VARIABLE))
        .isEqualTo("invented-password");
    assertThat(Secrets.optional(null, file.toString(), VARIABLE)).isEqualTo("invented-password");
    assertThatThrownBy(() -> Secrets.optional("x", file.toString(), VARIABLE))
        .hasMessage(
            "set either KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD or"
                + " KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD_FILE, not both");
  }
}
