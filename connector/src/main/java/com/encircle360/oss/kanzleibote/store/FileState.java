package com.encircle360.oss.kanzleibote.store;

import java.util.Locale;

/**
 * The state of a placed file, and of an item as the most pressing state of its files: {@link
 * #NOT_PLACED} before {@link #FAILED} before {@link #WAITING} before {@link #GONE} before {@link
 * #UPLOADED}.
 */
public enum FileState {
  /** The connector could not write the file into the watched folder. */
  NOT_PLACED,
  /** The upload program refused the file; the item shows its reason and code. */
  FAILED,
  /** The record is written and the file is being linked into the watched folder. */
  PLACING,
  /** The file is still in the watched folder, and the log names no result yet. */
  WAITING,
  /** The file left the folder, and the log names no result for it. */
  GONE,
  /** The log names the upload's success, or the file leaving the folder through the program. */
  UPLOADED;

  /** The name in the JSON of an item. */
  public String json() {
    return name().toLowerCase(Locale.ROOT);
  }

  static FileState ofJson(String value) {
    return valueOf(value.toUpperCase(Locale.ROOT));
  }
}
