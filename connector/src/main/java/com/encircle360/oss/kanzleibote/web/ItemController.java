package com.encircle360.oss.kanzleibote.web;

import com.encircle360.oss.kanzleibote.check.Document;
import com.encircle360.oss.kanzleibote.check.DocumentCheck;
import com.encircle360.oss.kanzleibote.check.Limits;
import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.store.ItemStore;
import com.encircle360.oss.kanzleibote.store.Placed;
import com.encircle360.oss.kanzleibote.store.Target;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.io.InputStream;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.regex.Pattern;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.node.JsonNodeFactory;
import tools.jackson.databind.node.ObjectNode;

/**
 * One file or ZIP per request, raw in the body:
 *
 * <pre>
 * POST /v1/items/{target}?filename=NAME   Idempotency-Key: KEY   body: the file
 * GET  /v1/items/{id}                     state of one item
 * GET  /v1/items                          the 100 most recent items
 * </pre>
 */
@RestController
public class ItemController {

  private static final Pattern IDEMPOTENCY_KEY = Pattern.compile("^[A-Za-z0-9._:-]{1,128}$");

  private final ItemStore store;

  public ItemController(ItemStore store) {
    this.store = store;
  }

  @PostMapping("/v1/items/{target}")
  public ResponseEntity<ObjectNode> place(
      @PathVariable String target,
      @RequestHeader(name = "Idempotency-Key", defaultValue = "") String key,
      HttpServletRequest request)
      throws IOException {
    Target resolved =
        Target.ofKey(target)
            .orElseThrow(() ->
                new Refusal(
                    404,
                    "unknown_target",
                    "target must be one of invoice-in, invoice-out, cash, other, xml"));
    if (!IDEMPOTENCY_KEY.matcher(key).matches()) {
      throw new Refusal(
          400,
          "idempotency_key_required",
          "Idempotency-Key header (1-128 of A-Z a-z 0-9 . _ : -) is required");
    }
    String filename = filename(request.getQueryString());
    byte[] body = body(request);
    List<Document> documents = DocumentCheck.documents(resolved, filename, body);
    Placed placed = store.place(key, resolved, documents, digest(target, filename, body));
    return ResponseEntity.status(placed.created() ? 201 : 200).body(visible(placed.item()));
  }

  @GetMapping("/v1/items/{id}")
  public ObjectNode item(@PathVariable String id) {
    return store
        .get(id)
        .map(ItemController::visible)
        .orElseThrow(() -> new Refusal(404, "not_found", "no such item"));
  }

  @GetMapping("/v1/items")
  public ObjectNode items() {
    ObjectNode result = JsonNodeFactory.instance.objectNode();
    var items = result.putArray("items");
    store.list(100).forEach(item -> items.add(visible(item)));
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
  private static byte[] body(HttpServletRequest request) throws IOException {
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

  private static ObjectNode visible(ObjectNode item) {
    ObjectNode copy = item.deepCopy();
    copy.remove("request_digest");
    return copy;
  }

  static String digest(String target, String filename, byte[] body) {
    try {
      MessageDigest outer = MessageDigest.getInstance("SHA-256");
      outer.update((target + "\0" + filename + "\0").getBytes(StandardCharsets.UTF_8));
      outer.update(MessageDigest.getInstance("SHA-256").digest(body));
      return HexFormat.of().formatHex(outer.digest());
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException(e);
    }
  }
}
