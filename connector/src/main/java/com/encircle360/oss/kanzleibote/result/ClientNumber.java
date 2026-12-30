package com.encircle360.oss.kanzleibote.result;

import java.util.Optional;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * A client of the tax office as {@code adviser-client}: the adviser number of up to seven digits
 * and the client number of up to five, such as {@code 1001-1}. Leading zeros carry no meaning.
 */
public final class ClientNumber {

  private static final Pattern FORM = Pattern.compile("^0*(\\d{1,7})-0*(\\d{1,5})$");

  private ClientNumber() {}

  /** The client in its normal form, or empty when the text is no client. */
  public static Optional<String> normalise(String text) {
    Matcher matcher = FORM.matcher(text == null ? "" : text.strip());
    return matcher.matches()
        ? Optional.of(matcher.group(1) + "-" + matcher.group(2))
        : Optional.empty();
  }
}
