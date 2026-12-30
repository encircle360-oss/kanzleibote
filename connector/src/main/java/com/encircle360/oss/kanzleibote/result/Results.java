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
    String name = file.toLowerCase(Locale.ROOT);
    List<Integer> matching =
        IntStream.range(0, entries.size())
            .filter(i -> {
              ResultEntry entry = entries.get(i);
              return entry.client().equals(client)
                  && entry.file().toLowerCase(Locale.ROOT).equals(name)
                  && !entry.time().isBefore(since);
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
}
