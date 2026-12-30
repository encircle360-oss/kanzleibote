package com.encircle360.oss.kanzleibote.config;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/**
 * The bearer token every caller presents. Compared in constant time over SHA-256 digests, so that
 * neither content nor length leaks through timing; never logged and never shown.
 */
public final class ApiToken {

  public static final String VARIABLE = "KANZLEIBOTE_API_TOKEN";
  public static final int MIN_LENGTH = 32;

  private final byte[] digest;

  public ApiToken(String token) {
    if (token == null || token.length() < MIN_LENGTH) {
      throw new InvalidConfigurationException(
          VARIABLE + " must be set and at least " + MIN_LENGTH + " characters long");
    }
    this.digest = sha256(token);
  }

  /** Whether the value of an Authorization header carries this token. */
  public boolean matches(String authorization) {
    String presented =
        authorization != null && authorization.startsWith("Bearer ")
            ? authorization.substring(7)
            : "";
    return MessageDigest.isEqual(digest, sha256(presented));
  }

  @Override
  public String toString() {
    return "ApiToken[hidden]";
  }

  private static byte[] sha256(String value) {
    try {
      return MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException(e);
    }
  }
}
