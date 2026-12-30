package com.encircle360.oss.kanzleibote.folder;

import com.encircle360.oss.kanzleibote.result.ResultLog;
import java.nio.file.Path;

/**
 * A desktop whose upload program, signed in as one person, serves the companies below its base.
 * Each site has a documents folder of its own; a company is bound to the site whose base holds its
 * folder.
 *
 * @param name the site's name in health output and item records
 * @param root the documents folder shared with the desktop; the staging folder lies below it, on
 *     the same file system as the watched folders
 * @param companiesBase the folder in which the upload program creates one folder per company
 * @param status the desktop's status folder; null when none is mounted
 * @param log the program's result log
 * @param proc the proc file system of the desktop's PID namespace; null when the connector does not
 *     share it, and the health then shows only the status files
 * @param processName the program's executable as it appears in a process command line
 * @param sessionDays how long a sign-in lasts according to the vendor
 */
public record Site(
    String name,
    Path root,
    Path companiesBase,
    Path status,
    ResultLog log,
    Path proc,
    String processName,
    int sessionDays) {

  /** The folder in which files are written before they are linked into a watched folder. */
  public Path staging() {
    return root.resolve(".kanzleibote").resolve("staging");
  }
}
