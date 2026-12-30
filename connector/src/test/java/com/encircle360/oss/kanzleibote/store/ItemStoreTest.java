package com.encircle360.oss.kanzleibote.store;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.check.Document;
import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.testing.Samples;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class ItemStoreTest {

  private static final String FOLDER = "belege/10001 Muster/Rechnungseingang";

  @TempDir Path temp;
  private Path root;
  private Path log;
  private ItemStore store;

  @BeforeEach
  void setUp() throws IOException {
    root = temp.resolve("docs");
    log = temp.resolve("log");
    Files.createDirectories(root.resolve(FOLDER));
    Files.createDirectories(root.resolve("archiv"));
    Files.createDirectories(log);
    store = new ItemStore(root, root.resolve("archiv"), log);
    Files.writeString(
        store.targetsFile(),
        "{\"invoice-in\": \""
            + FOLDER
            + "\", \"cash\": \"../outside\", \"other\": \".kanzleibote/items\","
            + " \"invoice-out\": \"archiv\", \"xml\": 5, \"unknown\": \"belege\"}");
  }

  private Placed place(String key, String name, byte[] data) {
    return store.place(key, Target.INVOICE_IN, List.of(new Document(name, data)), key + name);
  }

  @Test
  void placesTheFileCompleteAndLeavesNoStaging() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    assertThat(placed.created()).isTrue();
    assertThat(Files.readAllBytes(root.resolve(FOLDER).resolve("a.pdf"))).isEqualTo(Samples.PDF);
    assertThat(placed.item().path("state").asString()).isEqualTo("waiting");
    try (var staging = Files.list(root.resolve(".kanzleibote/staging"))) {
      assertThat(staging).isEmpty();
    }
  }

  @Test
  void aRepeatedCallReturnsTheItemWithoutASecondCopy() throws IOException {
    Placed first = place("k1", "a.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER).resolve("a.pdf"));
    Placed second = place("k1", "a.pdf", Samples.PDF);
    assertThat(second.created()).isFalse();
    assertThat(second.item().path("id")).isEqualTo(first.item().path("id"));
    assertThat(root.resolve(FOLDER).resolve("a.pdf")).doesNotExist();
  }

  @Test
  void theSameKeyForAnotherRequestConflicts() {
    place("k1", "a.pdf", Samples.PDF);
    assertThatThrownBy(() -> place("k1", "b.pdf", Samples.PDF))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.status()).isEqualTo(409));
  }

  @Test
  void aWaitingFileIsNeverReplaced() throws IOException {
    Files.writeString(root.resolve(FOLDER).resolve("a.pdf"), "%PDF-other");
    assertThatThrownBy(() -> place("k2", "a.pdf", Samples.PDF))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.code()).isEqualTo("name_in_use"));
    assertThat(Files.readString(root.resolve(FOLDER).resolve("a.pdf"))).isEqualTo("%PDF-other");
  }

  @Test
  void onlyFoldersInsideTheRootAndOutsideReservedOnesAreTargets() {
    assertThat(store.targets()).containsOnlyKeys(Target.INVOICE_IN);
    assertThatThrownBy(
            () -> store.place("k", Target.CASH, List.of(new Document("a.pdf", Samples.PDF)), "d"))
        .isInstanceOfSatisfying(Refusal.class, r -> assertThat(r.status()).isEqualTo(503));
  }

  @Test
  void noTargetsWithoutAReadableMapping() throws IOException {
    Files.writeString(store.targetsFile(), "not json");
    assertThat(store.targets()).isEmpty();
  }

  @Test
  void archivedWhenTheProgramMovedTheFileToTheArchive() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    Path archived = Files.createDirectories(root.resolve("archiv/10001 Muster/261230-120000"));
    Files.move(root.resolve(FOLDER).resolve("a.pdf"), archived.resolve("a_1.pdf"));
    assertThat(state(placed)).isEqualTo("archived");
    assertThat(state(placed)).isEqualTo("archived");
  }

  @Test
  void goneWhenTheFileDisappeared() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER).resolve("a.pdf"));
    assertThat(state(placed)).isEqualTo("gone");
  }

  @Test
  void takenWhenTheProgramsLogNamesTheFile() throws IOException {
    Placed placed = place("k1", "a.pdf", Samples.PDF);
    Files.delete(root.resolve(FOLDER).resolve("a.pdf"));
    Files.writeString(log.resolve("final20261230.log"), "30.12.26 12:00 INF uploaded a.pdf\n");
    assertThat(state(placed)).isEqualTo("taken");
  }

  @Test
  void severalFilesAggregate() throws IOException {
    Placed placed =
        store.place(
            "multi",
            Target.INVOICE_IN,
            List.of(new Document("a.pdf", Samples.PDF), new Document("b.png", Samples.PNG)),
            "multi");
    Files.delete(root.resolve(FOLDER).resolve("a.pdf"));
    assertThat(state(placed)).isEqualTo("waiting");
    Files.delete(root.resolve(FOLDER).resolve("b.png"));
    assertThat(state(placed)).isEqualTo("gone");
    assertThat(store.list(10)).hasSize(1);
  }

  @Test
  void aggregateRules() {
    assertThat(ItemStore.aggregate(List.of("failed", "waiting"))).isEqualTo("failed");
    assertThat(ItemStore.aggregate(List.of("archived", "archived"))).isEqualTo("archived");
    assertThat(ItemStore.aggregate(List.of("archived", "gone"))).isEqualTo("taken");
  }

  @Test
  void unknownOrMalformedIdsFindNothing() {
    assertThat(store.get("../../etc/passwd")).isEmpty();
    assertThat(store.get("0".repeat(32))).isEmpty();
  }

  private String state(Placed placed) {
    return store.get(placed.item().path("id").asString()).orElseThrow().path("state").asString();
  }
}
