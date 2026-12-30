package com.encircle360.oss.kanzleibote.check;

import com.encircle360.oss.kanzleibote.company.Kind;
import java.util.List;

/** Turns one request body into the checked documents to place, or refuses it. */
public final class DocumentCheck {

  private DocumentCheck() {}

  public static List<Document> documents(Kind kind, String filename, byte[] body) {
    FileNames.check(filename);
    boolean zip = ContentKind.ofName(filename).orElseThrow() == ContentKind.ZIP;
    if (kind == Kind.PACKAGE) {
      if (!zip) {
        throw new Refusal(415, "zip_required", "a package is a ZIP file");
      }
      // The program uploads such a ZIP unopened; it is checked here, not unpacked.
      ZipCheck.check(body, true);
      return List.of(new Document(filename, body));
    }
    if (zip) {
      return ZipCheck.check(body, false);
    }
    checkSingle(filename, body);
    return List.of(new Document(filename, body));
  }

  /** Checks one document's name, size and content. */
  public static void checkSingle(String name, byte[] data) {
    FileNames.check(name);
    if (data.length == 0) {
      throw new Refusal(400, "empty", name + ": file is empty");
    }
    if (data.length > Limits.MAX_FILE_BYTES) {
      throw new Refusal(413, "too_large", name + ": file exceeds 20 MB");
    }
    ContentKind expected = ContentKind.ofName(name).orElseThrow();
    if (ContentKind.sniff(data).filter(expected::equals).isEmpty()) {
      throw new Refusal(415, "content_mismatch", name + ": content does not match the extension");
    }
  }
}
