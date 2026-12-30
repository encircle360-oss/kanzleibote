package com.encircle360.oss.kanzleibote.web;

import static org.assertj.core.api.Assertions.assertThat;

import com.encircle360.oss.kanzleibote.mail.MailDelivery;
import com.encircle360.oss.kanzleibote.mail.Outbox;
import com.encircle360.oss.kanzleibote.testing.FakeSmtp;
import com.encircle360.oss.kanzleibote.testing.Samples;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * The connector in mail mode alone: no desktop, no status folder, no watched folder, no shared PID
 * namespace; two companies of different advisers send by mail to a fake SMTP server.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class MailApiTest {

  private static final String TOKEN = "m".repeat(40);
  private static final String A = "1001-1";
  private static final String B = "29098-55003";
  private static final JsonMapper JSON = JsonMapper.builder().build();
  private static final FakeSmtp SMTP;
  private static final Path RECORDS;

  static {
    try {
      SMTP = new FakeSmtp();
      RECORDS = Files.createTempDirectory("kanzleibote-mail");
    } catch (IOException e) {
      throw new ExceptionInInitializerError(e);
    }
  }

  @DynamicPropertySource
  static void properties(DynamicPropertyRegistry registry) {
    registry.add("kanzleibote.api-token", () -> TOKEN);
    registry.add("kanzleibote.root", RECORDS::toString);
    registry.add("kanzleibote.records", () -> RECORDS.resolve("records").toString());
    registry.add("kanzleibote.companies.allowed", () -> A + "," + B);
    registry.add("kanzleibote.modes.folder.enabled", () -> "false");
    registry.add("kanzleibote.modes.mail.enabled", () -> "true");
    registry.add("kanzleibote.modes.mail.smtp.host", () -> "127.0.0.1");
    registry.add("kanzleibote.modes.mail.smtp.port", SMTP::port);
    registry.add("kanzleibote.modes.mail.smtp.tls", () -> "none");
    registry.add("kanzleibote.modes.mail.smtp.allow-plain", () -> "true");
    registry.add("kanzleibote.modes.mail.smtp.from", () -> "connector@example.invalid");
    registry.add("kanzleibote.modes.mail.poll-interval", () -> "1h");
    registry.add(
        "kanzleibote.modes.mail.companies.1001-1.kinds.invoice-in",
        () -> "invoices-a@upload.invalid");
    registry.add(
        "kanzleibote.modes.mail.companies.29098-55003.kinds.invoice-in",
        () -> "invoices-b@upload.invalid");
  }

  @AfterAll
  static void stop() throws IOException {
    SMTP.close();
  }

  @Value("${local.server.port}")
  int port;

  @Autowired MailDelivery mail;

  private Outbox outbox() {
    return mail.outbox().orElseThrow();
  }

  private final HttpClient client = HttpClient.newHttpClient();

  @Test
  void isHealthyWithoutDesktopAndNamesTheModeOfEachCompanyAndKind() throws Exception {
    JsonNode health = JSON.readTree(get("/actuator/health").body());

    assertThat(health.path("status").asString()).isEqualTo("UP");
    assertThat(health.path("components").path("watcher").path("details").toString())
        .isEqualTo("{\"folder\":\"off\"}");
    JsonNode delivery = health.path("components").path("delivery").path("details");
    assertThat(delivery.path("modes").toString()).isEqualTo("[\"mail\"]");
    assertThat(delivery.path("companies").path(B).path("invoice-in").toString())
        .isEqualTo("{\"mode\":\"mail\"}");
    assertThat(health.toString()).doesNotContain("upload.invalid");
  }

  @Test
  void describesTheMailModeAndItsLimitsWithoutAddresses() throws Exception {
    JsonNode description = JSON.readTree(get("/v1").body());

    assertThat(description.path("modes").toString()).isEqualTo("[\"mail\"]");
    assertThat(description.path("limits").path("max_mail_bytes").asLong()).isEqualTo(20971520L);
    assertThat(description.path("limits").path("max_mail_attachments").asInt()).isEqualTo(10);
    assertThat(description.path("companies").get(0).path("kinds").toString())
        .isEqualTo("[{\"kind\":\"invoice-in\",\"mode\":\"mail\"}]");
    JsonNode company = JSON.readTree(get("/v1/companies/" + A).body());
    assertThat(company.path("site").isNull()).isTrue();
    assertThat(company.path("kinds").get(0).has("folder")).isFalse();
    assertThat(get("/v1/companies").body()).doesNotContain("upload.invalid");
    assertThat(OpenApiSchema.problems("Description", description)).isEmpty();
    assertThat(OpenApiSchema.problems("Company", company)).isEmpty();
  }

  @Test
  void mailsADocumentOnceAndReportsWhatTheServerSaid() throws Exception {
    int before = SMTP.accepted().size();
    HttpResponse<String> created = post(A, "invoice-in", "ER-2026-0041.pdf", Samples.PDF, "mail-1");
    assertThat(created.statusCode()).isEqualTo(201);
    JsonNode item = JSON.readTree(created.body());
    assertThat(item.path("mode").asString()).isEqualTo("mail");
    assertThat(item.path("state").asString()).isEqualTo("sending");
    assertThat(OpenApiSchema.problems("Item", item)).isEmpty();
    String id = item.path("id").asString();

    outbox().process();
    JsonNode sent = JSON.readTree(get("/v1/companies/" + A + "/items/" + id).body());
    assertThat(sent.path("state").asString()).isEqualTo("accepted");
    assertThat(sent.path("files").get(0).has("attempt_started_at")).isFalse();
    assertThat(OpenApiSchema.problems("Item", sent)).isEmpty();

    assertThat(post(A, "invoice-in", "ER-2026-0041.pdf", Samples.PDF, "mail-1").statusCode())
        .isEqualTo(200);
    outbox().process();
    assertThat(SMTP.accepted()).hasSize(before + 1);
    assertThat(get("/v1/companies/" + B + "/items/" + id).statusCode()).isEqualTo(404);
  }

  @Test
  void theSameKeyAndContentForTwoCompaniesAreTwoItemsAndTwoMails() throws Exception {
    int before = SMTP.accepted().size();
    String a =
        JSON.readTree(post(A, "invoice-in", "same.pdf", Samples.PDF, "same").body())
            .path("id")
            .asString();
    String b =
        JSON.readTree(post(B, "invoice-in", "same.pdf", Samples.PDF, "same").body())
            .path("id")
            .asString();

    outbox().process();

    assertThat(a).isNotEqualTo(b);
    assertThat(SMTP.accepted()).hasSize(before + 2);
    assertThat(JSON.readTree(get("/v1/companies/" + B + "/items").body()).toString())
        .contains(b)
        .doesNotContain(a);
  }

  @Test
  void aRefusalShowsTheServersCodeAndText() throws Exception {
    SMTP.reply("554 5.6.0 message refused");
    String id =
        JSON.readTree(post(B, "invoice-in", "refused.pdf", Samples.PDF, "refused-1").body())
            .path("id")
            .asString();

    outbox().process();

    JsonNode refused = JSON.readTree(get("/v1/companies/" + B + "/items/" + id).body());
    assertThat(OpenApiSchema.problems("Item", refused)).isEmpty();
    JsonNode file = refused.path("files").get(0);
    assertThat(file.path("state").asString()).isEqualTo("failed");
    assertThat(file.path("reply_code").asInt()).isEqualTo(554);
    assertThat(file.path("reply").asString()).isEqualTo("554 5.6.0 message refused");
  }

  @Test
  void refusesWhatTheStoreDoesNotReadByMailAndKindsWithoutAnAddress() throws Exception {
    HttpResponse<String> xml = post(A, "invoice-in", "a.xml", Samples.XML, "xml-1");
    assertThat(xml.statusCode()).isEqualTo(415);
    assertThat(JSON.readTree(xml.body()).path("error").asString())
        .isEqualTo("unsupported_type_for_mail");
    HttpResponse<String> pack =
        post(
            A,
            "package",
            "p.zip",
            Samples.zip(java.util.Map.of("document.xml", Samples.XML)),
            "p-1");
    assertThat(pack.statusCode()).isEqualTo(404);
    assertThat(JSON.readTree(pack.body()).path("error").asString()).isEqualTo("kind_not_offered");
    assertThat(post(A, "cash", "a.pdf", Samples.PDF, "c-1").statusCode()).isEqualTo(404);
  }

  private HttpResponse<String> get(String path) throws Exception {
    return client.send(
        HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
            .header("Authorization", "Bearer " + TOKEN)
            .build(),
        HttpResponse.BodyHandlers.ofString());
  }

  private HttpResponse<String> post(
      String company, String kind, String name, byte[] body, String key) throws Exception {
    return client.send(
        HttpRequest.newBuilder(
                URI.create(
                    "http://127.0.0.1:"
                        + port
                        + "/v1/companies/"
                        + company
                        + "/items/"
                        + kind
                        + "?filename="
                        + name))
            .header("Authorization", "Bearer " + TOKEN)
            .header("Idempotency-Key", key)
            .POST(HttpRequest.BodyPublishers.ofByteArray(body))
            .build(),
        HttpResponse.BodyHandlers.ofString());
  }
}
