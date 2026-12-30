package com.encircle360.oss.kanzleibote.company;

import java.util.List;
import java.util.SortedMap;
import java.util.SortedSet;

/**
 * The company folders found below the bases of all folder sites.
 *
 * @param companies every folder named {@code adviser-client} found on exactly one site, by its key
 * @param ignored the names of the other folders, which follow another naming scheme
 * @param conflicts the companies found on more than one site, which are not used
 */
public record Discovery(
    SortedMap<String, Company> companies, List<String> ignored, SortedSet<String> conflicts) {}
