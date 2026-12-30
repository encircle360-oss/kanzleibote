package com.encircle360.oss.kanzleibote.check;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.testing.Samples;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Map;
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
