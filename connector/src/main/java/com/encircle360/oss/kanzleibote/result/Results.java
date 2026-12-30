package com.encircle360.oss.kanzleibote.result;

import java.time.Instant;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.stream.IntStream;

/** The entries of the result log as read at one moment, in the order they were read. */
public final class Results {

  private final List<ResultEntry> entries;

  Results(List<ResultEntry> entries) {
    this.entries = List.copyOf(entries);
  }

  /**
   * The entry that decides about a file of a client: of the entries written at or after {@code
   * since}, the newest that states the result of the upload, or, when there is none, the newest
   * that reports the file gone from the folder. Of two entries with the same time the one read
   * later counts. File names are compared without case, as on Windows.
   */
  public Optional<ResultEntry> latest(String client, String file, Instant since) {
    return latest(client, file, null, since, null, true);
  }

  /**
   * As {@link #latest(String, String, Instant)}, within a window and a folder: entries before
   * {@code until} (null for open), naming the folder when they name one (null for any), and with
   * {@code movedCounts} false a file leaving the folder decides nothing, as for a package.
   */
  public Optional<ResultEntry> latest(
      String client,
      String file,
      String folder,
      Instant since,
      Instant until,
      boolean movedCounts) {
    return latest(client, file, folder, since, until, movedCounts, null);
  }

  /**
   * Like {@link #latest(String, String, String, Instant, Instant, boolean)}, leaving out refusals
   * stamped before {@code refusalsFrom}.
   */
  public Optional<ResultEntry> latest(
      String client,
      String file,
      String folder,
      Instant since,
      Instant until,
      boolean movedCounts,
      Instant refusalsFrom) {
    String name = file.toLowerCase(Locale.ROOT);
    List<Integer> matching =
        IntStream.range(0, entries.size())
            .filter(i -> {
              ResultEntry entry = entries.get(i);
              return entry.client().equals(client)
                  && entry.file().toLowerCase(Locale.ROOT).equals(name)
                  && (folder == null
                      || entry.folder() == null
                      || entry.folder().equalsIgnoreCase(folder))
                  && !entry.time().isBefore(since)
                  && (until == null || entry.time().isBefore(until))
                  && entry.outcome() != Outcome.PROBLEM
                  && !(entry.outcome() == Outcome.REFUSED
                      && refusalsFrom != null
                      && entry.time().isBefore(refusalsFrom))
                  && (movedCounts || entry.outcome().decisive());
            })
            .boxed()
            .toList();
    Comparator<Integer> newest =
        Comparator.<Integer, Instant>comparing(i -> entries.get(i).time())
            .thenComparing(Comparator.naturalOrder());
    Optional<Integer> decisive =
        matching.stream().filter(i -> entries.get(i).outcome().decisive()).max(newest);
    return decisive.or(() -> matching.stream().max(newest)).map(entries::get);
  }

  /** The newest other failure the log names for the file in the window, shown as information. */
  public Optional<ResultEntry> latestProblem(
      String client, String file, String folder, Instant since, Instant until) {
    String name = file.toLowerCase(Locale.ROOT);
    return entries.stream()
        .filter(entry ->
            entry.outcome() == Outcome.PROBLEM
                && entry.client().equals(client)
                && entry.file().toLowerCase(Locale.ROOT).equals(name)
                && (folder == null
                    || entry.folder() == null
                    || entry.folder().equalsIgnoreCase(folder))
                && !entry.time().isBefore(since)
                && (until == null || entry.time().isBefore(until)))
        .reduce((first, second) -> second.time().isBefore(first.time()) ? first : second);
  }
}
