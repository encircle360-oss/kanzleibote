package com.encircle360.oss.kanzleibote.company;

import com.encircle360.oss.kanzleibote.folder.Site;
import com.encircle360.oss.kanzleibote.result.ClientNumber;
import java.io.IOException;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import java.util.SortedMap;
import java.util.SortedSet;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.regex.Pattern;

/**
 * The companies of the upload programs' folder trees, one tree per folder site.
 *
 * <p>With the naming scheme "adviser number - client number" a program lays out {@code
 * <base>/<adviser>-<client>/<document type>}. Only folders named exactly so are companies; folders
 * of another scheme, which add the company's name, are listed as ignored, so that a company is
 * never guessed from a name. Symbolic links are not followed. A company found on two sites is
 * listed as a conflict and used on neither. The trees are read at every call.
 */
public class Companies {

  private static final Pattern COMPANY_FOLDER = Pattern.compile("^\\d{1,7}-\\d{1,5}$");

  private final List<Site> sites;

  public Companies(List<Site> sites) {
    this.sites = List.copyOf(sites);
  }

  public List<Site> sites() {
    return sites;
  }

  /** Every company folder below the bases of the sites. */
  public Discovery discover() {
    SortedMap<String, Company> companies = new TreeMap<>();
    SortedSet<String> conflicts = new TreeSet<>();
    List<String> ignored = new ArrayList<>();
    for (Site site : sites) {
      for (Path folder : folders(site.companiesBase())) {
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
        if (companies.putIfAbsent(key, new Company(key, site, folder, kinds, unknown)) != null) {
          conflicts.add(key);
        }
      }
    }
    conflicts.forEach(companies::remove);
    return new Discovery(companies, ignored, conflicts);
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
