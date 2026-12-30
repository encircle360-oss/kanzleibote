package com.encircle360.oss.kanzleibote.check;

/** The limits DATEV documents for Belegtransfer uploads. */
public final class Limits {

  public static final int MAX_FILE_BYTES = 20 * 1024 * 1024;
  public static final int MAX_ZIP_ENTRIES = 5000;
  public static final long MAX_ZIP_UNCOMPRESSED_BYTES = 1024L * 1024 * 1024;
  public static final int MAX_FILENAME_LENGTH = 180;

  private Limits() {}
}
