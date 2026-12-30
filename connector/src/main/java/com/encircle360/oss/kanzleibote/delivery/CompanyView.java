package com.encircle360.oss.kanzleibote.delivery;

import java.util.List;

/**
 * A company as the connector knows it from the folder sites and the mail configuration.
 *
 * @param company the company as {@code adviser-client}
 * @param allowed whether it is in {@code kanzleibote.companies.allowed}
 * @param site the folder site holding its folder; null without one
 * @param offers the kinds it offers, in the order of the kinds, each with its mode
 * @param unknownFolders subfolders that are no known document type
 */
public record CompanyView(
    String company,
    boolean allowed,
    String site,
    List<Offer> offers,
    List<String> unknownFolders) {}
