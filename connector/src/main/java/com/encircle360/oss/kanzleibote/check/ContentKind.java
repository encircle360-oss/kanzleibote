package com.encircle360.oss.kanzleibote.check;

import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;

/** The file types Belegtransfer accepts, recognised by content and by extension. */
public enum ContentKind {
  PDF,
  PNG,
  GIF,
  JPEG,
  TIFF,
  XML,
  ZIP;

  private static final Map<String, ContentKind> EXTENSIONS =
      Map.of(
          ".pdf", PDF,
          ".png", PNG,
          ".gif", GIF,
          ".jpg", JPEG,
          ".jpeg", JPEG,
          ".tif", TIFF,
          ".tiff", TIFF,
          ".xml", XML,
          ".zip", ZIP);

  /** The kind the file name's extension stands for. */
  public static Optional<ContentKind> ofName(String name) {
    int dot = name.lastIndexOf('.');
    return dot > 0
        ? Optional.ofNullable(EXTENSIONS.get(name.substring(dot).toLowerCase(Locale.ROOT)))
        : Optional.empty();
  }

  /** The kind the content's leading bytes show. */
  public static Optional<ContentKind> sniff(byte[] data) {
    if (startsWith(data, "%PDF-".getBytes(StandardCharsets.US_ASCII))) {
      return Optional.of(PDF);
    }
    if (startsWith(data, new byte[] {(byte) 0x89, 'P', 'N', 'G', '\r', '\n', 0x1a, '\n'})) {
      return Optional.of(PNG);
    }
    if (startsWith(data, "GIF87a".getBytes(StandardCharsets.US_ASCII))
        || startsWith(data, "GIF89a".getBytes(StandardCharsets.US_ASCII))) {
      return Optional.of(GIF);
    }
    if (startsWith(data, new byte[] {(byte) 0xff, (byte) 0xd8, (byte) 0xff})) {
      return Optional.of(JPEG);
    }
    if (startsWith(data, new byte[] {'I', 'I', '*', 0})
        || startsWith(data, new byte[] {'M', 'M', 0, '*'})) {
      return Optional.of(TIFF);
    }
    if (startsWith(data, new byte[] {'P', 'K', 3, 4})
        || startsWith(data, new byte[] {'P', 'K', 5, 6})) {
      return Optional.of(ZIP);
    }
    if (looksLikeXml(data)) {
      return Optional.of(XML);
    }
    return Optional.empty();
  }

  private static boolean startsWith(byte[] data, byte[] prefix) {
    return data.length >= prefix.length
        && Arrays.equals(data, 0, prefix.length, prefix, 0, prefix.length);
  }

  private static boolean looksLikeXml(byte[] data) {
    int start = startsWith(data, new byte[] {(byte) 0xef, (byte) 0xbb, (byte) 0xbf}) ? 3 : 0;
    String head =
        new String(data, start, Math.min(4096, data.length - start), StandardCharsets.ISO_8859_1);
    String upper = head.toUpperCase(Locale.ROOT);
    // A DTD can declare entities that expand without bound; DATEV XML never needs one.
    return head.stripLeading().startsWith("<")
        && !upper.contains("<!DOCTYPE")
        && !upper.contains("<!ENTITY");
  }
}
