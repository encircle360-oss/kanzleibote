package com.encircle360.oss.kanzleibote.testing;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Small valid documents and ZIP archives for the tests. */
public final class Samples {

  public static final byte[] PDF =
      "%PDF-1.7\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n".getBytes(StandardCharsets.US_ASCII);
  public static final byte[] PNG = {
    (byte) 0x89, 'P', 'N', 'G', '\r', '\n', 0x1a, '\n', 0, 0, 0, 0, 0, 0, 0, 0
  };
  public static final byte[] XML =
      "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<archive/>\n".getBytes(StandardCharsets.UTF_8);

  private Samples() {}

  public static byte[] zip(Map<String, byte[]> entries) {
    ByteArrayOutputStream out = new ByteArrayOutputStream();
    try (ZipOutputStream zip = new ZipOutputStream(out)) {
      for (Map.Entry<String, byte[]> entry : entries.entrySet()) {
        zip.putNextEntry(new ZipEntry(entry.getKey()));
        zip.write(entry.getValue());
        zip.closeEntry();
      }
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    }
    return out.toByteArray();
  }

  /**
   * The archive with the "encrypted" flag set in every local and central header; the JDK cannot
   * write encrypted entries, and the flag is what the check looks at.
   */
  public static byte[] encrypted(Map<String, byte[]> entries) {
    byte[] data = zip(entries);
    for (int i = 0; i + 10 < data.length; i++) {
      if (data[i] == 'P' && data[i + 1] == 'K' && data[i + 2] == 3 && data[i + 3] == 4) {
        data[i + 6] |= 1;
      }
      if (data[i] == 'P' && data[i + 1] == 'K' && data[i + 2] == 1 && data[i + 3] == 2) {
        data[i + 8] |= 1;
      }
    }
    return data;
  }
}
