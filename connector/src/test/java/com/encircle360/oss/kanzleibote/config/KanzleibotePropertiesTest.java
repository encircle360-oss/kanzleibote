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
                new KanzleiboteProperties.Companies(
                    Path.of("/data/docs/x/../upload"),
                    List.of(" 01001-0001", "29098-55003"),
                    List.of("29098-55003")),
                null,
                null)
            .companies();

    assertThat(companies.base()).isEqualTo(Path.of("/data/docs/upload"));
    assertThat(companies.allowed()).containsExactly("1001-1", "29098-55003");
    assertThat(companies.previousStore()).containsExactly("29098-55003");
    assertThat(
            new KanzleiboteProperties(
                    Path.of("/data/docs"),
                    new KanzleiboteProperties.Companies(Path.of("/data/docs"), null, null),
                    null,
                    null)
                .companies()
                .base())
        .isEqualTo(Path.of("/data/docs"));
  }

  @Test
  void refusesACompanyThatIsNoAdviserClientAndABaseOutsideTheRoot() {
    assertThatThrownBy(() ->
            new KanzleiboteProperties(
                Path.of("/data/docs"),
                new KanzleiboteProperties.Companies(null, List.of("1001-1", "Muster GmbH"), null),
                null,
                null))
        .isInstanceOf(InvalidConfigurationException.class)
        .hasMessage(
            "kanzleibote.companies.allowed names Muster GmbH, which is no adviser-client such as"
                + " 1001-1");
    assertThatThrownBy(() ->
            new KanzleiboteProperties(
                Path.of("/data/docs"),
                new KanzleiboteProperties.Companies(Path.of("/data/other"), null, null),
                null,
                null))
        .isInstanceOf(InvalidConfigurationException.class)
        .hasMessage(
            "kanzleibote.companies.base /data/other is not inside kanzleibote.root /data/docs");
  }

  @Test
  void theLogTimeZoneOfTheDesktopIsRequired() {
    for (String missing : new String[] {null, " "}) {
      assertThatThrownBy(() -> watcher(missing).zone())
          .isInstanceOf(InvalidConfigurationException.class)
          .hasMessage(
              "kanzleibote.watcher.log-time-zone is missing: set it to the time zone of the"
                  + " desktop, such as Europe/Berlin");
    }
    assertThat(watcher(" Europe/Berlin ").zone()).isEqualTo(ZoneId.of("Europe/Berlin"));
  }

  @Test
  void refusesANameThatIsNoTimeZone() {
    assertThatThrownBy(() -> watcher("Mars/Olympus").zone())
        .isInstanceOf(InvalidConfigurationException.class)
        .hasMessage("kanzleibote.watcher.log-time-zone Mars/Olympus is no time zone");
  }
}
