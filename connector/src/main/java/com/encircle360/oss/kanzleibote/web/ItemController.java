package com.encircle360.oss.kanzleibote.web;

import com.encircle360.oss.kanzleibote.check.Document;
import com.encircle360.oss.kanzleibote.check.DocumentCheck;
import com.encircle360.oss.kanzleibote.check.Limits;
import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.config.KanzleiboteProperties;
import com.encircle360.oss.kanzleibote.delivery.CompanyView;
import com.encircle360.oss.kanzleibote.delivery.Offer;
import com.encircle360.oss.kanzleibote.delivery.Route;
import com.encircle360.oss.kanzleibote.delivery.Routing;
import com.encircle360.oss.kanzleibote.result.ClientNumber;
import com.encircle360.oss.kanzleibote.store.Digests;
import com.encircle360.oss.kanzleibote.store.FileState;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import com.encircle360.oss.kanzleibote.store.Placed;
import com.encircle360.oss.kanzleibote.watcher.LinkCheck;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.io.InputStream;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.List;
import java.util.regex.Pattern;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.info.BuildProperties;
import org.springframework.http.ResponseEntity;
import org.springframework.util.unit.DataSize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.node.JsonNodeFactory;
import tools.jackson.databind.node.ObjectNode;

/**
 * The interface, version 1, the same for every mode. Every call names the company as {@code
 * adviser-client}; configuration alone decides the mode. Files go raw in the body, one file or ZIP
 * per request:
 *
 * <pre>
 * GET  /v1                                              what the connector is and offers
 * GET  /v1/companies                                    the companies known, allowed or not
 * GET  /v1/companies/{company}                          one company with its kinds and modes
 * POST /v1/companies/{company}/items/{kind}?filename=N  Idempotency-Key: KEY   body: the file
 * GET  /v1/companies/{company}/items/{id}               state of one item
 * GET  /v1/companies/{company}/items                    the 100 most recent items of the company
 * </pre>
 */
@RestController
public class ItemController {

  private static final Pattern IDEMPOTENCY_KEY = Pattern.compile("^[A-Za-z0-9._:-]{1,128}$");

  /** The number of this interface; it changes only with an incompatible change. */
  static final int INTERFACE = 1;

  private final ItemStore store;
  private final Routing routing;
  private final KanzleiboteProperties.Mail mail;
  private final BuildProperties build;
  private final long maxExpanded;
  private final LinkCheck links;

  public ItemController(
      ItemStore store,
      Routing routing,
      KanzleiboteProperties properties,
      BuildProperties build,
      LinkCheck links,
      @Value("${kanzleibote.limits.max-expanded-bytes:200MB}") DataSize maxExpanded) {
    this.store = store;
    this.routing = routing;
    this.mail = properties.modes().mail();
    this.build = build;
    this.links = links;
    this.maxExpanded = maxExpanded.toBytes();
  }

  /**
   * What the connector is, the number of its interface, the states of an item, its limits, the
   * enabled modes, every kind with what it takes per mode, and the allowed companies with their
   * kinds and modes. It names no folder and no address.
   */
  @GetMapping("/v1")
  public ObjectNode describe() {
    ObjectNode result = JsonNodeFactory.instance.objectNode();
    result.put("name", "Kanzleibote Connector");
    result.put("version", build.getVersion());
    result.put("interface", INTERFACE);
    var modes = result.putArray("modes");
    routing.modes().forEach(mode -> modes.add(mode.json()));
    var states = result.putArray("states");
    Arrays.stream(FileState.values()).forEach(state -> states.add(state.json()));
    ObjectNode limits =
        result
            .putObject("limits")
            .put("max_file_bytes", Limits.MAX_FILE_BYTES)
            .put("max_zip_entries", Limits.MAX_ZIP_ENTRIES)
            .put("max_filename_length", Limits.MAX_FILENAME_LENGTH);
    if (mail.enabled()) {
      limits
          .put("max_mail_bytes", mail.limits().maxBytes().toBytes())
          .put("max_mail_attachments", mail.limits().maxAttachments());
    }
    var kinds = result.putArray("kinds");
    for (Kind kind : Kind.values()) {
      ObjectNode entry = kinds.addObject();
      entry.put("kind", kind.key());
      var accepts = entry.putArray("accepts");
      kind.accepts().forEach(accepts::add);
      entry.put("zip", kind.zip());
      if (kind != Kind.PACKAGE) {
        var mailAccepts = entry.putArray("mail_accepts");
        MailCheck.ACCEPTED.forEach(mailAccepts::add);
      }
    }
    var allowed = result.putArray("companies");
    for (CompanyView company : routing.companies().values()) {
      if (company.allowed()) {
        ObjectNode entry = allowed.addObject();
        entry.put("company", company.company());
        entry.put("folders_usable", links.problems(company.company()).isEmpty());
        var offered = entry.putArray("kinds");
        company
            .offers()
            .forEach(offer ->
                offered
                    .addObject()
                    .put("kind", offer.kind().key())
                    .put("mode", offer.mode().json()));
      }
    }
    return result;
  }

  @GetMapping("/v1/companies")
  public ObjectNode companies() {
    ObjectNode result = JsonNodeFactory.instance.objectNode();
    var list = result.putArray("companies");
    routing.companies().values().forEach(company -> list.add(company(company)));
    return result;
  }

  @GetMapping("/v1/companies/{company}")
  public ObjectNode company(@PathVariable String company) {
    CompanyView found =
        ClientNumber.normalise(company).map(key -> routing.companies().get(key)).orElse(null);
    if (found == null) {
      throw new Refusal(404, "unknown_company", "no company " + company);
    }
    return company(found);
  }

