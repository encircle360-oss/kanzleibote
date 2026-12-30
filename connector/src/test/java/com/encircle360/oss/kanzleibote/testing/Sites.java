package com.encircle360.oss.kanzleibote.testing;

import com.encircle360.oss.kanzleibote.folder.Site;
import com.encircle360.oss.kanzleibote.result.ResultLog;
import java.nio.file.Path;
import java.time.ZoneId;

/** Folder sites for the tests. */
public final class Sites {

  private Sites() {}

  /** A site with its companies below {@code <root>/belege} and a result log in {@code log}. */
  public static Site site(String name, Path root, Path log, ZoneId zone) {
    return new Site(
        name,
        root,
        root.resolve("belege"),
        null,
        new ResultLog(log, zone),
        null,
        "Program.exe",
        30);
  }
}
