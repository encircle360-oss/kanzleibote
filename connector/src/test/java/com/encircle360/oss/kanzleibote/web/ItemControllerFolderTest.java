package com.encircle360.oss.kanzleibote.web;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.config.KanzleiboteProperties;
import com.encircle360.oss.kanzleibote.delivery.Routing;
import com.encircle360.oss.kanzleibote.folder.Site;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import com.encircle360.oss.kanzleibote.testing.CompanyFolders;
import com.encircle360.oss.kanzleibote.testing.Samples;
import com.encircle360.oss.kanzleibote.testing.Sites;
import com.encircle360.oss.kanzleibote.watcher.LinkCheck;
import java.io.IOException;
import java.nio.file.Path;
import java.time.Clock;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.util.unit.DataSize;

class ItemControllerFolderTest {

  private static final String UNUSABLE = "not on the file system of the staging folder";

  @TempDir Path temp;

  private static MockHttpServletRequest request(String name) {
    MockHttpServletRequest request = new MockHttpServletRequest();
    request.setQueryString("filename=" + name);
    request.setContent(Samples.PDF);
    return request;
  }

  @Test
  void refusesOnlyTheKindsOfAnUnusableFolderAndAnswersARetryOfAPlacedItem() throws IOException {
    CompanyFolders.create(temp.resolve("docs/belege"));
    Site site = Sites.site("default", temp.resolve("docs"), null, ZoneOffset.UTC);
    Routing routing =
        new Routing(
            new Companies(List.of(site)), false, Map.of(), Set.of(CompanyFolders.A), Set.of());
    Map<String, String> broken = new TreeMap<>(Map.of("Kontoauszug", UNUSABLE));
    LinkCheck links =
        new LinkCheck(routing) {
          @Override
          public Map<String, String> problems(String company) {
            return broken;
          }
        };
    ItemStore store = new ItemStore(temp.resolve("records"), List.of(site), Clock.systemUTC());
    ItemController controller =
        new ItemController(
            store,
            routing,
            new KanzleiboteProperties(
                temp.resolve("docs"),
                null,
                new KanzleiboteProperties.Watcher(
                    "Program.exe", Path.of("/proc"), null, null, "UTC", 30),
                null),
            null,
            links,
            DataSize.ofMegabytes(200));

    assertThat(
            controller
                .place(CompanyFolders.A, "invoice-in", "k1", request("a.pdf"))
                .getStatusCode()
                .value())
        .isEqualTo(201);
    assertThatThrownBy(
            () -> controller.place(CompanyFolders.A, "bank-statement", "k2", request("b.pdf")))
        .isInstanceOfSatisfying(
            Refusal.class,
            r -> {
              assertThat(r.status()).isEqualTo(503);
              assertThat(r.code()).isEqualTo("folder_not_usable");
            });
    broken.put("Rechnungseingang", UNUSABLE);
    assertThat(
            controller
                .place(CompanyFolders.A, "invoice-in", "k1", request("a.pdf"))
                .getStatusCode()
                .value())
        .isEqualTo(200);
    assertThatThrownBy(
            () -> controller.place(CompanyFolders.A, "invoice-in", "k3", request("c.pdf")))
        .isInstanceOf(Refusal.class);
    assertThat(
            controller
                .company(CompanyFolders.A)
                .path("unusable_folders")
                .path("Kontoauszug")
                .asString())
        .isEqualTo(UNUSABLE);
    broken.clear();
    broken.put(LinkCheck.STAGING + "default", "FileSystemException");
    assertThatThrownBy(
            () -> controller.place(CompanyFolders.A, "bank-statement", "k4", request("d.pdf")))
        .isInstanceOf(Refusal.class);
  }
}
