package com.encircle360.oss.kanzleibote.config;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.nio.file.Path;
import java.time.ZoneId;
import java.util.List;
import org.junit.jupiter.api.Test;

class KanzleibotePropertiesTest {

  private static KanzleiboteProperties.Watcher watcher(String zone) {
    return new KanzleiboteProperties.Watcher("Program.exe", Path.of("/proc"), null, null, zone, 30);
  }

  @Test
  void theArchiveLiesBelowTheRootUnlessConfigured() {
    assertThat(new KanzleiboteProperties(Path.of("/data/docs/"), null, null, watcher(null)).archive())
        .isEqualTo(Path.of("/data/docs/archiv"));
    assertThat(
            new KanzleiboteProperties(Path.of("/data/docs"), Path.of("/data/out/../done"), null, null)
                .archive())
        .isEqualTo(Path.of("/data/done"));
  }

  @Test
  void theCompaniesLieBelowBelegeAndNoneIsAllowedUnlessConfigured() {
    KanzleiboteProperties.Companies companies =
        new KanzleiboteProperties(Path.of("/data/docs"), null, null, null).companies();

    assertThat(companies.base()).isEqualTo(Path.of("/data/docs/belege"));
    assertThat(companies.allowed()).isEmpty();
  }

  @Test
  void normalisesTheAllowedCompaniesAndTheBase() {
    KanzleiboteProperties.Companies companies =
        new KanzleiboteProperties(
                Path.of("/data/docs"),
                null,
                new KanzleiboteProperties.Companies(
                    Path.of("/data/docs/x/../upload"), List.of(" 01001-0001", "29098-55003")),
                null)
            .companies();

    assertThat(companies.base()).isEqualTo(Path.of("/data/docs/upload"));
    assertThat(companies.allowed()).containsExactly("1001-1", "29098-55003");
    assertThat(
            new KanzleiboteProperties(
                    Path.of("/data/docs"),
                    null,
                    new KanzleiboteProperties.Companies(Path.of("/data/docs"), null),
                    null)
                .companies()
                .base())
        .isEqualTo(Path.of("/data/docs"));
  }

  @Test
  void refusesACompanyThatIsNoAdviserClientAndABaseOutsideTheRoot() {
    assertThatThrownBy(
            () ->
                new KanzleiboteProperties(
                    Path.of("/data/docs"),
                    null,
                    new KanzleiboteProperties.Companies(null, List.of("1001-1", "Muster GmbH")),
                    null))
        .isInstanceOf(InvalidConfigurationException.class)
        .hasMessage(
            "kanzleibote.companies.allowed names Muster GmbH, which is no adviser-client such as"
                + " 1001-1");
    assertThatThrownBy(
            () ->
                new KanzleiboteProperties(
                    Path.of("/data/docs"),
                    null,
                    new KanzleiboteProperties.Companies(Path.of("/data/other"), null),
                    null))
        .isInstanceOf(InvalidConfigurationException.class)
        .hasMessage("kanzleibote.companies.base /data/other is not inside kanzleibote.root /data/docs");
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
