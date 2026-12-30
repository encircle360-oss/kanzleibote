package com.encircle360.oss.kanzleibote.watcher;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.config.KanzleiboteProperties;
import com.encircle360.oss.kanzleibote.result.ResultLog;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.time.ZoneOffset;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.health.contributor.Health;
import org.springframework.boot.health.contributor.Status;

class WatcherHealthIndicatorTest {

  @TempDir Path temp;

  private Health health(Path status) {
    KanzleiboteProperties properties =
        new KanzleiboteProperties(
            temp.resolve("docs"),
            null,
            new KanzleiboteProperties.Watcher(
                "Program.exe", temp.resolve("proc"), status, null, "UTC", 30));
    ItemStore store =
        new ItemStore(
            properties.root(),
            properties.archive(),
            new ResultLog(null, ZoneOffset.UTC),
            Clock.systemUTC());
    return new WatcherHealthIndicator(properties, store).health();
  }

  @SuppressWarnings("unchecked")
  private static Map<String, Object> detail(Health health, String name) {
    return (Map<String, Object>) health.getDetails().get(name);
  }

  @Test
  void downAndUnknownWithoutProgramAndStatusFolder() {
    Health health = health(null);

    assertThat(health.getStatus()).isEqualTo(Status.DOWN);
    assertThat(health.getDetails()).containsEntry("running", false);
    assertThat(detail(health, "session")).containsEntry("signedIn", null);
    assertThat(detail(health, "setup")).containsOnly(Map.entry("state", "unknown"));
  }

  @Test
  void noSignInWithoutCredentialEntriesAndNothingFromUnreadableFiles() throws IOException {
    Path status = Files.createDirectories(temp.resolve("status"));
    Files.writeString(status.resolve("session.json"), "{\"credentialEntries\": 0}");
    Files.writeString(status.resolve("setup.json"), "{broken");

    Health health = health(status);

    assertThat(detail(health, "session"))
        .containsEntry("signedIn", false)
        .containsEntry("estimatedSessionEnd", null);
    assertThat(detail(health, "setup")).containsOnly(Map.entry("state", "unknown"));
  }

  @Test
  void aSetupWithoutStateOrMessageIsUnknown() throws IOException {
    Path status = Files.createDirectories(temp.resolve("status"));
    Files.writeString(status.resolve("setup.json"), "{}");

    assertThat(detail(health(status), "setup"))
        .containsEntry("state", "unknown")
        .containsEntry("message", "");
  }
}
