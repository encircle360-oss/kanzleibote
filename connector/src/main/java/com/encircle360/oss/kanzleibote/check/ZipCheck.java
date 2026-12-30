package com.encircle360.oss.kanzleibote.check;

import com.encircle360.oss.kanzleibote.store.Digests;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Checks a ZIP archive: at most 5,000 entries, no password, no folders or paths in entry names,
 * every entry an allowed file within 20 MB, no ZIP inside. The central directory, which unzip tools
 * read, and the local headers, which are streamed here, must name the same entries, so that the
 * archive cannot show the check other content than its receiver.
 */
public final class ZipCheck {

  private static final int CENTRAL_HEADER = 0x02014b50;
  private static final int END_OF_CENTRAL_DIRECTORY = 0x06054b50;
  private static final int END_RECORD_LENGTH = 22;
  private static final int LOCAL_HEADER = 0x04034b50;
  private static final int DESCRIPTOR = 0x08074b50;

  /** As many leading bytes as the check of a content kind reads. */
  private static final int HEAD_BYTES = 4096;

  private ZipCheck() {}

  /** Returns the documents of the archive. */
  public static List<Document> check(byte[] data, boolean requireDocumentXml) {
    return check(data, requireDocumentXml, Limits.MAX_ZIP_UNCOMPRESSED_BYTES);
  }

  /**
   * Returns the documents of the archive. Each entry is read once, counted, hashed and checked by
   * its leading bytes; nothing but those bytes is kept, and the entries are read again from the
   * archive when they are written.
   */
  static List<Document> check(byte[] data, boolean requireDocumentXml, long maxUncompressed) {
    if (data.length > Limits.MAX_FILE_BYTES) {
      throw new Refusal(413, "too_large", "ZIP exceeds 20 MB");
    }
    List<String> central = centralDirectory(data);
    if (central.size() > Limits.MAX_ZIP_ENTRIES) {
      throw new Refusal(413, "too_many_entries", "ZIP has more than 5,000 entries");
    }
    List<String> streamed = new ArrayList<>();
    List<Document> documents = new ArrayList<>();
    Set<String> seen = new HashSet<>();
    long total = 0;
    try (ZipInputStream zip =
        new ZipInputStream(new ByteArrayInputStream(data), Charset.forName("IBM437"))) {
      ZipEntry entry;
      while ((entry = zip.getNextEntry()) != null) {
        String name = entry.getName();
        streamed.add(name);
        if (streamed.size() > central.size()) {
          break;
        }
        if (entry.isDirectory()) {
          continue;
        }
        if (name.contains("/") || name.contains("\\")) {
          throw new Refusal(400, "bad_filename", "ZIP entries must not contain folders");
        }
        if (!seen.add(name.toLowerCase(Locale.ROOT))) {
          throw new Refusal(400, "duplicate_entry", "ZIP contains " + name + " twice");
        }
        if (ContentKind.ofName(name).filter(kind -> kind == ContentKind.ZIP).isPresent()) {
          throw new Refusal(415, "nested_zip", "ZIP must not contain ZIP files");
        }
        MessageDigest digest = Digests.sha256();
        byte[] head = new byte[HEAD_BYTES];
        int headLength = 0;
        long size = 0;
        byte[] buffer = new byte[64 * 1024];
        int read;
        while ((read = zip.read(buffer)) > 0) {
          digest.update(buffer, 0, read);
          int copied = Math.min(read, HEAD_BYTES - headLength);
          System.arraycopy(buffer, 0, head, headLength, copied);
          headLength += copied;
          size += read;
          total += read;
          if (size > Limits.MAX_FILE_BYTES) {
            throw new Refusal(413, "too_large", name + ": file exceeds 20 MB");
          }
          if (total > maxUncompressed) {
            throw new Refusal(413, "too_large", "ZIP expands beyond the allowed size");
          }
        }
        DocumentCheck.checkSingle(name, size, Arrays.copyOf(head, headLength));
        int index = streamed.size() - 1;
        documents.add(
            new Document(
                name, size, HexFormat.of().formatHex(digest.digest()), () -> entry(data, index)));
      }
    } catch (IOException e) {
      throw new Refusal(415, "bad_zip", "ZIP cannot be read", e);
    }
    if (!streamed.equals(central)) {
      throw new Refusal(415, "bad_zip", "ZIP directory and entries do not agree");
    }
    if (documents.isEmpty()) {
      throw new Refusal(400, "empty", "ZIP contains no documents");
    }
    if (requireDocumentXml && !seen.contains("document.xml")) {
      throw new Refusal(
          400, "missing_document_xml", "ZIP for the XML interface needs document.xml at its root");
    }
    return documents;
  }

