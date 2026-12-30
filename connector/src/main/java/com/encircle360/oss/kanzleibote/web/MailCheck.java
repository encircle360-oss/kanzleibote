package com.encircle360.oss.kanzleibote.web;

import com.encircle360.oss.kanzleibote.check.ContentKind;
import com.encircle360.oss.kanzleibote.check.Document;
import com.encircle360.oss.kanzleibote.check.Refusal;
import java.util.List;

/**
 * What a document must be before it is mailed: the store reads PDF and TIFF attachments by mail; a
 * PDF e-invoice with embedded XML is a PDF. A pure XML file is refused, as is a mail that would be
 * larger than the store is said to take once its attachment is encoded.
 */
final class MailCheck {

  static final List<String> ACCEPTED = List.of("pdf", "tif", "tiff");

  /** Room for the headers and the text part next to the encoded attachment. */
  static final long OVERHEAD_BYTES = 64 * 1024;

  private MailCheck() {}

  static void check(List<Document> documents, long maxMailBytes) {
    for (Document document : documents) {
      ContentKind kind = ContentKind.ofName(document.name()).orElseThrow();
      if (kind != ContentKind.PDF && kind != ContentKind.TIFF) {
        throw new Refusal(
            415,
            "unsupported_type_for_mail",
            document.name() + ": mail mode sends PDF and TIFF files only");
      }
      long encoded = (document.data().length + 2L) / 3 * 4 + OVERHEAD_BYTES;
      if (encoded > maxMailBytes) {
        throw new Refusal(
            413,
            "too_large_for_mail",
            document.name() + ": the mail would exceed " + maxMailBytes + " bytes");
      }
    }
  }
}