  private ObjectNode company(CompanyView company) {
    ObjectNode entry = JsonNodeFactory.instance.objectNode();
    entry.put("company", company.company());
    entry.put("allowed", company.allowed());
    entry.put("site", company.site());
    var unusable = entry.putObject("unusable_folders");
    links.problems(company.company()).forEach(unusable::put);
    var kinds = entry.putArray("kinds");
    for (Offer offer : company.offers()) {
      ObjectNode kind =
          kinds.addObject().put("kind", offer.kind().key()).put("mode", offer.mode().json());
      if (offer.folder() != null) {
        kind.put("folder", offer.folder());
      }
    }
    var unknown = entry.putArray("unknown_folders");
    company.unknownFolders().forEach(unknown::add);
    return entry;
  }

  @PostMapping("/v1/companies/{company}/items/{kind}")
  public ResponseEntity<ObjectNode> place(
      @PathVariable String company,
      @PathVariable String kind,
      @RequestHeader(name = "Idempotency-Key", defaultValue = "") String key,
      HttpServletRequest request)
      throws IOException {
    Route route = routing.route(company, kind);
    if (!IDEMPOTENCY_KEY.matcher(key).matches()) {
      throw new Refusal(
          400,
          "idempotency_key_required",
          "Idempotency-Key header (1-128 of A-Z a-z 0-9 . _ : -) is required");
    }
    String filename = filename(request.getQueryString());
    byte[] body = body(request);
    List<Document> documents = DocumentCheck.documents(route.kind(), filename, body, maxExpanded);
    String digest = digest(route.company(), route.kind().key(), filename, body);
    Placed placed =
        switch (route) {
          case Route.Folder folder ->
              store.place(key, folder, documents, digest, () -> refuseUnusable(folder));
          case Route.Mail mailRoute -> {
            MailCheck.check(documents, mail.limits().maxBytes().toBytes());
            yield store.queueMail(key, mailRoute, documents, digest);
          }
        };
    return ResponseEntity.status(placed.created() ? 201 : 200).body(visible(placed.item()));
  }

  @GetMapping("/v1/companies/{company}/items/{id}")
  public ObjectNode item(@PathVariable String company, @PathVariable String id) {
    return store
        .get(routing.allowedCompany(company), id)
        .map(ItemController::visible)
        .orElseThrow(() -> new Refusal(404, "not_found", "no such item"));
  }

  @GetMapping("/v1/companies/{company}/items")
  public ObjectNode items(@PathVariable String company) {
    String key = routing.allowedCompany(company);
    ObjectNode result = JsonNodeFactory.instance.objectNode();
    var items = result.putArray("items");
    store.list(key, 100).forEach(item -> items.add(visible(item)));
    return result;
  }

  /**
   * The file name from the query string. Read by hand: asking the servlet for a parameter would
   * make it parse a body sent as a form, which a document is not.
   */
  static String filename(String query) {
    if (query == null) {
      return "";
    }
    for (String pair : query.split("&")) {
      int equals = pair.indexOf('=');
      if (equals > 0 && pair.substring(0, equals).equals("filename")) {
        try {
          return URLDecoder.decode(pair.substring(equals + 1), StandardCharsets.UTF_8);
        } catch (IllegalArgumentException e) {
          throw new Refusal(400, "bad_filename", "file name is not URL-encoded correctly", e);
        }
      }
    }
    return "";
  }

  /** Reads the body within the limit; the length must be declared, chunked bodies are refused. */
  static byte[] body(HttpServletRequest request) throws IOException {
    long length = request.getContentLengthLong();
    if (length < 0) {
      throw new Refusal(411, "length_required", "send the body with Content-Length");
    }
    if (length > Limits.MAX_FILE_BYTES) {
      throw new Refusal(413, "too_large", "file exceeds 20 MB");
    }
    if (length == 0) {
      throw new Refusal(400, "empty", "body is empty");
    }
    try (InputStream in = request.getInputStream()) {
      byte[] body = in.readNBytes((int) length);
      if (body.length != length) {
        throw new Refusal(400, "incomplete_body", "body shorter than Content-Length");
      }
      return body;
    }
  }

  /**
   * Refuses a new item for a folder no file can be linked into: the folder itself, or the staging
   * folder of its site, failed the link check.
   */
  private void refuseUnusable(Route.Folder route) {
    String folder = route.folder().getFileName().toString();
    for (var problem : links.problems(route.company()).entrySet()) {
      if (problem.getKey().equals(folder) || problem.getKey().startsWith(LinkCheck.STAGING)) {
        throw new Refusal(
            503,
            "folder_not_usable",
            "no file can be linked into the folder "
                + folder
                + ": "
                + problem.getKey()
                + " "
                + problem.getValue());
      }
    }
  }

  private static ObjectNode visible(ObjectNode item) {
    ObjectNode copy = item.deepCopy();
    copy.remove(List.of("request_digest", "key_digest"));
    for (var file : copy.withArray("files")) {
      ((ObjectNode) file).remove(List.of("attempt_started_at", "until", "follows_earlier"));
    }
    return copy;
  }

  static String digest(String company, String kind, String filename, byte[] body) {
    MessageDigest outer = Digests.sha256();
    outer.update((company + "\0" + kind + "\0" + filename + "\0").getBytes(StandardCharsets.UTF_8));
    outer.update(Digests.sha256(body));
    return HexFormat.of().formatHex(outer.digest());
  }
}
