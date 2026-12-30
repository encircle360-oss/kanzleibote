package com.encircle360.oss.kanzleibote.store;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.Test;

class DigestsTest {

  @Test
  void hashesWithSha256() {
    assertThat(Digests.sha256Hex("abc".getBytes(StandardCharsets.US_ASCII)))
        .isEqualTo("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
  }

  @Test
  void aMissingAlgorithmIsAnError() {
    assertThatThrownBy(() -> Digests.digest("NO-SUCH-DIGEST"))
        .isInstanceOf(IllegalStateException.class)
        .hasMessage("NO-SUCH-DIGEST is not available");
  }
}
