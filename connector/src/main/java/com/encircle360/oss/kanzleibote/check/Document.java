package com.encircle360.oss.kanzleibote.check;

import com.encircle360.oss.kanzleibote.store.Digests;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;

/**
 * One file to place, already checked. Its content is read again when it is written, so that the
 * entries of a ZIP are never held in memory all at once.
 *
 * @param name the file name
 * @param size its length in bytes
 * @param sha256 the SHA-256 of its content in lower-case hex
 * @param content opens its content
 */
public record Document(String name, long size, String sha256, Content content) {

  /** Opens the content of a document. */
  @FunctionalInterface
  public interface Content {
    InputStream open() throws IOException;
  }

  /** A document whose content is the given bytes. */
  public Document(String name, byte[] data) {
    this(name, data.length, Digests.sha256Hex(data), () -> new ByteArrayInputStream(data));
  }
}
