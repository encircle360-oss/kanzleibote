package com.encircle360.oss.kanzleibote.web;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.testing.CompanyFolders;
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
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;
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
  private static final String A = CompanyFolders.A;
  private static final String B = CompanyFolders.B;
  private static final Path ROOT;
  private static final Path BASE;
  private static final Path LOG;
  private static final Path PROC;
  private static final JsonMapper JSON = JsonMapper.builder().build();

  static {
    try {
      Path temp = Files.createTempDirectory("kanzleibote-api");
      ROOT = temp.resolve("docs");
      BASE = ROOT.resolve("belege");
      PROC = temp.resolve("proc");
      LOG = Files.createDirectories(temp.resolve("status/log"));
      Files.createDirectories(PROC.resolve("42"));
      Files.writeString(PROC.resolve("42/cmdline"), "C:\\app\\Program.exe\0");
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
    registry.add("kanzleibote.limits.max-expanded-bytes", () -> "1MB");
    registry.add("kanzleibote.records", () -> ROOT.getParent().resolve("records").toString());
    registry.add("kanzleibote.companies.allowed", () -> A + "," + B + ",7777-7");
    registry.add("kanzleibote.companies.previous-store", () -> A + "," + B);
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
    CompanyFolders.create(BASE);
    for (Path folder : new Path[] {BASE, LOG}) {
      try (Stream<Path> files = Files.walk(folder)) {
        for (Path file : files.filter(Files::isRegularFile).toList()) {
          Files.delete(file);
        }
      }
    }
  }

  private static String items(String company) {
    return "/v1/companies/" + company + "/items";
  }

  @Test
  void probesNeedNoTokenEverythingElseDoes() throws Exception {
    assertThat(get("/actuator/health/liveness", null).statusCode()).isEqualTo(200);
    assertThat(get("/actuator/health/readiness", null).statusCode()).isEqualTo(200);
    assertThat(get("/actuator/health", null).statusCode()).isEqualTo(401);
    assertThat(get("/v1", null).statusCode()).isEqualTo(401);
    assertThat(get("/v1/companies", "wrong").statusCode()).isEqualTo(401);
    assertThat(post(A, "invoice-in", "a.pdf", Samples.PDF, "k", null).statusCode()).isEqualTo(401);
  }

  @Test
  void placeReplayAndState() throws Exception {
    HttpResponse<String> created = post(A, "invoice-in", "a.pdf", Samples.PDF, "api-1", TOKEN);
    assertThat(created.statusCode()).isEqualTo(201);
    JsonNode item = JSON.readTree(created.body());
    assertThat(item.path("state").asString()).isEqualTo("waiting");
    assertThat(item.path("company").asString()).isEqualTo(A);
    assertThat(item.path("kind").asString()).isEqualTo("invoice-in");
    assertThat(item.has("request_digest")).isFalse();
    assertThat(Files.readAllBytes(BASE.resolve(A).resolve("Rechnungseingang/a.pdf")))
        .isEqualTo(Samples.PDF);

    HttpResponse<String> again = post(A, "invoice-in", "a.pdf", Samples.PDF, "api-1", TOKEN);
    assertThat(again.statusCode()).isEqualTo(200);
    assertThat(JSON.readTree(again.body()).path("id")).isEqualTo(item.path("id"));

    String id = item.path("id").asString();
    assertThat(JSON.readTree(get(items(A) + "/" + id, TOKEN).body()).path("state").asString())
        .isEqualTo("waiting");
    assertThat(get(items(B) + "/" + id, TOKEN).statusCode()).isEqualTo(404);
    assertThat(get(items(A) + "/" + "0".repeat(32), TOKEN).statusCode()).isEqualTo(404);
    assertThat(JSON.readTree(get(items(A), TOKEN).body()).path("items").size()).isPositive();
    assertThat(JSON.readTree(get(items(B), TOKEN).body()).path("items").toString())
        .doesNotContain(id);

    HttpResponse<String> conflict = post(A, "invoice-in", "b.pdf", Samples.PDF, "api-1", TOKEN);
    assertThat(conflict.statusCode()).isEqualTo(409);
  }

  @Test
  void refusesUnknownNotAllowedCompaniesAndKindsNotOffered() throws Exception {
    Object[][] cases = {
      {"4242-42", "invoice-in", 404, "unknown_company"},
      {"7777-7", "invoice-in", 404, "unknown_company"},
      {"Muster GmbH", "invoice-in", 404, "unknown_company"},
      {CompanyFolders.NOT_ALLOWED, "invoice-in", 403, "company_not_allowed"},
      {A, "credit-note-in", 404, "kind_not_offered"},
      {B, "bank-statement", 404, "kind_not_offered"},
      {A, "Rechnungseingang", 404, "kind_not_offered"},
    };
    int index = 0;
    for (Object[] c : cases) {
      HttpResponse<String> response =
          post((String) c[0], (String) c[1], "x.pdf", Samples.PDF, "company-" + index++, TOKEN);
      assertThat(response.statusCode()).as("%s %s", c[0], c[1]).isEqualTo((int) c[2]);
      assertThat(JSON.readTree(response.body()).path("error").asString()).isEqualTo(c[3]);
    }
    assertThat(get(items(CompanyFolders.NOT_ALLOWED), TOKEN).statusCode()).isEqualTo(403);
    assertThat(get(items("4242-42") + "/" + "0".repeat(32), TOKEN).statusCode()).isEqualTo(404);
    try (Stream<Path> files = Files.walk(BASE)) {
      assertThat(files.filter(Files::isRegularFile)).isEmpty();
    }
  }

  @Test
  void refusalsNeverReachTheFolder() throws Exception {
    Object[][] cases = {
      {"invoice-in", "../x.pdf", Samples.PDF, 400},
      {"invoice-in", "x.exe", Samples.PDF, 415},
      {"invoice-in", "x.pdf", Samples.PNG, 415},
      {"invoice-in", "x.zip", Samples.encrypted(Map.of("a.pdf", Samples.PDF)), 415},
      {"package", "x.pdf", Samples.PDF, 415},
      {"package", "x.zip", Samples.zip(Map.of("a.pdf", Samples.PDF)), 400},
    };
    int index = 0;
    for (Object[] c : cases) {
      HttpResponse<String> response =
          post(A, (String) c[0], (String) c[1], (byte[]) c[2], "refused-" + index++, TOKEN);
      assertThat(response.statusCode()).as("%s %s", c[0], c[1]).isEqualTo((int) c[3]);
    }
    assertThat(post(A, "invoice-in", "a.pdf", Samples.PDF, "", TOKEN).statusCode()).isEqualTo(400);
    try (Stream<Path> files = Files.walk(BASE)) {
      assertThat(files.filter(Files::isRegularFile)).isEmpty();
    }
  }

  @Test
  void anOversizedBodyIsRefusedByItsDeclaredLengthBeforeItIsSent() throws Exception {
    // The headers alone: the answer must come without the body ever being read.
    try (Socket socket = new Socket("127.0.0.1", port)) {
      socket.setSoTimeout(10_000);
      String request =
          "POST "
              + items(A)
              + "/invoice-in?filename=big.pdf HTTP/1.1\r\n"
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
        HttpRequest.newBuilder(
                URI.create(base() + items(A) + "/invoice-in?filename=form%20case.pdf"))
            .header("Authorization", "Bearer " + TOKEN)
            .header("Idempotency-Key", "form-1")
            .header("Content-Type", "application/x-www-form-urlencoded")
            .POST(HttpRequest.BodyPublishers.ofByteArray(Samples.PDF))
            .build();
    assertThat(client.send(request, HttpResponse.BodyHandlers.ofString()).statusCode())
        .isEqualTo(201);
    assertThat(Files.readAllBytes(BASE.resolve(A).resolve("Rechnungseingang/form case.pdf")))
        .isEqualTo(Samples.PDF);
  }

  @Test
  void aBrokenlyEncodedNameIsRefused() {
    assertThat(ItemController.filename(null)).isEmpty();
    assertThat(ItemController.filename("other=1")).isEmpty();
    org.assertj.core.api.Assertions.assertThatThrownBy(
            () -> ItemController.filename("filename=%zz"))
        .isInstanceOf(Refusal.class);
  }

  @Test
  void zipsAreUnpackedForDocumentKindsAndKeptAsAPackageInTheCompanyFolder() throws Exception {
    byte[] batch = Samples.zip(Map.of("c.pdf", Samples.PDF));
    assertThat(post(B, "credit-note-in", "batch.zip", batch, "zip-1", TOKEN).statusCode())
        .isEqualTo(201);
    assertThat(BASE.resolve(B).resolve("Gutschriftseingang/c.pdf")).exists();

    byte[] export = Samples.zip(Map.of("document.xml", Samples.XML, "d.pdf", Samples.PDF));
    assertThat(post(B, "package", "export.zip", export, "zip-2", TOKEN).statusCode())
        .isEqualTo(201);
    assertThat(Files.readAllBytes(BASE.resolve(B).resolve("ohne Belegtyp/export.zip")))
        .isEqualTo(export);
  }

  @Test
  void listsTheDiscoveredCompaniesWithTheirKindsAndWhetherTheyAreAllowed() throws Exception {
    JsonNode companies = JSON.readTree(get("/v1/companies", TOKEN).body()).path("companies");

    assertThat(companies.size()).isEqualTo(3);
    JsonNode a = companies.get(0);
    assertThat(a.path("company").asString()).isEqualTo(A);
    assertThat(a.path("allowed").asBoolean()).isTrue();
    assertThat(a.path("kinds").get(0).path("kind").asString()).isEqualTo("invoice-in");
    assertThat(a.path("kinds").get(0).path("folder").asString()).isEqualTo("Rechnungseingang");
    assertThat(a.path("kinds").get(0).path("mode").asString()).isEqualTo("folder");
    assertThat(a.path("site").asString()).isEqualTo("default");
    assertThat(a.path("kinds").get(1).path("kind").asString()).isEqualTo("bank-statement");
    assertThat(a.path("kinds").get(3).path("kind").asString()).isEqualTo("package");
    assertThat(a.path("kinds").get(3).path("folder").asString()).isEqualTo("ohne Belegtyp");
    assertThat(a.path("unknown_folders").toString()).isEqualTo("[\"Sonderordner\"]");
    assertThat(companies.get(1).path("company").asString()).isEqualTo(CompanyFolders.NOT_ALLOWED);
    assertThat(companies.get(1).path("allowed").asBoolean()).isFalse();

    JsonNode one = JSON.readTree(get("/v1/companies/0029098-55003", TOKEN).body());
    assertThat(one.path("company").asString()).isEqualTo(B);
    assertThat(one.path("kinds").get(1).path("kind").asString()).isEqualTo("credit-note-in");
    assertThat(get("/v1/companies/4242-42", TOKEN).statusCode()).isEqualTo(404);
    assertThat(get("/v1/companies/" + CompanyFolders.NOT_ALLOWED, TOKEN).statusCode())
        .isEqualTo(200);
  }

  @Test
  void healthShowsTheProgramTheSetupAndTheAllowedCompanies() throws Exception {
    HttpResponse<String> response = get("/actuator/health", TOKEN);
    JsonNode components = JSON.readTree(response.body()).path("components");
    JsonNode watcher = components.path("watcher");
    assertThat(watcher.path("status").asString()).isEqualTo("UP");
    JsonNode site = watcher.path("details").path("sites").path("default");
    assertThat(site.path("pids").get(0).asLong()).isEqualTo(42L);
    JsonNode session = site.path("session");
    assertThat(session.path("signedIn").asBoolean()).isTrue();
    assertThat(session.path("estimatedSessionEnd").asString()).isEqualTo("2027-01-29T12:00:00Z");
    assertThat(site.path("setup").path("state").asString()).isEqualTo("installed");
    JsonNode delivery = components.path("delivery").path("details");
    assertThat(delivery.path("modes").toString()).isEqualTo("[\"folder\"]");
    JsonNode companies = delivery.path("companies");
    JsonNode statement = companies.path(A).path("bank-statement");
    assertThat(statement.path("mode").asString()).isEqualTo("folder");
    assertThat(statement.path("site").asString()).isEqualTo("default");
    assertThat(statement.path("folder").asString()).isEqualTo("Kontoauszug");
    assertThat(companies.path(B).path("credit-note-in").path("folder").asString())
        .isEqualTo("Gutschriftseingang");
    assertThat(companies.has(CompanyFolders.NOT_ALLOWED)).isFalse();
    assertThat(delivery.path("missingCompanies").toString()).isEqualTo("[\"7777-7\"]");
    assertThat(delivery.path("conflictingCompanies").toString()).isEqualTo("[]");
  }

  @Test
  void describesTheConnectorItsInterfaceKindsAndAllowedCompaniesWithoutPaths() throws Exception {
    HttpResponse<String> response = get("/v1", TOKEN);

    assertThat(response.statusCode()).isEqualTo(200);
    JsonNode description = JSON.readTree(response.body());
    assertThat(description.path("name").asString()).isEqualTo("Kanzleibote Connector");
    assertThat(description.path("version").asString()).isNotBlank();
    assertThat(description.path("interface").asInt()).isEqualTo(1);
    assertThat(description.path("states").toString())
        .isEqualTo(
            "[\"not_placed\",\"not_sent\",\"failed\",\"interrupted\",\"placing\",\"waiting\","
                + "\"sending\",\"gone\",\"uploaded\",\"accepted\"]");
    assertThat(description.path("modes").toString()).isEqualTo("[\"folder\"]");
    assertThat(description.path("limits").has("max_mail_bytes")).isFalse();
    assertThat(description.path("limits").path("max_file_bytes").asInt()).isEqualTo(20971520);
    JsonNode kinds = description.path("kinds");
    assertThat(kinds.size()).isEqualTo(8);
    assertThat(kinds.get(0).path("kind").asString()).isEqualTo("invoice-in");
    assertThat(kinds.get(0).path("accepts").toString()).contains("\"pdf\"", "\"zip\"");
    assertThat(kinds.get(0).path("zip").asString()).isEqualTo("unpacked");
    assertThat(kinds.get(7).path("kind").asString()).isEqualTo("package");
    assertThat(kinds.get(7).path("accepts").toString()).isEqualTo("[\"zip\"]");
    JsonNode companies = description.path("companies");
    assertThat(companies.size()).isEqualTo(2);
    assertThat(companies.get(0).path("company").asString()).isEqualTo(A);
    assertThat(companies.get(0).path("kinds").toString())
        .isEqualTo(
            "[{\"kind\":\"invoice-in\",\"mode\":\"folder\"},{\"kind\":\"bank-statement\",\"mode\":"
                + "\"folder\"},{\"kind\":\"no-type\",\"mode\":\"folder\"},{\"kind\":\"package\","
                + "\"mode\":\"folder\"}]");
    assertThat(kinds.get(0).path("mail_accepts").toString())
        .isEqualTo("[\"pdf\",\"tif\",\"tiff\"]");
    assertThat(kinds.get(7).has("mail_accepts")).isFalse();
    assertThat(response.body())
        .doesNotContain("belege", "Rechnungseingang", CompanyFolders.NOT_ALLOWED, ROOT.toString());
  }

  @Test
  void aZipThatExpandsBeyondTheConfiguredLimitIsRefused() throws Exception {
    byte[] large = java.util.Arrays.copyOf(Samples.PDF, 700 * 1024);
    byte[] zip = Samples.zip(Map.of("a.pdf", large, "b.pdf", large));

    HttpResponse<String> answer = post(A, "invoice-in", "big.zip", zip, "bomb-1", TOKEN);

    assertThat(answer.statusCode()).isEqualTo(413);
    assertThat(answer.body()).contains("expands beyond");
  }

  @Test
  void everyAnswerHasTheShapeTheInterfaceDescribes() throws Exception {
    assertThat(OpenApiSchema.problems("Description", JSON.readTree(get("/v1", TOKEN).body())))
        .isEmpty();
    for (JsonNode company : JSON.readTree(get("/v1/companies", TOKEN).body()).path("companies")) {
      assertThat(OpenApiSchema.problems("Company", company)).isEmpty();
    }
    HttpResponse<String> created =
        post(A, "invoice-in", "shape.pdf", Samples.PDF, "shape-1", TOKEN);
    assertThat(OpenApiSchema.problems("Item", JSON.readTree(created.body()))).isEmpty();
    String id = JSON.readTree(created.body()).path("id").asString();
    assertThat(
            OpenApiSchema.problems("Item", JSON.readTree(get(items(A) + "/" + id, TOKEN).body())))
        .isEmpty();
    for (HttpResponse<String> refused :
        List.of(
            post("4242-42", "cash", "x.pdf", Samples.PDF, "shape-2", TOKEN),
            post(A, "credit-note-in", "x.pdf", Samples.PDF, "shape-3", TOKEN),
            post(A, "invoice-in", "x.exe", Samples.PDF, "shape-4", TOKEN),
            get("/v1", "wrong"),
            get("/v1/nowhere", TOKEN),
            client.send(
                HttpRequest.newBuilder(URI.create(base() + "/v1/companies"))
                    .header("Authorization", "Bearer " + TOKEN)
                    .DELETE()
                    .build(),
                HttpResponse.BodyHandlers.ofString()))) {
      assertThat(OpenApiSchema.problems("Refusal", JSON.readTree(refused.body())))
          .as(refused.body())
          .isEmpty();
    }
    assertThat(JSON.readTree(get("/v1/nowhere", TOKEN).body()).path("error").asString())
        .isEqualTo("not_found");
  }

  @Test
  void anItemTheProgramRefusedShowsTheReasonAndTheCode() throws Exception {
    HttpResponse<String> created =
        post(A, "invoice-in", "refused.pdf", Samples.PDF, "log-1", TOKEN);
    String id = JSON.readTree(created.body()).path("id").asString();
    String later =
        OffsetDateTime.now(ZoneOffset.UTC)
            .plusMinutes(1)
            .truncatedTo(ChronoUnit.SECONDS)
            .toInstant()
            .toString();
    Files.writeString(
        LOG.resolve("final20261230.log"), ResultLines.refused(later, A, "refused.pdf") + "\n");

    JsonNode item = JSON.readTree(get(items(A) + "/" + id, TOKEN).body());

    assertThat(item.path("state").asString()).isEqualTo("failed");
    assertThat(OpenApiSchema.problems("Item", item)).isEmpty();
    assertThat(item.path("files").get(0).path("removed_from_folder").asBoolean()).isTrue();
    assertThat(item.path("files").get(0).path("reason").asString()).isEqualTo(ResultLines.REASON);
    assertThat(item.path("files").get(0).path("code").asString()).isEqualTo(ResultLines.CODE);
  }

  private HttpResponse<String> get(String path, String token) throws Exception {
    HttpRequest.Builder request =
        HttpRequest.newBuilder(URI.create(base() + path.replace(" ", "%20")));
    if (token != null) {
      request.header("Authorization", "Bearer " + token);
    }
    return client.send(request.build(), HttpResponse.BodyHandlers.ofString());
  }

  private HttpResponse<String> post(
      String company, String kind, String name, byte[] body, String key, String token)
      throws Exception {
    HttpRequest.Builder request =
        HttpRequest.newBuilder(
                URI.create(
                    base()
                        + items(company.replace(" ", "%20"))
                        + "/"
                        + kind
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
