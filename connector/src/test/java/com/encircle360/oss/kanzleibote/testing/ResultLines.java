package com.encircle360.oss.kanzleibote.testing;

/**
 * Lines of the upload program's result log with invented numbers and names. {@link #observed} has
 * the shape of observed lines of the final log ({@code dd.MM.yy HH:mm:ss.SSS LEVEL key=value ...});
 * the other helpers use invented shapes around the observed key=value pairs, so that the parser is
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

  /** A line in the observed shape of the final log; {@code details} is null for none. */
  public static String observed(
      String time,
      String client,
      String category,
      String folder,
      String file,
      String state,
      String details) {
    return time
        + " INF mandant="
        + client
        + " category="
        + category
        + " documentName="
        + folder
        + " file="
        + file
        + " state="
        + state
        + (details == null ? "" : " details=" + details);
  }
}
