package com.encircle360.oss.kanzleibote.web;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.config.KanzleiboteProperties;
import com.encircle360.oss.kanzleibote.delivery.Routing;
import com.encircle360.oss.kanzleibote.testing.CompanyFolders;
import com.encircle360.oss.kanzleibote.testing.Samples;
import com.encircle360.oss.kanzleibote.testing.Sites;
import com.encircle360.oss.kanzleibote.watcher.LinkCheck;
import java.io.IOException;
import java.nio.file.Path;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.util.unit.DataSize;

class ItemControllerFolderTest {

  @TempDir Path temp;

  @Test
  void refusesACompanyWithAFolderNoFileCanBeLinkedIntoAndShowsIt() throws IOException {
    CompanyFolders.create(temp.resolve("docs/belege"));
    Routing routing =
        new Routing(
            new Companies(
                List.of(Sites.site("default", temp.resolve("docs"), null, ZoneOffset.UTC))),
            false,
            Map.of(),
            Set.of(CompanyFolders.A),
            Set.of());
    LinkCheck links =
        new LinkCheck(routing) {
          @Override
          public Map<String, String> problems(String company) {
            return Map.of("Kontoauszug", "not on the file system of the staging folder");
          }
        };
    ItemController controller =
        new ItemController(
            null,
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
    MockHttpServletRequest request = new MockHttpServletRequest();
    request.setQueryString("filename=a.pdf");
    request.setContent(Samples.PDF);

    assertThatThrownBy(() -> controller.place(CompanyFolders.A, "invoice-in", "k1", request))
        .isInstanceOfSatisfying(
            Refusal.class,
            r -> {
              assertThat(r.status()).isEqualTo(503);
              assertThat(r.code()).isEqualTo("folder_not_usable");
            });
    assertThat(
            controller
                .company(CompanyFolders.A)
                .path("unusable_folders")
                .path("Kontoauszug")
                .asString())
        .isEqualTo("not on the file system of the staging folder");
  }
}
