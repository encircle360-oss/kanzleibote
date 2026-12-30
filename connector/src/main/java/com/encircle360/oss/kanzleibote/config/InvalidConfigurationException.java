package com.encircle360.oss.kanzleibote.config;

/** A configuration the service cannot start with. */
public class InvalidConfigurationException extends RuntimeException {

  public InvalidConfigurationException(String message) {
    super(message);
  }
}
