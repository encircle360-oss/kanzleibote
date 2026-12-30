package com.encircle360.oss.kanzleibote.web;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.testing.CompanyFolders;
import com.encircle360.oss.kanzleibote.testing.Samples;
import com.encircle360.oss.kanzleibote.watcher.LinkCheck;
import java.io.IOException;
import java.nio.file.Path;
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
    Path base = CompanyFolders.create(temp.resolve("docs/belege"));
    Companies companies = new Companies(base, Set.of(CompanyFolders.A));
    LinkCheck links =
        new LinkCheck(companies, null) {
          @Override
          public Map<String, String> problems(String company) {
            return Map.of("Kontoauszug", "not on the file system of the staging folder");
          }
        };
    ItemController controller =
        new ItemController(null, companies, null, links, DataSize.ofMegabytes(200));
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
