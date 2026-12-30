package com.encircle360.oss.kanzleibote.watcher;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.result.ResultLog;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import com.encircle360.oss.kanzleibote.testing.CompanyFolders;
import com.encircle360.oss.kanzleibote.testing.MovableClock;
import java.io.IOException;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.boot.health.contributor.Health;
import org.springframework.boot.health.contributor.Status;

class LinkCheckTest {

  @TempDir Path temp;
  private Path base;
  private MovableClock clock;
  private LinkCheck check;

  @BeforeEach
  void setUp() throws IOException {
    base = CompanyFolders.create(temp.resolve("docs/belege"));
    clock = new MovableClock(Instant.parse("2026-12-30T13:00:00Z"));
    ItemStore store =
        new ItemStore(
            temp.resolve("docs"),
            temp.resolve("records"),
            new ResultLog(null, ZoneOffset.UTC),
            clock);
    check =
        new LinkCheck(
            new Companies(base, Set.of(CompanyFolders.A, CompanyFolders.B)), store, clock);
  }

  @SuppressWarnings("unchecked")
  private static Map<String, Object> failed(Health health) {
    return (Map<String, Object>) health.getDetails().get("failed");
  }

  @Test
  void readyWhenEveryFolderOfEveryAllowedCompanyTakesALinkAndLeavesNothingBehind()
      throws java.io.IOException {
    Health health = check.health();

    assertThat(health.getStatus()).isEqualTo(Status.UP);
    assertThat(health.getDetails().get("folders")).isEqualTo(6);
    assertThat(failed(health)).isEmpty();
    try (var created =
        java.nio.file.Files.list(base.resolve(CompanyFolders.A).resolve("Kontoauszug"))) {
      assertThat(created).isEmpty();
    }
    check.run(null);
  }

  @Test
  void notReadyWithTheFolderAndTheReasonWhenALinkFailsAndCheckedAgainAfterAMinute() {
    Path statements = base.resolve(CompanyFolders.A).resolve("Kontoauszug");
    statements.toFile().setWritable(false);
    try {
      Health health = check.health();
      assertThat(health.getStatus()).isEqualTo(Status.UP);
      assertThat(check.problems(CompanyFolders.A))
          .containsEntry("Kontoauszug", "not writable for the connector");
      assertThat(check.problems(CompanyFolders.B)).isEmpty();
      check.run(null);
    } finally {
      statements.toFile().setWritable(true);
    }
    assertThat(check.problems(CompanyFolders.A)).isNotEmpty();
    clock.advance(Duration.ofMinutes(1));
    assertThat(check.problems(CompanyFolders.A)).isEmpty();
  }

  @Test
  void aFolderOnAnotherDeviceOrOneThatCannotBeReadIsAProblem() {
    Path staging = temp.resolve("docs");
    Path folder = base.resolve(CompanyFolders.A);

    assertThat(LinkCheck.problem(staging, folder, path -> path.equals(staging) ? 1L : 2L))
        .isEqualTo("not on the file system of the staging folder");
    assertThat(LinkCheck.problem(staging, temp.resolve("missing")))
        .isEqualTo("NoSuchFileException");
    assertThat(LinkCheck.problem(staging, folder)).isNull();
  }
}
