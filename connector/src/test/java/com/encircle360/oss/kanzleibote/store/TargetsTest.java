package com.encircle360.oss.kanzleibote.store;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class TargetsTest {

  @TempDir Path root;
  private Path file;
  private List<Path> reserved;

  @BeforeEach
  void setUp() throws IOException {
    Files.createDirectories(root.resolve("belege/1001-1/Rechnungseingang"));
    Files.createDirectories(root.resolve("archiv"));
    Files.createDirectories(root.resolve(".kanzleibote/items"));
    file = root.resolve(".kanzleibote/targets.json");
    reserved = List.of(root.resolve(".kanzleibote"), root.resolve("archiv"));
  }

  private Targets read(String json) throws IOException {
    Files.writeString(file, json);
    return Targets.read(file, root, reserved);
  }

  @Test
  void aTargetNeedsAnExistingFolderAndAClient() throws IOException {
    Targets targets =
        read(
            """
            {"invoice-in": {"folder": "belege/1001-1/Rechnungseingang", "client": "01001-01"}}
            """);

    assertThat(targets.refused()).isEmpty();
    TargetFolder target = targets.usable().get(Target.INVOICE_IN);
    assertThat(target.folder()).isEqualTo(root.resolve("belege/1001-1/Rechnungseingang"));
    assertThat(target.client()).isEqualTo("1001-1");
  }

  @Test
  void refusesEveryEntryItCannotUseAndSaysWhy() throws IOException {
    Targets targets =
        read(
            """
            {
              "invoice-in": "belege/1001-1/Rechnungseingang",
              "invoice-out": {"client": "1001-1"},
              "cash": {"folder": "belege/1001-1/Rechnungseingang"},
              "other": {"folder": "belege/1001-1/Rechnungseingang", "client": "1001"},
              "xml": {"folder": 5, "client": 7},
              "unknown": {"folder": "belege", "client": "1001-1"}
            }
            """);

    assertThat(targets.usable()).isEmpty();
    assertThat(targets.refused())
        .containsEntry("invoice-in", "needs an object with folder and client")
        .containsEntry("invoice-out", "names no folder")
        .containsEntry("cash", "names no client")
        .containsEntry("other", "client must be adviser-client, such as 1001-1")
        .containsEntry("xml", "names no folder")
        .containsEntry("unknown", "is no known target");
  }

  @Test
  void refusesFoldersOutsideTheRootReservedOrMissing() throws IOException {
    Targets targets =
        read(
            """
            {
              "invoice-in": {"folder": "../outside", "client": "1001-1"},
              "invoice-out": {"folder": ".", "client": "1001-1"},
              "cash": {"folder": ".kanzleibote/items", "client": "1001-1"},
              "other": {"folder": "archiv", "client": "1001-1"},
              "xml": {"folder": "belege/missing", "client": "1001-1"}
            }
            """);

    assertThat(targets.usable()).isEmpty();
    assertThat(targets.refused())
        .containsEntry("invoice-in", "folder is outside the documents folder or reserved")
        .containsEntry("invoice-out", "folder is outside the documents folder or reserved")
        .containsEntry("cash", "folder is outside the documents folder or reserved")
        .containsEntry("other", "folder is outside the documents folder or reserved")
        .containsEntry("xml", "folder does not exist");
  }

  @Test
  void noTargetsAndNoComplaintBeforeTheMappingExists() {
    Targets targets = Targets.read(file, root, reserved);

    assertThat(targets.usable()).isEmpty();
    assertThat(targets.refused()).isEmpty();
  }

  @Test
  void aMappingThatIsNoJsonObjectIsRefusedAsAWhole() throws IOException {
    assertThat(read("not json").refused()).containsEntry("targets.json", "is not valid JSON");
    assertThat(read("[1, 2]").refused()).containsEntry("targets.json", "must be a JSON object");
  }
}
