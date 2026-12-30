package com.encircle360.oss.kanzleibote.testing;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

/**
 * An invented folder tree as the upload program lays it out with the naming scheme "adviser number
 * - client number": one folder per company below the base, one subfolder per document type the
 * company has.
 */
public final class CompanyFolders {

  /** Has bank statements, no credit notes. */
  public static final String A = "1001-1";

  /** Has credit notes, no bank statements. */
  public static final String B = "29098-55003";

  /** Discovered, but never allowed in the tests. */
  public static final String NOT_ALLOWED = "1001-2";

  private CompanyFolders() {}

  /** Creates the tree below {@code base} and returns {@code base}. */
  public static Path create(Path base) throws IOException {
    for (String folder :
        new String[] {
          A + "/Rechnungseingang",
          A + "/Kontoauszug",
          A + "/ohne Belegtyp",
          A + "/Sonderordner",
          B + "/Rechnungseingang",
          B + "/Gutschriftseingang",
          B + "/ohne Belegtyp",
          NOT_ALLOWED + "/Rechnungseingang",
          "Muster GmbH/Rechnungseingang",
        }) {
      Files.createDirectories(base.resolve(folder));
    }
    Files.writeString(base.resolve("notes.txt"), "not a company");
    return base;
  }
}
