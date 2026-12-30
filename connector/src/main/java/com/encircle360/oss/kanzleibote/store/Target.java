package com.encircle360.oss.kanzleibote.store;

import java.util.Arrays;
import java.util.Optional;

/** The named targets a caller hands documents to; each maps to one watched folder. */
public enum Target {
  INVOICE_IN("invoice-in"),
  INVOICE_OUT("invoice-out"),
  CASH("cash"),
  OTHER("other"),
  XML("xml");

  private final String key;

  Target(String key) {
    this.key = key;
  }

  public String key() {
    return key;
  }

  public static Optional<Target> ofKey(String key) {
    return Arrays.stream(values()).filter(t -> t.key.equals(key)).findFirst();
  }
}
