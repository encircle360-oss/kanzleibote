package com.encircle360.oss.kanzleibote.store;

import java.util.Locale;

/**
 * The state of a file, and of an item as the most pressing state of its files, in the order of this
 * enum. Folder mode knows {@code not_placed}, {@code failed}, {@code waiting}, {@code gone} and
 * {@code uploaded}; mail mode knows {@code not_sent}, {@code failed}, {@code interrupted}, {@code
 * sending} and {@code accepted}.
 */
public enum FileState {
  /** Folder mode: the connector could not write the file into the watched folder. */
  NOT_PLACED,
  /** Mail mode: no mail server replied to the mail in all attempts; the file shows the reason. */
  NOT_SENT,
  /**
   * The file was refused: in folder mode by the upload program, with its reason and code; in mail
   * mode by the mail server, with its reply code and text.
   */
  FAILED,
  /**
   * Mail mode: the connector stopped during an attempt; whether the server accepted the mail is not
   * known, so it is not sent again.
   */
  INTERRUPTED,
  /** Folder mode: the record is written and the file is being linked into the watched folder. */
  PLACING,
  /** Folder mode: the file is still in the watched folder, and the log names no result yet. */
  WAITING,
  /** Mail mode: the mail is waiting for its first or a further attempt. */
  SENDING,
  /** Folder mode: the file left the folder, and the log names no result for it. */
  GONE,
  /** Folder mode: the log names the upload's success, or the file leaving the folder. */
  UPLOADED,
  /**
   * Mail mode: the mail server accepted the mail. Whether it reached the document store is not
   * known.
   */
  ACCEPTED;

  /** The name in the JSON of an item. */
  public String json() {
    return name().toLowerCase(Locale.ROOT);
  }

  static FileState ofJson(String value) {
    return valueOf(value.toUpperCase(Locale.ROOT));
  }
}
