package com.encircle360.oss.kanzleibote.config;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.folder.Site;
import java.nio.file.Path;
import java.util.List;
import org.junit.jupiter.api.Test;

class KanzleiboteConfigurationTest {

  @Test
  void buildsTheDefaultSiteAndEveryFurtherOne() {
    KanzleiboteProperties properties =
        new KanzleiboteProperties(
            Path.of("/data/docs"),
            null,
            new KanzleiboteProperties.Watcher(
                "Program.exe", Path.of("/proc"), null, null, "UTC", 30),
            new KanzleiboteProperties.Modes(
                new KanzleiboteProperties.Folder(
                    true,
                    List.of(
                        new KanzleiboteProperties.Site(
                            "second",
                            Path.of("/data/second"),
                            null,
                            Path.of("/data/second-status"),
                            Path.of("/data/second-status/log"),
                            "Europe/Berlin",
                            null,
                            "Program.exe",
                            30))),
                KanzleiboteProperties.Modes.DEFAULT.mail()));

    List<Site> sites = new KanzleiboteConfiguration().sites(properties);

    assertThat(sites).extracting(Site::name).containsExactly("default", "second");
    assertThat(sites.get(0).proc()).isEqualTo(Path.of("/proc"));
    assertThat(sites.get(1).proc()).isNull();
    assertThat(sites.get(1).companiesBase()).isEqualTo(Path.of("/data/second/belege"));
    assertThat(sites.get(1).status()).isEqualTo(Path.of("/data/second-status"));
  }
}
