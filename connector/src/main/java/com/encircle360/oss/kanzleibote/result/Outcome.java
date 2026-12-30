package com.encircle360.oss.kanzleibote.result;

import java.util.Arrays;
import java.util.Optional;

/** What the upload program's result log says about a file, by the value of {@code state=}. */
public enum Outcome {
  /** The program could not create the upload job: the file was refused. */
  REFUSED("JobCreationFailed", true),
  /** The program wrote the protocol entries of a finished upload. */
  UPLOADED("JobProtocolEntriesSuccess", true),
  /** The file left the watched folder through the program. */
  DELETED_OR_MOVED("FileDeletedOrMoved", false);

  private final String logged;
  private final boolean decisive;

  Outcome(String logged, boolean decisive) {
    this.logged = logged;
    this.decisive = decisive;
  }

  /**
   * Whether the entry states the result of the upload itself; a file that left the folder counts
   * only when no such entry exists.
   */
  public boolean decisive() {
    return decisive;
  }

  /** The outcome of a logged state; every state that ends in {@code Failed} is a refusal. */
  static Optional<Outcome> ofLogged(String value) {
    return Arrays.stream(values())
        .filter(o -> o.logged.equals(value))
        .findFirst()
        .or(() -> value.endsWith("Failed") ? Optional.of(REFUSED) : Optional.empty());
  }
}
