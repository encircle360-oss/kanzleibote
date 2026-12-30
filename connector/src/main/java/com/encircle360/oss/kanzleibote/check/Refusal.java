package com.encircle360.oss.kanzleibote.check;

/**
 * A request whose files must not reach a watched folder, with the HTTP status and a stable code.
 */
public class Refusal extends RuntimeException {

  private final int status;
  private final String code;

  public Refusal(int status, String code, String message) {
    super(message);
    this.status = status;
    this.code = code;
  }

  public Refusal(int status, String code, String message, Throwable cause) {
    super(message, cause);
    this.status = status;
    this.code = code;
  }

  public int status() {
    return status;
  }

  public String code() {
    return code;
  }
}
