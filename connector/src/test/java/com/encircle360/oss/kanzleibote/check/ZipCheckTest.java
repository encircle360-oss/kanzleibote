package com.encircle360.oss.kanzleibote.check;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.testing.Samples;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.Charset;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import org.junit.jupiter.api.Test;

class ZipCheckTest {

  @Test
  void returnsTheDocumentsOfAValidArchive() {
    var documents =
        ZipCheck.check(
            Samples.zip(ordered("document.xml", Samples.XML, "a.pdf", Samples.PDF)), true);
    assertThat(documents).extracting(Document::name).containsExactly("document.xml", "a.pdf");
  }

  @Test
  void refusesMoreThan5000Entries() {
    Map<String, byte[]> entries = new LinkedHashMap<>();
    for (int i = 0; i < 5001; i++) {
      entries.put(i + ".pdf", Samples.PDF);
    }
    assertRefused(Samples.zip(entries), false, "too_many_entries");
  }

  @Test
  void refusesPasswordProtectedArchives() {
    assertRefused(Samples.encrypted(Map.of("a.pdf", Samples.PDF)), false, "encrypted_zip");
  }

  @Test
  void refusesPathsInEntryNames() {
    assertRefused(Samples.zip(Map.of("../evil.pdf", Samples.PDF)), false, "bad_filename");
    assertRefused(Samples.zip(Map.of("sub/a.pdf", Samples.PDF)), false, "bad_filename");
  }

  @Test
  void refusesDisallowedOrMismatchingEntries() {
    assertRefused(
        Samples.zip(ordered("a.pdf", Samples.PDF, "run.exe", new byte[] {'M', 'Z'})),
        false,
        "unsupported_type");
    assertRefused(Samples.zip(Map.of("a.pdf", Samples.PNG)), false, "content_mismatch");
  }

  @Test
  void refusesNestedArchivesAndDuplicates() {
    byte[] inner = Samples.zip(Map.of("a.pdf", Samples.PDF));
    assertRefused(Samples.zip(Map.of("inner.zip", inner)), false, "nested_zip");
    assertRefused(
        Samples.zip(ordered("a.pdf", Samples.PDF, "A.PDF", Samples.PDF)), false, "duplicate_entry");
  }

  @Test
  void needsDocumentXmlForTheXmlInterface() {
    assertRefused(Samples.zip(Map.of("a.pdf", Samples.PDF)), true, "missing_document_xml");
  }

  @Test
  void refusesEmptyAndUnreadableArchives() {
    assertRefused(Samples.zip(Map.of()), false, "empty");
    assertRefused(new byte[] {'P', 'K', 3, 4, 1, 2, 3}, false, "bad_zip");
  }

  @Test
  void refusesAnArchiveWhoseDirectoryHidesAnEntry() {
    byte[] data = Samples.zip(ordered("a.pdf", Samples.PDF, "b.pdf", Samples.PDF));
    // The end record claims one entry: the directory shows a.pdf only, the stream b.pdf as well.
    int end = lastIndexOf(data, new byte[] {'P', 'K', 5, 6});
    data[end + 8] = 1;
    data[end + 10] = 1;
    assertRefused(data, false, "bad_zip");
  }

  @Test
  void refusesOversizedArchives() {
    byte[] big = new byte[Limits.MAX_FILE_BYTES + 1];
    assertRefused(big, false, "too_large");
  }

  @Test
  void skipsFolderEntriesAndRefusesBackslashes() {
    assertThat(
            ZipCheck.check(Samples.zip(ordered("dir/", new byte[0], "a.pdf", Samples.PDF)), false))
        .extracting(Document::name)
        .containsExactly("a.pdf");
    assertRefused(Samples.zip(Map.of("sub\\a.pdf", Samples.PDF)), false, "bad_filename");
  }

