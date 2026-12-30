package com.encircle360.oss.kanzleibote.store;

import java.nio.file.Path;

/**
 * One file of a mailed item that is due for an attempt.
 *
 * @param item the item's id
 * @param company the company
 * @param kind the kind's key
 * @param file the file name
 * @param attempts the attempts made so far
 * @param attachment the stored copy of the file
 */
public record MailTask(
    String item, String company, String kind, String file, int attempts, Path attachment) {}
