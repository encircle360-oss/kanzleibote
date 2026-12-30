package com.encircle360.oss.kanzleibote.watcher;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class ProcessScanTest {

  @TempDir Path proc;

  @Test
  void findsTheProgramByItsCommandLine() throws IOException {
    write("42", "C:\\users\\bt\\Program.exe\0");
    write("7", "Program.exe\0--flag\0");
    write("43", "/usr/bin/wineserver\0");
    Files.createDirectories(proc.resolve("self"));
    Files.createDirectories(proc.resolve("99"));
    assertThat(ProcessScan.pids(proc, "Program.exe")).containsExactly(7L, 42L);
  }

  @Test
  void nothingWithoutAProcFileSystem() {
    assertThat(ProcessScan.pids(proc.resolve("missing"), "Program.exe")).isEmpty();
  }

  private void write(String pid, String cmdline) throws IOException {
    Files.createDirectories(proc.resolve(pid));
    Files.writeString(proc.resolve(pid).resolve("cmdline"), cmdline);
  }
}
