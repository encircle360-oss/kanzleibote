package com.encircle360.oss.kanzleibote.delivery;

import java.util.Locale;

/** How the connector delivers the documents of a company and kind. */
public enum Mode {
  /** Placed in the folder an upload program on a folder site watches. */
  FOLDER,
  /** Sent by the connector itself by e-mail to the upload address of the document store. */
  MAIL;

  public String json() {
    return name().toLowerCase(Locale.ROOT);
  }
}
