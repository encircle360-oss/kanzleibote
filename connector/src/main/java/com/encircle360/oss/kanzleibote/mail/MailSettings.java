package com.encircle360.oss.kanzleibote.mail;

import java.time.Duration;

/**
 * How the connector sends mail.
 *
 * @param host the SMTP server
 * @param port its port
 * @param tls how the connection is protected
 * @param username the sign-in at the server; null for none
 * @param password the password; null for none, never logged
 * @param from the sender address
 * @param maxBytes the largest mail, encoded, that the store is said to take
 * @param maxAttachments the most attachments per mail that the store is said to take
 * @param attempts how often a mail is tried before it counts as failed or not sent
 * @param backoff the wait after the first failed attempt, doubled after each further one
 */
public record MailSettings(
    String host,
    int port,
    Tls tls,
    String username,
    String password,
    String from,
    long maxBytes,
    int maxAttachments,
    int attempts,
    Duration backoff) {

  /** The protection of the SMTP connection. */
  public enum Tls {
    /** STARTTLS is required before anything is sent. */
    STARTTLS,
    /** TLS from the first byte (SMTPS). */
    IMPLICIT,
    /** No TLS; only when explicitly allowed. */
    NONE
  }

  @Override
  public String toString() {
    return "MailSettings[" + host + ":" + port + ", " + tls + "]";
  }
}
