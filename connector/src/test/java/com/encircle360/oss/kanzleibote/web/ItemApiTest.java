package com.encircle360.oss.kanzleibote.web;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.testing.ResultLines;
import com.encircle360.oss.kanzleibote.testing.Samples;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.Socket;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.temporal.ChronoUnit;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class ItemApiTest {

  private static final String TOKEN = "s".repeat(40);
  private static final String FOLDER = "belege/1001-1 Muster/Rechnungseingang";
  private static final String XML_FOLDER = "belege/1001-1 Muster/XML";
  private static final Path ROOT;
  private static final Path LOG;
  private static final Path PROC;
  private static final JsonMapper JSON = JsonMapper.builder().build();

  static {
    try {
      Path temp = Files.createTempDirectory("kanzleibote-api");
      ROOT = temp.resolve("docs");
      PROC = temp.resolve("proc");
      LOG = Files.createDirectories(temp.resolve("status/log"));
      Files.createDirectories(PROC.resolve("42"));
      Files.writeString(PROC.resolve("42/cmdline"), "C:\\app\\Program.exe\0");
      Files.createDirectories(temp.resolve("status"));
      Files.writeString(
          temp.resolve("status/setup.json"), "{\"state\": \"installed\", \"message\": \"ok\"}");
      Files.writeString(
          temp.resolve("status/session.json"),
          "{\"credentialEntries\": 1, \"credentialWrittenAt\": \"2026-12-30T12:00:00Z\","
              + " \"updatedAt\": \"2026-12-30T12:00:30Z\"}");
    } catch (IOException e) {
      throw new ExceptionInInitializerError(e);
    }
  }

  @DynamicPropertySource
  static void properties(DynamicPropertyRegistry registry) {
    registry.add("kanzleibote.api-token", () -> TOKEN);
    registry.add("kanzleibote.root", ROOT::toString);
    registry.add("kanzleibote.watcher.proc", PROC::toString);
    registry.add("kanzleibote.watcher.process-name", () -> "Program.exe");
    registry.add("kanzleibote.watcher.status", () -> ROOT.getParent().resolve("status").toString());
    registry.add("kanzleibote.watcher.log-directory", LOG::toString);
    registry.add("kanzleibote.watcher.log-time-zone", () -> "UTC");
  }

  @Value("${local.server.port}")
  int port;

  private final HttpClient client = HttpClient.newHttpClient();

  @BeforeEach
  void folders() throws IOException {
    for (String folder : new String[] {FOLDER, XML_FOLDER, "archiv", "../status/log"}) {
      Files.createDirectories(ROOT.resolve(folder));
      try (var files = Files.list(ROOT.resolve(folder))) {
        for (Path file : files.toList()) {
          Files.delete(file);
        }
      }
    }
    Files.writeString(
        ROOT.resolve(".kanzleibote/targets.json"),
        """
        {
          "invoice-in": {"folder": "%s", "client": "1001-1"},
          "xml": {"folder": "%s", "client": "1001-1"},
          "cash": {"folder": "%s"}
        }
        """
            .formatted(FOLDER, XML_FOLDER, FOLDER));
  }

  @Test
  void probesNeedNoTokenEverythingElseDoes() throws Exception {
    assertThat(get("/actuator/health/liveness", null).statusCode()).isEqualTo(200);
    assertThat(get("/actuator/health/readiness", null).statusCode()).isEqualTo(200);
    assertThat(get("/actuator/health", null).statusCode()).isEqualTo(401);
    assertThat(get("/v1/items", "wrong").statusCode()).isEqualTo(401);
    assertThat(post("invoice-in", "a.pdf", Samples.PDF, "k", null).statusCode()).isEqualTo(401);
  }

  @Test
  void placeReplayAndState() throws Exception {
    HttpResponse<String> created = post("invoice-in", "a.pdf", Samples.PDF, "api-1", TOKEN);
    assertThat(created.statusCode()).isEqualTo(201);
    JsonNode item = JSON.readTree(created.body());
    assertThat(item.path("state").asString()).isEqualTo("waiting");
    assertThat(item.has("request_digest")).isFalse();
    assertThat(Files.readAllBytes(ROOT.resolve(FOLDER).resolve("a.pdf"))).isEqualTo(Samples.PDF);

    HttpResponse<String> again = post("invoice-in", "a.pdf", Samples.PDF, "api-1", TOKEN);
    assertThat(again.statusCode()).isEqualTo(200);
    assertThat(JSON.readTree(again.body()).path("id")).isEqualTo(item.path("id"));

    String id = item.path("id").asString();
    assertThat(JSON.readTree(get("/v1/items/" + id, TOKEN).body()).path("state").asString())
        .isEqualTo("waiting");
    assertThat(get("/v1/items/" + "0".repeat(32), TOKEN).statusCode()).isEqualTo(404);
    assertThat(JSON.readTree(get("/v1/items", TOKEN).body()).path("items").size()).isPositive();

    HttpResponse<String> conflict = post("invoice-in", "b.pdf", Samples.PDF, "api-1", TOKEN);
    assertThat(conflict.statusCode()).isEqualTo(409);
  }

  @Test
  void refusalsNeverReachTheFolder() throws Exception {
    Object[][] cases = {
      {"invoice-in", "../x.pdf", Samples.PDF, 400},
      {"invoice-in", "x.exe", Samples.PDF, 415},
      {"invoice-in", "x.pdf", Samples.PNG, 415},
      {"nowhere", "x.pdf", Samples.PDF, 404},
      {"cash", "x.pdf", Samples.PDF, 503},
      {"invoice-in", "x.zip", Samples.encrypted(Map.of("a.pdf", Samples.PDF)), 415},
      {"xml", "x.pdf", Samples.PDF, 415},
      {"xml", "x.zip", Samples.zip(Map.of("a.pdf", Samples.PDF)), 400},
    };
    int index = 0;
    for (Object[] c : cases) {
      HttpResponse<String> response =
          post((String) c[0], (String) c[1], (byte[]) c[2], "refused-" + index++, TOKEN);
      assertThat(response.statusCode()).as("%s %s", c[0], c[1]).isEqualTo((int) c[3]);
    }
    assertThat(post("invoice-in", "a.pdf", Samples.PDF, "", TOKEN).statusCode()).isEqualTo(400);
    try (var files = Files.list(ROOT.resolve(FOLDER))) {
      assertThat(files).isEmpty();
    }
  }

  @Test
  void anOversizedBodyIsRefusedByItsDeclaredLengthBeforeItIsSent() throws Exception {
    // The headers alone: the answer must come without the body ever being read.
    try (Socket socket = new Socket("127.0.0.1", port)) {
      socket.setSoTimeout(10_000);
      String request =
          "POST /v1/items/invoice-in?filename=big.pdf HTTP/1.1\r\n"
              + "Host: 127.0.0.1\r\n"
              + "Authorization: Bearer "
              + TOKEN
              + "\r\n"
              + "Idempotency-Key: big\r\n"
              + "Content-Length: "
              + (21 * 1024 * 1024)
              + "\r\n\r\n";
      socket.getOutputStream().write(request.getBytes(StandardCharsets.US_ASCII));
      socket.getOutputStream().flush();
      String status =
          new BufferedReader(
                  new InputStreamReader(socket.getInputStream(), StandardCharsets.US_ASCII))
              .readLine();
      assertThat(status).startsWith("HTTP/1.1 413");
    }
  }

  @Test
  void aBodySentAsFormIsStillTakenAsTheFile() throws Exception {
    HttpRequest request =
        HttpRequest.newBuilder(URI.create(base() + "/v1/items/invoice-in?filename=form%20case.pdf"))
            .header("Authorization", "Bearer " + TOKEN)
            .header("Idempotency-Key", "form-1")
            .header("Content-Type", "application/x-www-form-urlencoded")
            .POST(HttpRequest.BodyPublishers.ofByteArray(Samples.PDF))
            .build();
    assertThat(client.send(request, HttpResponse.BodyHandlers.ofString()).statusCode())
        .isEqualTo(201);
    assertThat(Files.readAllBytes(ROOT.resolve(FOLDER).resolve("form case.pdf")))
        .isEqualTo(Samples.PDF);
  }

  @Test
  void aBrokenlyEncodedNameIsRefused() throws Exception {
    assertThat(ItemController.filename(null)).isEmpty();
    assertThat(ItemController.filename("other=1")).isEmpty();
    org.assertj.core.api.Assertions.assertThatThrownBy(
            () -> ItemController.filename("filename=%zz"))
        .isInstanceOf(com.encircle360.oss.kanzleibote.check.Refusal.class);
  }

  @Test
  void zipsAreUnpackedForDocumentFoldersAndKeptForTheXmlInterface() throws Exception {
    byte[] batch = Samples.zip(Map.of("c.pdf", Samples.PDF));
    assertThat(post("invoice-in", "batch.zip", batch, "zip-1", TOKEN).statusCode()).isEqualTo(201);
    assertThat(ROOT.resolve(FOLDER).resolve("c.pdf")).exists();

    byte[] export = Samples.zip(Map.of("document.xml", Samples.XML, "d.pdf", Samples.PDF));
    assertThat(post("xml", "export.zip", export, "zip-2", TOKEN).statusCode()).isEqualTo(201);
    assertThat(Files.readAllBytes(ROOT.resolve("belege/1001-1 Muster/XML/export.zip")))
        .isEqualTo(export);
  }

  @Test
  void healthShowsTheProgramTheSetupAndTheTargets() throws Exception {
    HttpResponse<String> response = get("/actuator/health", TOKEN);
    JsonNode watcher = JSON.readTree(response.body()).path("components").path("watcher");
    assertThat(watcher.path("status").asString()).isEqualTo("UP");
    assertThat(watcher.path("details").path("pids").get(0).asLong()).isEqualTo(42L);
    JsonNode session = watcher.path("details").path("session");
    assertThat(session.path("signedIn").asBoolean()).isTrue();
    assertThat(session.path("estimatedSessionEnd").asString()).isEqualTo("2027-01-29T12:00:00Z");
    assertThat(watcher.path("details").path("setup").path("state").asString())
        .isEqualTo("installed");
    JsonNode target = watcher.path("details").path("targets").path("invoice-in");
    assertThat(target.path("folder").asString()).isEqualTo(FOLDER);
    assertThat(target.path("client").asString()).isEqualTo("1001-1");
    assertThat(watcher.path("details").path("refusedTargets").path("cash").asString())
        .isEqualTo("names no client");
  }

  @Test
  void describesTheConnectorItsInterfaceAndItsTargetsWithoutPaths() throws Exception {
    assertThat(get("/v1", null).statusCode()).isEqualTo(401);
    HttpResponse<String> response = get("/v1", TOKEN);

    assertThat(response.statusCode()).isEqualTo(200);
    JsonNode description = JSON.readTree(response.body());
    assertThat(description.path("name").asString()).isEqualTo("Kanzleibote Connector");
    assertThat(description.path("version").asString()).isNotBlank();
    assertThat(description.path("interface").asInt()).isEqualTo(1);
    assertThat(description.path("states").toString())
        .isEqualTo("[\"not_placed\",\"failed\",\"waiting\",\"gone\",\"uploaded\"]");
    assertThat(description.path("limits").path("max_file_bytes").asInt()).isEqualTo(20971520);
    JsonNode targets = description.path("targets");
    assertThat(targets.size()).isEqualTo(5);
    JsonNode invoiceIn = targets.get(0);
    assertThat(invoiceIn.path("name").asString()).isEqualTo("invoice-in");
    assertThat(invoiceIn.path("ready").asBoolean()).isTrue();
    assertThat(invoiceIn.path("accepts").toString()).contains("\"pdf\"", "\"zip\"");
    assertThat(invoiceIn.path("zip").asString()).isEqualTo("unpacked");
    JsonNode cash = targets.get(2);
    assertThat(cash.path("name").asString()).isEqualTo("cash");
    assertThat(cash.path("ready").asBoolean()).isFalse();
    JsonNode xml = targets.get(4);
    assertThat(xml.path("accepts").toString()).isEqualTo("[\"zip\"]");
    assertThat(xml.path("zip").asString())
        .isEqualTo("placed unopened, with document.xml at its root");
    assertThat(response.body()).doesNotContain("belege", "1001-1", ROOT.toString());
  }

  @Test
  void anItemTheProgramRefusedShowsTheReasonAndTheCode() throws Exception {
    HttpResponse<String> created = post("invoice-in", "refused.pdf", Samples.PDF, "log-1", TOKEN);
    String id = JSON.readTree(created.body()).path("id").asString();
    String later =
        OffsetDateTime.now(ZoneOffset.UTC)
            .plusMinutes(1)
            .truncatedTo(ChronoUnit.SECONDS)
            .toString();
    Files.writeString(
        LOG.resolve("upload.log"), ResultLines.refused(later, "1001-1", "refused.pdf") + "\n");

    JsonNode item = JSON.readTree(get("/v1/items/" + id, TOKEN).body());

    assertThat(item.path("state").asString()).isEqualTo("failed");
    assertThat(item.path("files").get(0).path("reason").asString()).isEqualTo(ResultLines.REASON);
    assertThat(item.path("files").get(0).path("code").asString()).isEqualTo(ResultLines.CODE);
  }

  private HttpResponse<String> get(String path, String token) throws Exception {
    HttpRequest.Builder request = HttpRequest.newBuilder(URI.create(base() + path));
    if (token != null) {
      request.header("Authorization", "Bearer " + token);
    }
    return client.send(request.build(), HttpResponse.BodyHandlers.ofString());
  }

  private HttpResponse<String> post(
      String target, String name, byte[] body, String key, String token) throws Exception {
    HttpRequest.Builder request =
        HttpRequest.newBuilder(
                URI.create(
                    base()
                        + "/v1/items/"
                        + target
                        + "?filename="
                        + URLEncoder.encode(name, StandardCharsets.UTF_8)))
            .POST(HttpRequest.BodyPublishers.ofByteArray(body));
    if (!key.isEmpty()) {
      request.header("Idempotency-Key", key);
    }
    if (token != null) {
      request.header("Authorization", "Bearer " + token);
    }
    return client.send(request.build(), HttpResponse.BodyHandlers.ofString());
  }

  private String base() {
    return "http://127.0.0.1:" + port;
  }
}
