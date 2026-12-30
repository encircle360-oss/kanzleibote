package com.encircle360.oss.kanzleibote.config;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.nio.file.Path;
import java.time.ZoneId;
import org.junit.jupiter.api.Test;

class KanzleibotePropertiesTest {

  private static KanzleiboteProperties.Watcher watcher(String zone) {
    return new KanzleiboteProperties.Watcher("Program.exe", Path.of("/proc"), null, null, zone, 30);
  }

  @Test
  void theArchiveLiesBelowTheRootUnlessConfigured() {
    assertThat(new KanzleiboteProperties(Path.of("/data/docs/"), null, watcher(null)).archive())
        .isEqualTo(Path.of("/data/docs/archiv"));
    assertThat(
            new KanzleiboteProperties(Path.of("/data/docs"), Path.of("/data/out/../done"), null)
                .archive())
        .isEqualTo(Path.of("/data/done"));
  }

  @Test
  void theLogTimeZoneDefaultsToTheConnectorsOwn() {
    assertThat(watcher(null).zone()).isEqualTo(ZoneId.systemDefault());
    assertThat(watcher(" ").zone()).isEqualTo(ZoneId.systemDefault());
    assertThat(watcher(" Europe/Berlin ").zone()).isEqualTo(ZoneId.of("Europe/Berlin"));
  }

  @Test
  void refusesANameThatIsNoTimeZone() {
    assertThatThrownBy(() -> watcher("Mars/Olympus").zone())
        .isInstanceOf(InvalidConfigurationException.class)
        .hasMessage("kanzleibote.watcher.log-time-zone Mars/Olympus is no time zone");
  }
}
