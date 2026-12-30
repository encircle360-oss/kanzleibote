package com.encircle360.oss.kanzleibote.store;

import java.util.Arrays;
import java.util.List;
import java.util.Optional;

/** The named targets a caller hands files to; each maps to one watched folder and its client. */
public enum Target {
  INVOICE_IN("invoice-in"),
  INVOICE_OUT("invoice-out"),
  CASH("cash"),
  OTHER("other"),
  XML("xml");

  private static final List<String> DOCUMENTS =
      List.of("pdf", "png", "gif", "jpg", "jpeg", "tif", "tiff", "xml", "zip");

  private final String key;

  Target(String key) {
    this.key = key;
  }

  public String key() {
    return key;
  }

  /** The file extensions the target takes. */
  public List<String> accepts() {
    return this == XML ? List.of("zip") : DOCUMENTS;
  }

  /** What becomes of a ZIP file handed to the target. */
  public String zip() {
    return this == XML ? "placed unopened, with document.xml at its root" : "unpacked";
  }

  public static Optional<Target> ofKey(String key) {
    return Arrays.stream(values()).filter(t -> t.key.equals(key)).findFirst();
  }
}
