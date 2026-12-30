package com.encircle360.oss.kanzleibote.company;

import java.nio.file.Path;
import java.util.List;
import java.util.Map;

/**
 * A company folder of the upload program.
 *
 * @param key the company as {@code adviser-client}, without leading zeros
 * @param folder the company folder
 * @param kinds the kinds the company's folders offer, each with its folder, in the order of {@link
 *     Kind}
 * @param unknownFolders the names of subfolders that are no known document type; nothing is placed
 *     there
 */
public record Company(
    String key, Path folder, Map<Kind, Path> kinds, List<String> unknownFolders) {}
