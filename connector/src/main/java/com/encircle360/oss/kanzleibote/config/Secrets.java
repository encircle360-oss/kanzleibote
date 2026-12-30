package com.encircle360.oss.kanzleibote.config;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

/** A secret from a variable or from a file of one line, never from both. */
public final class Secrets {

  private Secrets() {}

  /**
   * The secret, or null when neither is set. A line ending at the end of the file is dropped, as
   * editors add one.
   *
   * @param variable the name of the variable, to name in a message; the file's is {@code
   *     <variable>_FILE}
   */
  public static String optional(String value, String file, String variable) {
    boolean hasValue = value != null && !value.isEmpty();
    boolean hasFile = file != null && !file.isEmpty();
    if (hasValue && hasFile) {
      throw new InvalidConfigurationException(
          "set either " + variable + " or " + variable + "_FILE, not both");
    }
    return hasFile ? read(Path.of(file), variable + "_FILE") : hasValue ? value : null;
  }

  static String read(Path file, String variable) {
    String content;
    try {
      content = Files.readString(file, StandardCharsets.UTF_8);
    } catch (IOException e) {
      throw new InvalidConfigurationException(
          variable + " names " + file + ", which cannot be read");
    }
    String secret =
        content.endsWith("\r\n")
            ? content.substring(0, content.length() - 2)
            : content.endsWith("\n") ? content.substring(0, content.length() - 1) : content;
    if (secret.indexOf('\n') >= 0 || secret.indexOf('\r') >= 0) {
      throw new InvalidConfigurationException(
          variable + " names " + file + ", which holds more than one line");
    }
    return secret;
  }
}
