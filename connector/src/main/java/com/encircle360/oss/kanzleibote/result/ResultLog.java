package com.encircle360.oss.kanzleibote.result;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.Charset;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.DateTimeException;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Reads the upload program's result log: the files {@code final<yyyymmdd>.log} that the desktop
 * copies into the status volume. The program writes three logs a day, {@code final}, {@code state}
 * and {@code details}; only the final log carries results, the other two are not read. The vendor
 * does not document the format; observed lines look like this, in the desktop's local time:
 *
 * <pre>
 * 30.12.26 13:02:12.525 INF mandant=1001-1 category=other_documents documentName=Sonstige file=a.pdf state=FileDeletedOrMoved
 * … mandant=&lt;adviser&gt;-&lt;client&gt; … file=&lt;name&gt; state=JobCreationFailed details=&lt;reason&gt; @@#&lt;code&gt;
 * … mandant=&lt;adviser&gt;-&lt;client&gt; … file=&lt;name&gt; state=JobProtocolEntriesSuccess
 * </pre>
 *
 * <p>The parser is tolerant. A line counts when it starts with a timestamp it can read and carries
 * {@code mandant=}, {@code file=} and one of the three states; every other line is skipped. Tokens
 * are {@code key=value} pairs in any order, each value running to the next {@code key=}; {@code
 * details=} runs to {@code @@#} (or to the end of the line), and the code is the word after
 * {@code @@#}. A file name may carry a Windows or Unix folder, of which only the last part counts.
 * The files are read as UTF-16 when they start with its byte order mark, as UTF-8 when they are
 * valid UTF-8, and as Windows-1252 otherwise.
 */
public final class ResultLog {

  private static final Pattern ISO =
      Pattern.compile(
          "^\\[?(\\d{4})-(\\d{2})-(\\d{2})[T ](\\d{2}):(\\d{2}):(\\d{2})(?:[.,](\\d{1,9}))?"
              + "(Z|[+-]\\d{2}:?\\d{2})?");
  private static final Pattern GERMAN =
      Pattern.compile(
          "^\\[?(\\d{2})\\.(\\d{2})\\.(\\d{4}|\\d{2}) (\\d{2}):(\\d{2}):(\\d{2})(?:[.,](\\d{1,9}))?");
  private static final Pattern KEY =
      Pattern.compile("(?<!\\S)(mandant|category|documentName|file|state|details)=");
  private static final String DETAILS = "details=";
  private static final String CODE_MARK = "@@#";

  private final Path directory;
  private final ZoneId zone;

  /**
   * @param directory the folder of the log files; null when none is configured
   * @param zone the time zone of timestamps that name none
   */
  public ResultLog(Path directory, ZoneId zone) {
    this.directory = directory;
    this.zone = zone;
  }

  /** Every entry of every log file, the files in the order of their last change. */
  public Results read() {
    List<ResultEntry> entries = new ArrayList<>();
    for (Path file : files()) {
      byte[] content;
      try {
        content = Files.readAllBytes(file);
      } catch (IOException e) {
        continue;
      }
      decode(content).lines().forEach(line -> parse(line, zone).ifPresent(entries::add));
    }
    return new Results(entries);
  }

  private List<Path> files() {
    List<Path> files = new ArrayList<>();
    if (directory == null || !Files.isDirectory(directory)) {
      return files;
    }
    try (DirectoryStream<Path> logs = Files.newDirectoryStream(directory, "final*.log")) {
      logs.forEach(files::add);
    } catch (IOException e) {
      return files;
    }
    Map<Path, Long> modified = new HashMap<>();
    for (Path file : files) {
      modified.put(file, file.toFile().lastModified());
    }
    files.sort(Comparator.comparing((Path p) -> modified.get(p)).thenComparing(Path::toString));
    return files;
  }

  /**
   * The complete lines of a log file: a last line without its line break is still being written and
   * is left for the next read, so that it is never cut inside a character.
   */
  static String decode(byte[] content) {
    if (startsWith(content, 0xff, 0xfe)) {
      return completeLines(new String(content, 2, content.length - 2, StandardCharsets.UTF_16LE));
    }
    if (startsWith(content, 0xfe, 0xff)) {
      return completeLines(new String(content, 2, content.length - 2, StandardCharsets.UTF_16BE));
    }
    int start = startsWith(content, 0xef, 0xbb, 0xbf) ? 3 : 0;
    int end = start;
    for (int i = content.length - 1; i >= start; i--) {
      if (content[i] == '\n') {
        end = i + 1;
        break;
      }
    }
    ByteBuffer bytes = ByteBuffer.wrap(content, start, end - start);
    try {
      return StandardCharsets.UTF_8
          .newDecoder()
          .onMalformedInput(CodingErrorAction.REPORT)
          .onUnmappableCharacter(CodingErrorAction.REPORT)
          .decode(bytes)
          .toString();
    } catch (CharacterCodingException e) {
      return new String(content, start, end - start, Charset.forName("windows-1252"));
    }
  }

  private static String completeLines(String text) {
    return text.substring(0, text.lastIndexOf('\n') + 1);
  }

  private static boolean startsWith(byte[] content, int... prefix) {
    if (content.length < prefix.length) {
      return false;
    }
    for (int i = 0; i < prefix.length; i++) {
      if ((content[i] & 0xff) != prefix[i]) {
        return false;
      }
    }
    return true;
  }

  /** The entry of one line, or empty when the line is no complete entry. */
  static Optional<ResultEntry> parse(String line, ZoneId zone) {
    Optional<Instant> time = time(line, zone);
    if (time.isEmpty()) {
      return Optional.empty();
    }
    String rest = line;
    String reason = null;
    String code = null;
    int details = detailsStart(line);
    if (details >= 0) {
      int mark = line.indexOf(CODE_MARK, details);
      int end = mark < 0 ? line.length() : mark;
      reason = blankToNull(line.substring(details + DETAILS.length(), end));
      String after = "";
      if (mark >= 0) {
        String tail = line.substring(mark + CODE_MARK.length());
        int space = indexOfWhitespace(tail);
        code = blankToNull(tail.substring(0, space));
        after = tail.substring(space);
      }
      rest = line.substring(0, details) + " " + after;
    }
    Map<String, String> tokens = tokens(rest);
    Optional<String> client = ClientNumber.normalise(firstWord(tokens.get("mandant")));
    Optional<String> file = Optional.ofNullable(tokens.get("file")).map(ResultLog::fileName);
    // A state and a client are single words; anything the program writes after them, such as text
    // after the code of a refusal, does not drop the line.
    Optional<Outcome> outcome =
        Optional.ofNullable(firstWord(tokens.get("state"))).flatMap(Outcome::ofLogged);
    if (client.isEmpty() || file.isEmpty() || outcome.isEmpty()) {
      return Optional.empty();
    }
    return Optional.of(
        new ResultEntry(
            time.get(),
            client.get(),
            file.get(),
            blankToNull(tokens.getOrDefault("documentName", "")),
            outcome.get(),
            reason,
            code));
  }

  private static int detailsStart(String line) {
    Matcher keys = KEY.matcher(line);
    while (keys.find()) {
      if (keys.group(1).equals("details")) {
        return keys.start();
      }
    }
    return -1;
  }

  private static Map<String, String> tokens(String text) {
    Map<String, String> tokens = new HashMap<>();
    Matcher keys = KEY.matcher(text);
    List<int[]> found = new ArrayList<>();
    while (keys.find()) {
      found.add(new int[] {keys.start(1), keys.end()});
    }
    for (int i = 0; i < found.size(); i++) {
      int end = i + 1 < found.size() ? found.get(i + 1)[0] : text.length();
      String key = text.substring(found.get(i)[0], found.get(i)[1] - 1);
      tokens.putIfAbsent(key, text.substring(found.get(i)[1], end).strip());
    }
    return tokens;
  }

  private static String firstWord(String value) {
    return value == null ? null : value.split("\\s+", 2)[0];
  }

  private static String fileName(String value) {
    String name = value.substring(Math.max(value.lastIndexOf('\\'), value.lastIndexOf('/')) + 1);
    return name.isEmpty() ? null : name;
  }

  private static int indexOfWhitespace(String text) {
    for (int i = 0; i < text.length(); i++) {
      if (Character.isWhitespace(text.charAt(i))) {
        return i;
      }
    }
    return text.length();
  }

  private static String blankToNull(String text) {
    String stripped = text.strip();
    return stripped.isEmpty() ? null : stripped;
  }

  private static Optional<Instant> time(String line, ZoneId zone) {
    try {
      Matcher iso = ISO.matcher(line);
      if (iso.find()) {
        LocalDateTime local = local(iso.group(1), iso.group(2), iso.group(3), iso, 4);
        String offset = iso.group(8);
        return Optional.of(
            offset == null ? local.atZone(zone).toInstant() : local.toInstant(offset(offset)));
      }
      Matcher german = GERMAN.matcher(line);
      if (german.find()) {
        return Optional.of(
            local(fullYear(german.group(3)), german.group(2), german.group(1), german, 4)
                .atZone(zone)
                .toInstant());
      }
    } catch (DateTimeException e) {
      return Optional.empty();
    }
    return Optional.empty();
  }

  /** A two-digit year as the program writes it, in this century. */
  private static String fullYear(String year) {
    return year.length() == 2 ? "20" + year : year;
  }

  private static LocalDateTime local(
      String year, String month, String day, Matcher matcher, int firstTimeGroup) {
    String fraction = matcher.group(firstTimeGroup + 3);
    int nanos = fraction == null ? 0 : Integer.parseInt((fraction + "00000000").substring(0, 9));
    return LocalDateTime.of(
        LocalDate.of(Integer.parseInt(year), Integer.parseInt(month), Integer.parseInt(day)),
        LocalTime.of(
            Integer.parseInt(matcher.group(firstTimeGroup)),
            Integer.parseInt(matcher.group(firstTimeGroup + 1)),
            Integer.parseInt(matcher.group(firstTimeGroup + 2)),
            nanos));
  }

  private static ZoneOffset offset(String text) {
    return text.equals("Z")
        ? ZoneOffset.UTC
        : ZoneOffset.of(text.length() == 5 ? text.substring(0, 3) + ":" + text.substring(3) : text);
  }
}
