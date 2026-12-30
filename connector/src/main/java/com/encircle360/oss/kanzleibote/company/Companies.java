package com.encircle360.oss.kanzleibote.company;

import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.result.ClientNumber;
import java.io.IOException;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.SortedMap;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.regex.Pattern;

/**
 * The companies of the upload program's folder tree and the ones the connector may use.
 *
 * <p>With the naming scheme "adviser number - client number" the program lays out {@code
 * <base>/<adviser>-<client>/<document type>}. Only folders named exactly so are companies; folders
 * of another scheme, which add the company's name, are listed as ignored, so that a company is
 * never guessed from a name. Symbolic links are not followed. A company is used only when its key
 * is in the allowed list; none is by default. The tree is read at every call.
 */
public class Companies {

  private static final Pattern COMPANY_FOLDER = Pattern.compile("^\\d{1,7}-\\d{1,5}$");

  private final Path base;
  private final Set<String> allowed;

  /**
   * @param base the folder in which the program creates one folder per company
   * @param allowed the companies the connector may use, as {@code adviser-client}
   */
  public Companies(Path base, Set<String> allowed) {
    this.base = base;
    this.allowed = new TreeSet<>(allowed);
  }

  /** Every company folder below the base. */
  public Discovery discover() {
    SortedMap<String, Company> companies = new TreeMap<>();
    List<String> ignored = new ArrayList<>();
    for (Path folder : folders(base)) {
      String name = folder.getFileName().toString();
      if (!COMPANY_FOLDER.matcher(name).matches()) {
        ignored.add(name);
        continue;
      }
      String key = ClientNumber.normalise(name).orElseThrow();
      Map<Kind, Path> kinds = new EnumMap<>(Kind.class);
      List<String> unknown = new ArrayList<>();
      for (Path sub : folders(folder)) {
        String subName = sub.getFileName().toString();
        Kind.ofFolderName(subName)
            .ifPresentOrElse(kind -> kinds.put(kind, sub), () -> unknown.add(subName));
      }
      Path noType = kinds.get(Kind.NO_TYPE);
      if (noType != null) {
        kinds.put(Kind.PACKAGE, noType);
      }
      companies.put(key, new Company(key, folder, kinds, unknown));
    }
    return new Discovery(companies, ignored);
  }

  /** The company for a call, or a refusal: unknown, or found but not allowed. */
  public Company allowed(String company) {
    Optional<String> key = ClientNumber.normalise(company);
    Company found = key.map(k -> discover().companies().get(k)).orElse(null);
    if (found == null) {
      throw new Refusal(404, "unknown_company", "no company folder " + company);
    }
    if (!allowed.contains(found.key())) {
      throw new Refusal(
          403,
          "company_not_allowed",
          "company " + found.key() + " is not in kanzleibote.companies.allowed");
    }
    return found;
  }

  /** The folder of a kind of the company, or a refusal when the company does not offer it. */
  public Path folder(Company company, String kind) {
    return Kind.ofKey(kind)
        .map(k -> company.kinds().get(k))
        .orElseThrow(() ->
            new Refusal(
                404, "kind_not_offered", "company " + company.key() + " offers no kind " + kind));
  }

  /** The allowed companies, sorted. */
  public Set<String> allowedKeys() {
    return Collections.unmodifiableSet(allowed);
  }

  /** The allowed companies without a folder. */
  public List<String> missing() {
    Set<String> found = discover().companies().keySet();
    return allowed.stream().filter(k -> !found.contains(k)).toList();
  }

  private static List<Path> folders(Path parent) {
    List<Path> folders = new ArrayList<>();
    if (!Files.isDirectory(parent, LinkOption.NOFOLLOW_LINKS)) {
      return folders;
    }
    try (DirectoryStream<Path> entries = Files.newDirectoryStream(parent)) {
      for (Path entry : entries) {
        if (Files.isDirectory(entry, LinkOption.NOFOLLOW_LINKS)) {
          folders.add(entry);
        }
      }
    } catch (IOException e) {
      return folders;
    }
    folders.sort(null);
    return folders;
  }
}
