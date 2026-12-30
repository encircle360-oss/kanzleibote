package com.encircle360.oss.kanzleibote.store;

import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;

/** SHA-256 digests, which every Java runtime provides. */
public final class Digests {

  static final String SHA_256 = "SHA-256";

  private Digests() {}

  /** A new SHA-256 digest. */
  public static MessageDigest sha256() {
    return digest(SHA_256);
  }

  /** The SHA-256 digest of the data. */
  public static byte[] sha256(byte[] data) {
    return sha256().digest(data);
  }

  /** The SHA-256 digest of the data in lower-case hex. */
  public static String sha256Hex(byte[] data) {
    return HexFormat.of().formatHex(sha256(data));
  }

  static MessageDigest digest(String algorithm) {
    try {
      return MessageDigest.getInstance(algorithm);
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException(algorithm + " is not available", e);
    }
  }
}
