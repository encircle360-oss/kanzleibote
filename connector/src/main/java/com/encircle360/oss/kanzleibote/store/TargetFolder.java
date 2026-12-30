package com.encircle360.oss.kanzleibote.store;

import java.nio.file.Path;

/**
 * The watched folder of a target and the client of the tax office whose documents the upload
 * program uploads from it.
 *
 * @param folder the absolute folder below the documents root
 * @param client the client as {@code adviser-client}, without leading zeros
 */
public record TargetFolder(Path folder, String client) {}
