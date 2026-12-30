package com.encircle360.oss.kanzleibote.company;

import java.util.List;
import java.util.SortedMap;

/**
 * The company folders found below the base.
 *
 * @param companies every folder named {@code adviser-client}, by its key
 * @param ignored the names of the other folders, which follow another naming scheme
 */
public record Discovery(SortedMap<String, Company> companies, List<String> ignored) {}
