package com.encircle360.oss.kanzleibote.delivery;

import com.encircle360.oss.kanzleibote.company.Kind;

/**
 * A kind a company offers and how it is delivered.
 *
 * @param kind the kind
 * @param mode the mode that serves it
 * @param folder the display name of the folder in folder mode; null in mail mode
 */
public record Offer(Kind kind, Mode mode, String folder) {}
