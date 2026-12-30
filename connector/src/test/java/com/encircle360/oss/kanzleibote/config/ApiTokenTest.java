package com.encircle360.oss.kanzleibote.config;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class ApiTokenTest {

  private static final String TOKEN = "t".repeat(40);

  @TempDir Path temp;

  @Test
  void matchesOnlyTheExactBearerToken() {
    ApiToken token = new ApiToken(TOKEN);
    assertThat(token.matches("Bearer " + TOKEN)).isTrue();
    assertThat(token.matches("Bearer " + TOKEN + "x")).isFalse();
    assertThat(token.matches(TOKEN)).isFalse();
    assertThat(token.matches("Basic " + TOKEN)).isFalse();
    assertThat(token.matches(null)).isFalse();
    assertThat(token.matches("bearer " + TOKEN)).isTrue();
    assertThat(token.matches("BEARER " + TOKEN)).isTrue();
  }

  @Test
  void refusesMissingOrShortTokens() {
    assertThatThrownBy(() -> new ApiToken(null)).isInstanceOf(InvalidConfigurationException.class);
    assertThatThrownBy(() -> new ApiToken("short")).hasMessageContaining("KANZLEIBOTE_API_TOKEN");
  }

  @Test
  void comesFromTheValueOrFromAFileOfOneLine() throws IOException {
    assertThat(ApiToken.configured(TOKEN, null).matches("Bearer " + TOKEN)).isTrue();
    assertThat(ApiToken.configured(TOKEN, "").matches("Bearer " + TOKEN)).isTrue();
    for (String content : new String[] {TOKEN, TOKEN + "\n", TOKEN + "\r\n"}) {
      Path file = temp.resolve("token");
      Files.writeString(file, content);

      assertThat(ApiToken.configured(null, file.toString()).matches("Bearer " + TOKEN)).isTrue();
      assertThat(ApiToken.configured("", file.toString()).matches("Bearer " + TOKEN)).isTrue();
    }
  }

  @Test
  void refusesBothAMissingFileAndAFileOfSeveralLines() throws IOException {
    Path file = temp.resolve("token");
    Files.writeString(file, TOKEN);
    assertThatThrownBy(() -> ApiToken.configured(TOKEN, file.toString()))
        .hasMessage("set either KANZLEIBOTE_API_TOKEN or KANZLEIBOTE_API_TOKEN_FILE, not both");
    assertThatThrownBy(() -> ApiToken.configured(null, temp.resolve("missing").toString()))
        .hasMessageContaining("KANZLEIBOTE_API_TOKEN_FILE names")
        .hasMessageEndingWith("which cannot be read");
    for (String content : new String[] {TOKEN + "\n" + TOKEN, TOKEN + "\r" + TOKEN + "\n"}) {
      Files.writeString(file, content);
      assertThatThrownBy(() -> ApiToken.configured(null, file.toString()))
          .hasMessageEndingWith("which holds more than one line")
          .hasMessageNotContaining(TOKEN);
    }
    assertThatThrownBy(() -> ApiToken.configured(null, null))
        .hasMessageContaining("KANZLEIBOTE_API_TOKEN or KANZLEIBOTE_API_TOKEN_FILE must be set");
  }

  @Test
  void neverShowsTheToken() {
    assertThat(new ApiToken(TOKEN).toString()).doesNotContain(TOKEN);
  }

  @Test
  void theFailureAnalysisNamesTheVariable() {
    var analysis =
        new InvalidConfigurationFailureAnalyzer().analyze(new InvalidConfigurationException("x"));
    assertThat(analysis.getAction()).contains("KANZLEIBOTE_API_TOKEN");
  }
}