  /** The content of the entry at the index, read again from the archive that was checked. */
  static InputStream entry(byte[] data, int index) throws IOException {
    ZipInputStream zip =
        new ZipInputStream(new ByteArrayInputStream(data), Charset.forName("IBM437"));
    for (int i = 0; i < index; i++) {
      zip.getNextEntry();
    }
    zip.getNextEntry();
    return zip;
  }

  /**
   * The entry names of the central directory, in order; refuses encrypted entries, ZIP64 and
   * archives whose directory cannot be read.
   */
  static List<String> centralDirectory(byte[] data) {
    ByteBuffer buffer = ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN);
    int end = -1;
    for (int i = data.length - END_RECORD_LENGTH;
        i >= Math.max(0, data.length - END_RECORD_LENGTH - 0xffff);
        i--) {
      if (buffer.getInt(i) == END_OF_CENTRAL_DIRECTORY) {
        end = i;
        break;
      }
    }
    if (end < 0) {
      throw new Refusal(415, "bad_zip", "ZIP cannot be read");
    }
    int count = Short.toUnsignedInt(buffer.getShort(end + 10));
    long offset = Integer.toUnsignedLong(buffer.getInt(end + 16));
    if (count == 0xffff || offset == 0xffffffffL) {
      throw new Refusal(415, "bad_zip", "ZIP64 archives are not accepted");
    }
    List<String> names = new ArrayList<>();
    // Each entry must begin where the one before it ends, from the first byte on, so that no
    // header can hide inside the data of a stored entry.
    long expected = 0;
    int position = (int) Math.min(offset, end);
    for (int i = 0; i < count; i++) {
      if (position + 46 > end || buffer.getInt(position) != CENTRAL_HEADER) {
        throw new Refusal(415, "bad_zip", "ZIP directory is damaged");
      }
      if ((buffer.getShort(position + 8) & 1) != 0) {
        throw new Refusal(415, "encrypted_zip", "ZIP is password protected");
      }
      int nameLength = Short.toUnsignedInt(buffer.getShort(position + 28));
      int extraLength = Short.toUnsignedInt(buffer.getShort(position + 30));
      int commentLength = Short.toUnsignedInt(buffer.getShort(position + 32));
      if (position + 46 + nameLength > end) {
        throw new Refusal(415, "bad_zip", "ZIP directory is damaged");
      }
      long local = Integer.toUnsignedLong(buffer.getInt(position + 42));
      if (local + 30 > end || buffer.getInt((int) local) != LOCAL_HEADER) {
        throw new Refusal(415, "bad_zip", "ZIP directory points at no entry");
      }
      if (local != expected) {
        throw new Refusal(415, "bad_zip", "ZIP entries do not follow each other");
      }
      expected = next(buffer, local, Integer.toUnsignedLong(buffer.getInt(position + 20)));
      boolean utf8 = (buffer.getShort(position + 8) & 0x800) != 0;
      names.add(
          new String(
              data,
              position + 46,
              nameLength,
              utf8 ? StandardCharsets.UTF_8 : Charset.forName("IBM437")));
      position += 46 + nameLength + extraLength + commentLength;
    }
    if (expected > Math.min(offset, end)) {
      throw new Refusal(415, "bad_zip", "ZIP entries do not follow each other");
    }
    return names;
  }

  /** Where the entry with the local header at {@code local} ends, its data descriptor included. */
  private static long next(ByteBuffer buffer, long local, long compressed) {
    int at = (int) local;
    long end =
        local
            + 30
            + Short.toUnsignedInt(buffer.getShort(at + 26))
            + Short.toUnsignedInt(buffer.getShort(at + 28))
            + compressed;
    if ((buffer.getShort(at + 6) & 8) == 0) {
      return end;
    }
    boolean signed = end + 4 <= buffer.limit() && buffer.getInt((int) end) == DESCRIPTOR;
    return end + (signed ? 16 : 12);
  }
}
