package com.encircle360.oss.kanzleibote.config;

import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class KanzleiboteConfigurationTest {

  @TempDir Path temp;

  @Test
  void aRecordsFolderTheConnectorCannotUseStopsTheStartWithAMessage() throws IOException {
    Path file = Files.writeString(temp.resolve("records"), "not a folder");
    KanzleiboteProperties properties =
        new KanzleiboteProperties(
            temp.resolve("docs"),
            null,
            new KanzleiboteProperties.Watcher(
                "Program.exe", Path.of("/proc"), null, null, "UTC", 30));

    assertThatThrownBy(() -> new KanzleiboteConfiguration().itemStore(properties, file))
        .isInstanceOf(InvalidConfigurationException.class)
        .hasMessageContaining("kanzleibote.records " + file)
        .hasMessageContaining("must be folders the connector's user may write");
  }
}
