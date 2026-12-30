package com.encircle360.oss.kanzleibote.config;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;

class ApiTokenTest {

  private static final String TOKEN = "t".repeat(40);

  @Test
  void matchesOnlyTheExactBearerToken() {
    ApiToken token = new ApiToken(TOKEN);
    assertThat(token.matches("Bearer " + TOKEN)).isTrue();
    assertThat(token.matches("Bearer " + TOKEN + "x")).isFalse();
    assertThat(token.matches(TOKEN)).isFalse();
    assertThat(token.matches("Basic " + TOKEN)).isFalse();
    assertThat(token.matches(null)).isFalse();
  }

  @Test
  void refusesMissingOrShortTokens() {
    assertThatThrownBy(() -> new ApiToken(null)).isInstanceOf(InvalidConfigurationException.class);
    assertThatThrownBy(() -> new ApiToken("short")).hasMessageContaining("KANZLEIBOTE_API_TOKEN");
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
