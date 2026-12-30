package com.encircle360.oss.kanzleibote.watcher;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Stream;

/**
 * Finds the program's processes in a proc file system. The service shares the desktop container's
 * PID namespace, so the Wine process of the program is visible there.
 */
public final class ProcessScan {

  private ProcessScan() {}

  public static List<Long> pids(Path proc, String processName) {
    List<Long> pids = new ArrayList<>();
    byte[] needle = processName.getBytes(StandardCharsets.UTF_8);
    try (Stream<Path> entries = Files.list(proc)) {
      for (Path entry : entries.toList()) {
        String name = entry.getFileName().toString();
        if (!name.chars().allMatch(Character::isDigit) || !commandLineContains(entry, needle)) {
          continue;
        }
        pids.add(Long.parseLong(name));
      }
    } catch (IOException e) {
      return List.of();
    }
    pids.sort(Long::compare);
    return pids;
  }

  private static boolean commandLineContains(Path process, byte[] needle) {
    try {
      byte[] cmdline = Files.readAllBytes(process.resolve("cmdline"));
      return new String(cmdline, StandardCharsets.ISO_8859_1)
          .contains(new String(needle, StandardCharsets.ISO_8859_1));
    } catch (IOException e) {
      return false;
    }
  }
}
