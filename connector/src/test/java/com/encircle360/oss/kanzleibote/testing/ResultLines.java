package com.encircle360.oss.kanzleibote.testing;

/**
 * Invented lines of the upload program's result log. Only the fragments {@code mandant=}, {@code
 * file=}, {@code state=}, {@code details=} and {@code @@#} are taken from observed lines; the
 * timestamp, the level and the bracketed part around them are invented, so that the parser is
 * tested against more than one shape.
 */
public final class ResultLines {

  public static final String REASON =
      "Der Beleg konnte nicht übernommen werden. Für den Mandanten ist kein Belegtyp"
          + " Rechnungseingang eingerichtet.";
  public static final String CODE = "DCO01301";

  private ResultLines() {}

  /** A line as the upload program writes it after the server refused to create the job. */
  public static String refused(String time, String client, String file) {
    return time
        + " ERROR [Upload] mandant="
        + client
        + " file="
        + file
        + " state=JobCreationFailed details="
        + REASON
        + " @@#"
        + CODE;
  }

  /** A line after the upload's protocol entries were written. */
  public static String succeeded(String time, String client, String file) {
    return time
        + " INFO  [Upload] mandant="
        + client
        + " file="
        + file
        + " state=JobProtocolEntriesSuccess";
  }

  /** A line after the file left the watched folder. */
  public static String moved(String time, String client, String file) {
    return time
        + " INFO  [Watcher] mandant="
        + client
        + " file="
        + file
        + " state=FileDeletedOrMoved";
  }
}
