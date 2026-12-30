package com.encircle360.oss.kanzleibote.config;

import com.encircle360.oss.kanzleibote.store.Digests;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;

/**
 * The bearer token every caller presents. It comes from {@code KANZLEIBOTE_API_TOKEN} or from the
 * file named by {@code KANZLEIBOTE_API_TOKEN_FILE}, never from both. Compared in constant time over
 * SHA-256 digests, so that neither content nor length leaks through timing; never logged and never
 * shown.
 */
public final class ApiToken {

  public static final String VARIABLE = "KANZLEIBOTE_API_TOKEN";
  public static final String FILE_VARIABLE = "KANZLEIBOTE_API_TOKEN_FILE";
  public static final int MIN_LENGTH = 32;

  private final byte[] digest;

  public ApiToken(String token) {
    if (token == null || token.length() < MIN_LENGTH) {
      throw new InvalidConfigurationException(
          VARIABLE
              + " or "
              + FILE_VARIABLE
              + " must be set, and the token at least "
              + MIN_LENGTH
              + " characters long");
    }
    this.digest = Digests.sha256(token.getBytes(StandardCharsets.UTF_8));
  }

  /**
   * The token from its value or from its file. A file holds the token on one line; a line ending at
   * its end is dropped, as editors add one.
   */
  public static ApiToken configured(String value, String file) {
    boolean hasValue = value != null && !value.isEmpty();
    boolean hasFile = file != null && !file.isEmpty();
    if (hasValue && hasFile) {
      throw new InvalidConfigurationException(
          "set either " + VARIABLE + " or " + FILE_VARIABLE + ", not both");
    }
    return new ApiToken(hasFile ? read(Path.of(file)) : value);
  }

  private static String read(Path file) {
    String content;
    try {
      content = Files.readString(file, StandardCharsets.UTF_8);
    } catch (IOException e) {
      throw new InvalidConfigurationException(
          FILE_VARIABLE + " names " + file + ", which cannot be read");
    }
    String token =
        content.endsWith("\r\n")
            ? content.substring(0, content.length() - 2)
            : content.endsWith("\n") ? content.substring(0, content.length() - 1) : content;
    if (token.indexOf('\n') >= 0 || token.indexOf('\r') >= 0) {
      throw new InvalidConfigurationException(
          FILE_VARIABLE + " names " + file + ", which holds more than one line");
    }
    return token;
  }

  /** Whether the value of an Authorization header carries this token. */
  public boolean matches(String authorization) {
    String presented =
        authorization != null && authorization.regionMatches(true, 0, "Bearer ", 0, 7)
            ? authorization.substring(7)
            : "";
    return MessageDigest.isEqual(
        digest, Digests.sha256(presented.getBytes(StandardCharsets.UTF_8)));
  }

  @Override
  public String toString() {
    return "ApiToken[hidden]";
  }
}
