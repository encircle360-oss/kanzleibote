package com.encircle360.oss.kanzleibote.check;

import java.text.Normalizer;
import java.util.regex.Pattern;

/** File names that are safe on Windows and in a watched folder: no paths, no reserved names. */
public final class FileNames {

  private static final Pattern RESERVED =
      Pattern.compile(
          "^(con|prn|aux|nul|com[0-9\u00b9\u00b2\u00b3]|lpt[0-9\u00b9\u00b2\u00b3])(\\..*)?$",
          Pattern.CASE_INSENSITIVE);

  /** Format characters: bidirectional controls, zero-width characters and the like. */
  private static final Pattern INVISIBLE = Pattern.compile("[\\p{Cf}\u2028\u2029]");

  private static final Pattern FORBIDDEN = Pattern.compile("[<>:\"/\\\\|?*\\x00-\\x1f\\x7f]");

  private FileNames() {}

  /** Returns the name when it is acceptable; refuses it otherwise. */
  public static String check(String name) {
    if (name == null || name.isEmpty() || name.length() > Limits.MAX_FILENAME_LENGTH) {
      throw new Refusal(400, "bad_filename", "file name is empty or too long");
    }
    if (!name.equals(name.strip()) || name.startsWith(".") || name.endsWith(".")) {
      throw new Refusal(400, "bad_filename", "file name has leading or trailing dots or spaces");
    }
    if (FORBIDDEN.matcher(name).find() || name.contains("..")) {
      throw new Refusal(
          400, "bad_filename", "file name contains path separators or forbidden characters");
    }
    if (!Normalizer.isNormalized(name, Normalizer.Form.NFC) || INVISIBLE.matcher(name).find()) {
      throw new Refusal(
          400,
          "bad_filename",
          "file name is not in Unicode NFC or contains invisible or direction characters");
    }
    if (RESERVED.matcher(name).matches()) {
      throw new Refusal(400, "bad_filename", "file name is reserved on Windows");
    }
    if (ContentKind.ofName(name).isEmpty()) {
      throw new Refusal(415, "unsupported_type", "file extension is not allowed");
    }
    return name;
  }
}
