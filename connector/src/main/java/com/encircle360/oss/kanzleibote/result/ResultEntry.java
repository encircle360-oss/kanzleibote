package com.encircle360.oss.kanzleibote.result;

import java.time.Instant;

/**
 * One line of the result log that names a client, a file and an outcome.
 *
 * @param time when the line was written
 * @param client the client as {@code adviser-client}, without leading zeros
 * @param file the file name, without a folder
 * @param folder the folder's display name from {@code documentName=}; null when the line names none
 * @param outcome what became of the file
 * @param reason the text after {@code details=}; null when the line has none
 * @param code the code after {@code @@#}; null when the line has none
 */
public record ResultEntry(
    Instant time,
    String client,
    String file,
    String folder,
    Outcome outcome,
    String reason,
    String code) {}
