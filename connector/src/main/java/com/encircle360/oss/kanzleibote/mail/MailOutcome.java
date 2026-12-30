package com.encircle360.oss.kanzleibote.mail;

/** What the mail server said to one mail: all the connector can know in mail mode. */
public sealed interface MailOutcome {

  /** The server accepted the mail for delivery; whether it reaches the store is not known. */
  record Accepted() implements MailOutcome {}

  /**
   * The server refused the mail.
   *
   * @param code the reply code, such as 550 or 451
   * @param text the server's reply text
   */
  record Refused(int code, String text) implements MailOutcome {
    /** A 4xx reply: the server asks to try again later. */
    public boolean transientFailure() {
      return code < 500;
    }
  }

  /**
   * No server reply to the mail: the server could not be reached, refused the connection, the TLS
   * handshake or the sign-in.
   *
   * @param reason a short description, without addresses
   */
  record NotReached(String reason) implements MailOutcome {}
}
