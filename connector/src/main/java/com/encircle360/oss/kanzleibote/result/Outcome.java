package com.encircle360.oss.kanzleibote.result;

import java.util.Optional;

/**
 * What the upload program's final log says about a file, by the value of {@code state=}. Observed
 * in the final log are {@code FileDeletedOrMoved}, {@code JobDeletedOrMoved}, {@code
 * JobCreationFailed} and {@code JobProtocolEntriesSuccess}.
 */
public enum Outcome {
  /** {@code JobCreationFailed}: the program could not create the upload job; the file stays. */
  REFUSED(true),
  /** {@code JobProtocolEntriesSuccess}: the protocol entries of a finished upload are written. */
  UPLOADED(true),
  /**
   * {@code FileDeletedOrMoved} or {@code JobDeletedOrMoved}: the file or the package left the
   * watched folder through the program; for a plain file this is its success.
   */
  DELETED_OR_MOVED(false),
  /**
   * Any other state ending in {@code Failed}: shown on the item, never a refusal, never a reason to
   * take a file back, as it may be passing or come after a finished upload.
   */
  PROBLEM(false);

  private final boolean decisive;

  Outcome(boolean decisive) {
    this.decisive = decisive;
  }

  /**
   * Whether the entry states the result of the upload itself; a file that left the folder counts
   * only when no such entry exists.
   */
  public boolean decisive() {
    return decisive;
  }

  static Optional<Outcome> ofLogged(String value) {
    return switch (value) {
      case "JobCreationFailed" -> Optional.of(REFUSED);
      case "JobProtocolEntriesSuccess" -> Optional.of(UPLOADED);
      case "FileDeletedOrMoved", "JobDeletedOrMoved" -> Optional.of(DELETED_OR_MOVED);
      default -> value.endsWith("Failed") ? Optional.of(PROBLEM) : Optional.empty();
    };
  }
}
