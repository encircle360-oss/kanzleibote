package com.encircle360.oss.kanzleibote.watcher;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.folder.Site;
import com.encircle360.oss.kanzleibote.result.ResultLog;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.health.contributor.Health;
import org.springframework.boot.health.contributor.Status;

class WatcherHealthIndicatorTest {

  @TempDir Path temp;

  private Health health(Path status) {
    return new WatcherHealthIndicator(List.of(site("default", status, temp.resolve("proc"))))
        .health();
  }

  private Site site(String name, Path status, Path proc) {
    return new Site(
        name,
        temp.resolve("docs"),
        temp.resolve("docs/belege"),
        status,
        new ResultLog(null, ZoneOffset.UTC),
        proc,
        "Program.exe",
        30);
  }

  @SuppressWarnings("unchecked")
  private static Map<String, Object> site(Health health) {
    return (Map<String, Object>)
        ((Map<String, Object>) health.getDetails().get("sites")).get("default");
  }

  @SuppressWarnings("unchecked")
  private static Map<String, Object> detail(Health health, String name) {
    return (Map<String, Object>) site(health).get(name);
  }

  @Test
  void downAndUnknownWithoutProgramAndStatusFolder() {
    Health health = health(null);

    assertThat(health.getStatus()).isEqualTo(Status.DOWN);
    assertThat(site(health)).containsEntry("running", false);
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

  @Test
  void aSiteWithoutProcessCheckShowsOnlyItsStatusFilesAndStaysUp() throws IOException {
    Path status = Files.createDirectories(temp.resolve("second-status"));
    Files.writeString(status.resolve("setup.json"), "{\"state\": \"installed\"}");

    Health health = new WatcherHealthIndicator(List.of(site("second", status, null))).health();

    assertThat(health.getStatus()).isEqualTo(Status.UP);
    @SuppressWarnings("unchecked")
    Map<String, Object> second =
        (Map<String, Object>)
            ((Map<String, Object>) health.getDetails().get("sites")).get("second");
    assertThat(second).containsEntry("running", null).doesNotContainKey("pids");
    assertThat(second.get("setup").toString()).contains("installed");
  }
}
