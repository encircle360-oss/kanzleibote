package com.encircle360.oss.kanzleibote.delivery;

import com.encircle360.oss.kanzleibote.check.Refusal;
import com.encircle360.oss.kanzleibote.company.Companies;
import com.encircle360.oss.kanzleibote.company.Company;
import com.encircle360.oss.kanzleibote.company.Discovery;
import com.encircle360.oss.kanzleibote.company.Kind;
import com.encircle360.oss.kanzleibote.result.ClientNumber;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.SortedMap;
import java.util.SortedSet;
import java.util.TreeMap;
import java.util.TreeSet;

/**
 * Decides from configuration alone which mode serves a company and kind; a call only names them.
 *
 * <p>A kind listed for a company in the mail configuration is served by mail. Every other kind the
 * company's folder offers on a folder site is served by the folder, the package kind only for a
 * company on the previous version of the document store. Nothing is served for a company that is
 * not allowed.
 */
public class Routing {

  private final Companies folders;
  private final boolean mailEnabled;
  private final Map<String, Map<Kind, String>> mail;
  private final Set<String> allowed;
  private final Set<String> previousStore;

  /**
   * @param folders the folder sites; null when folder mode is off
   * @param mailEnabled whether mail mode is on
   * @param mail the upload address per company and kind; ignored when mail mode is off
   * @param allowed the companies that may be used
   * @param previousStore the companies whose document store is on the previous version
   */
  public Routing(
      Companies folders,
      boolean mailEnabled,
      Map<String, Map<Kind, String>> mail,
      Set<String> allowed,
      Set<String> previousStore) {
    this.folders = folders;
    this.mailEnabled = mailEnabled;
    this.mail = mailEnabled ? Map.copyOf(mail) : Map.of();
    this.allowed = new TreeSet<>(allowed);
    this.previousStore = Set.copyOf(previousStore);
  }

  /** The enabled modes. */
  public List<Mode> modes() {
    List<Mode> modes = new ArrayList<>();
    if (folders != null) {
      modes.add(Mode.FOLDER);
    }
    if (mailEnabled) {
      modes.add(Mode.MAIL);
    }
    return modes;
  }

  public Set<String> allowed() {
    return allowed;
  }

  private Discovery discover() {
    return folders == null
        ? new Discovery(new TreeMap<>(), List.of(), new TreeSet<>())
        : folders.discover();
  }

  /** Every company the connector knows, allowed or not, by its key. */
  public SortedMap<String, CompanyView> companies() {
    Discovery discovery = discover();
    SortedMap<String, CompanyView> result = new TreeMap<>();
    Set<String> keys = new TreeSet<>(discovery.companies().keySet());
    keys.addAll(mail.keySet());
    for (String key : keys) {
      result.put(key, view(key, discovery.companies().get(key)));
    }
    return result;
  }

  private CompanyView view(String key, Company company) {
    Map<Kind, Offer> offers = new EnumMap<>(Kind.class);
    if (company != null) {
      company
          .kinds()
          .forEach((kind, folder) -> {
            if (kind != Kind.PACKAGE || previousStore.contains(key)) {
              offers.put(kind, new Offer(kind, Mode.FOLDER, folder.getFileName().toString()));
            }
          });
    }
    mail.getOrDefault(key, Map.of())
        .keySet()
        .forEach(kind -> offers.put(kind, new Offer(kind, Mode.MAIL, null)));
    return new CompanyView(
        key,
        allowed.contains(key),
        company == null ? null : company.site().name(),
        List.copyOf(offers.values()),
        company == null ? List.of() : company.unknownFolders());
  }

  /** The company folders of allowed companies on the folder sites. */
  public List<Company> allowedFolders() {
    return discover().companies().values().stream()
        .filter(company -> allowed.contains(company.key()))
        .toList();
  }

  /** The allowed companies that neither a folder site nor the mail configuration knows. */
  public List<String> missing() {
    Set<String> known = companies().keySet();
    return allowed.stream().filter(key -> !known.contains(key)).toList();
  }

  /** The companies found on more than one folder site. */
  public SortedSet<String> conflicts() {
    return discover().conflicts();
  }

  /** The key of a company that may be used, or the refusal that says why not. */
  public String allowedCompany(String company) {
    String key = ClientNumber.normalise(company).orElse(null);
    if (key != null && conflicts().contains(key)) {
      throw new Refusal(
          409, "company_on_two_sites", "company " + key + " has a folder on two folder sites");
    }
    if (key == null || !companies().containsKey(key)) {
      throw new Refusal(404, "unknown_company", "no company " + company);
    }
    if (!allowed.contains(key)) {
      throw new Refusal(
          403,
          "company_not_allowed",
          "company " + key + " is not in kanzleibote.companies.allowed");
    }
    return key;
  }

  /** Where the documents of a company and kind go, or the refusal that says why nowhere. */
  public Route route(String company, String kindKey) {
    String key = allowedCompany(company);
    Kind kind = Kind.ofKey(kindKey).orElseThrow(() -> notOffered(key, kindKey));
    String address = mail.getOrDefault(key, Map.of()).get(kind);
    if (address != null) {
      return new Route.Mail(key, kind, address);
    }
    Company found = discover().companies().get(key);
    Path folder = found == null ? null : found.kinds().get(kind);
    if (folder == null) {
      throw notOffered(key, kindKey);
    }
    if (kind == Kind.PACKAGE && !previousStore.contains(key)) {
      throw new Refusal(
          409,
          "kind_not_supported_by_store",
          "company "
              + key
              + " is on the current version of the document store, which takes no package; list"
              + " it in kanzleibote.companies.previous-store if it is on the previous one");
    }
    return new Route.Folder(found, kind, folder);
  }

  private static Refusal notOffered(String key, String kind) {
    return new Refusal(404, "kind_not_offered", "company " + key + " offers no kind " + kind);
  }
}
