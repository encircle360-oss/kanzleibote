package com.encircle360.oss.kanzleibote.config;

import org.springframework.boot.diagnostics.AbstractFailureAnalyzer;
import org.springframework.boot.diagnostics.FailureAnalysis;

/** Shows a configuration problem at start instead of a stack trace. */
public class InvalidConfigurationFailureAnalyzer
    extends AbstractFailureAnalyzer<InvalidConfigurationException> {

  @Override
  protected FailureAnalysis analyze(Throwable rootFailure, InvalidConfigurationException cause) {
    return new FailureAnalysis(
        cause.getMessage(),
        "Set "
            + ApiToken.VARIABLE
            + " or "
            + ApiToken.FILE_VARIABLE
            + " and the keys under kanzleibote.* as docs/en/connector.md describes.",
        cause);
  }
}