  @Test
  void refusesAnArchiveThatExpandsBeyondTheLimit() {
    byte[] data = Samples.zip(ordered("a.pdf", Samples.PDF, "b.pdf", Samples.PDF));

    assertThatThrownBy(() -> ZipCheck.check(data, false, Samples.PDF.length + 1L))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.code()).isEqualTo("too_large"));
  }

  @Test
  void refusesAnEntryOver20Mb() {
    byte[] big = Arrays.copyOf(Samples.PDF, Limits.MAX_FILE_BYTES + 1);

    assertRefused(Samples.zip(Map.of("big.pdf", big)), false, "too_large");
  }

  @Test
  void refusesCompressedDataThatCannotBeInflated() {
    byte[] data = Samples.zip(Map.of("a.pdf", Samples.PDF));
    int start = 30 + "a.pdf".length() + (data[28] & 0xff);
    data[start] = (byte) 0xff;

    assertRefused(data, false, "bad_zip");
  }

  @Test
  void findsTheDirectoryBehindAnArchiveComment() throws IOException {
    ByteArrayOutputStream out = new ByteArrayOutputStream();
    try (ZipOutputStream zip = new ZipOutputStream(out)) {
      zip.setComment("invented comment");
      zip.putNextEntry(new ZipEntry("a.pdf"));
      zip.write(Samples.PDF);
      zip.closeEntry();
    }

    assertThat(ZipCheck.check(out.toByteArray(), false)).hasSize(1);
  }

  @Test
  void readsEntryNamesWithoutTheUtf8FlagAsIbm437() throws IOException {
    ByteArrayOutputStream out = new ByteArrayOutputStream();
    try (ZipOutputStream zip = new ZipOutputStream(out, Charset.forName("IBM437"))) {
      zip.putNextEntry(new ZipEntry("a.pdf"));
      zip.write(Samples.PDF);
      zip.closeEntry();
    }

    assertThat(ZipCheck.centralDirectory(out.toByteArray())).containsExactly("a.pdf");
  }

  @Test
  void refusesZip64AndDamagedDirectories() {
    assertRefused(patchedEnd(10, 0xff, 0xff), false, "bad_zip");
    assertRefused(patchedEnd(16, 0xff, 0xff, 0xff, 0xff), false, "bad_zip");
    assertThatThrownBy(() -> ZipCheck.centralDirectory(patchedEnd(10, 0xff, 0xff)))
        .hasMessage("ZIP64 archives are not accepted");
    assertThatThrownBy(() -> ZipCheck.centralDirectory(patchedEnd(16, 0xff, 0xff, 0xff, 0xff)))
        .hasMessage("ZIP64 archives are not accepted");
    assertThatThrownBy(() -> ZipCheck.centralDirectory(patchedEnd(16, 0, 0, 0, 0)))
        .hasMessage("ZIP directory is damaged");
    byte[] data = Samples.zip(Map.of("a.pdf", Samples.PDF));
    int end = lastIndexOf(data, new byte[] {'P', 'K', 5, 6});
    int behind = end - 10;
    byte[] near = data.clone();
    near[end + 16] = (byte) behind;
    near[end + 17] = (byte) (behind >> 8);
    near[end + 18] = 0;
    near[end + 19] = 0;
    assertThatThrownBy(() -> ZipCheck.centralDirectory(near))
        .hasMessage("ZIP directory is damaged");
    byte[] longName = data.clone();
    int central = lastIndexOf(data, new byte[] {'P', 'K', 1, 2});
    longName[central + 28] = (byte) 0xff;
    longName[central + 29] = (byte) 0xff;
    assertThatThrownBy(() -> ZipCheck.centralDirectory(longName))
        .hasMessage("ZIP directory is damaged");
  }

  @Test
  void readsEachEntryAgainWhenItIsWrittenAndRefusesADirectoryThatPointsAtNoEntry()
      throws IOException {
    byte[] data =
        Samples.zip(ordered("dir/", new byte[0], "a.pdf", Samples.PDF, "b.png", Samples.PNG));
    List<Document> documents = ZipCheck.check(data, false);

    assertThat(documents.get(1).content().open().readAllBytes()).isEqualTo(Samples.PNG);
    assertThat(documents.get(0).size()).isEqualTo(Samples.PDF.length);
    byte[] moved = data.clone();
    int central = lastIndexOf(moved, new byte[] {'P', 'K', 1, 2});
    moved[central + 42] = 1;
    assertThatThrownBy(() -> ZipCheck.centralDirectory(moved))
        .hasMessage("ZIP directory points at no entry");
    byte[] far = data.clone();
    far[central + 45] = 0x7f;
    assertThatThrownBy(() -> ZipCheck.centralDirectory(far))
        .hasMessage("ZIP directory points at no entry");
  }

  @Test
  void refusesEntriesThatDoNotFollowEachOtherAndReadsStoredEntriesAndPlainDescriptors()
      throws IOException {
    byte[] data = Samples.zip(ordered("a.pdf", Samples.PDF, "b.pdf", Samples.PDF));
    int central = lastIndexOf(data, new byte[] {'P', 'K', 1, 2});
    byte[] pointsBack = data.clone();
    pointsBack[central + 42] = 0;
    pointsBack[central + 43] = 0;
    assertThatThrownBy(() -> ZipCheck.centralDirectory(pointsBack))
        .hasMessage("ZIP entries do not follow each other");
    byte[] single = Samples.zip(Map.of("a.pdf", Samples.PDF));
    int only = lastIndexOf(single, new byte[] {'P', 'K', 1, 2});
    single[only + 21] = 0x10;
    assertThatThrownBy(() -> ZipCheck.centralDirectory(single))
        .hasMessage("ZIP entries do not follow each other");

    ByteArrayOutputStream out = new ByteArrayOutputStream();
    try (ZipOutputStream zip = new ZipOutputStream(out)) {
      ZipEntry stored = new ZipEntry("a.pdf");
      stored.setMethod(ZipEntry.STORED);
      stored.setSize(Samples.PDF.length);
      java.util.zip.CRC32 crc = new java.util.zip.CRC32();
      crc.update(Samples.PDF);
      stored.setCrc(crc.getValue());
      zip.putNextEntry(stored);
      zip.write(Samples.PDF);
      zip.closeEntry();
    }
    assertThat(ZipCheck.centralDirectory(out.toByteArray())).containsExactly("a.pdf");
    assertThat(ZipCheck.centralDirectory(plainDescriptor())).containsExactly("a.pdf");
  }

  /** One stored entry with a data descriptor without its signature, as some writers make it. */
  private static byte[] plainDescriptor() {
    byte[] name = "a.pdf".getBytes(java.nio.charset.StandardCharsets.US_ASCII);
    java.util.zip.CRC32 crc = new java.util.zip.CRC32();
    crc.update(Samples.PDF);
    java.nio.ByteBuffer buffer =
        java.nio.ByteBuffer.allocate(512).order(java.nio.ByteOrder.LITTLE_ENDIAN);
    buffer.putInt(0x04034b50).putShort((short) 20).putShort((short) 8).putShort((short) 0);
    buffer.putShort((short) 0).putShort((short) 0).putInt(0).putInt(0).putInt(0);
    buffer.putShort((short) name.length).putShort((short) 0).put(name).put(Samples.PDF);
    buffer.putInt((int) crc.getValue()).putInt(Samples.PDF.length).putInt(Samples.PDF.length);
    int directory = buffer.position();
    buffer.putInt(0x02014b50).putShort((short) 20).putShort((short) 20).putShort((short) 8);
    buffer.putShort((short) 0).putShort((short) 0).putShort((short) 0);
    buffer.putInt((int) crc.getValue()).putInt(Samples.PDF.length).putInt(Samples.PDF.length);
    buffer.putShort((short) name.length).putShort((short) 0).putShort((short) 0);
    buffer.putShort((short) 0).putShort((short) 0).putInt(0).putInt(0).put(name);
    int size = buffer.position() - directory;
    buffer.putInt(0x06054b50).putShort((short) 0).putShort((short) 0);
    buffer
        .putShort((short) 1)
        .putShort((short) 1)
        .putInt(size)
        .putInt(directory)
        .putShort((short) 0);
    return java.util.Arrays.copyOf(buffer.array(), buffer.position());
  }

  private static byte[] patchedEnd(int offset, int... bytes) {
    byte[] data = Samples.zip(Map.of("a.pdf", Samples.PDF));
    int end = lastIndexOf(data, new byte[] {'P', 'K', 5, 6});
    for (int i = 0; i < bytes.length; i++) {
      data[end + offset + i] = (byte) bytes[i];
    }
    return data;
  }

  private static void assertRefused(byte[] data, boolean xml, String code) {
    assertThatThrownBy(() -> ZipCheck.check(data, xml))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.code()).isEqualTo(code));
  }

  private static Map<String, byte[]> ordered(Object... pairs) {
    Map<String, byte[]> map = new LinkedHashMap<>();
    for (int i = 0; i < pairs.length; i += 2) {
      map.put((String) pairs[i], (byte[]) pairs[i + 1]);
    }
    return map;
  }

  private static int lastIndexOf(byte[] data, byte[] needle) {
    for (int i = data.length - needle.length; i >= 0; i--) {
      if (Arrays.equals(data, i, i + needle.length, needle, 0, needle.length)) {
        return i;
      }
    }
    return -1;
  }
}
