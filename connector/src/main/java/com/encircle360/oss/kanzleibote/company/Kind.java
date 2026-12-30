package com.encircle360.oss.kanzleibote.company;

import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Optional;

/**
 * What a file is for the company's document store, by a stable key that does not depend on the
 * folder names of the upload program. Each document type is a subfolder the program creates in the
 * company folder; the set differs per company. {@link #PACKAGE} is a ZIP in the format of the
 * vendor's XML interface, which the program takes from the folder without document type ({@link
 * #NO_TYPE}); a company without that folder does not offer it.
 */
public enum Kind {
  INVOICE_IN("invoice-in", "Rechnungseingang"),
  INVOICE_OUT("invoice-out", "Rechnungsausgang"),
  CASH("cash", "Kasse"),
  OTHER("other", "Sonstige"),
  BANK_STATEMENT("bank-statement", "Kontoauszug"),
  CREDIT_NOTE_IN("credit-note-in", "Gutschriftseingang"),
  NO_TYPE("no-type", "ohne Belegtyp"),
  PACKAGE("package", null);

  private static final List<String> DOCUMENTS =
      List.of("pdf", "png", "gif", "jpg", "jpeg", "tif", "tiff", "xml", "zip");

  private final String key;
  private final String folderName;

  Kind(String key, String folderName) {
    this.key = key;
    this.folderName = folderName;
  }

  public String key() {
    return key;
  }

  /** The name of the folder the upload program creates for the kind; null for the package. */
  public String folderName() {
    return folderName;
  }

  /** The file extensions the kind takes. */
  public List<String> accepts() {
    return this == PACKAGE ? List.of("zip") : DOCUMENTS;
  }

  /** What becomes of a ZIP file handed in as this kind. */
  public String zip() {
    return this == PACKAGE ? "placed unopened, with document.xml at its root" : "unpacked";
  }

  public static Optional<Kind> ofKey(String key) {
    return Arrays.stream(values()).filter(k -> k.key.equals(key)).findFirst();
  }

  /** The document type of a folder name, without regard to case. */
  public static Optional<Kind> ofFolderName(String name) {
    String lower = name.toLowerCase(Locale.ROOT);
    return Arrays.stream(values())
        .filter(k -> k.folderName != null && k.folderName.toLowerCase(Locale.ROOT).equals(lower))
        .findFirst();
  }
}
