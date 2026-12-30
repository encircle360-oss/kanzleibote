package com.encircle360.oss.kanzleibote.delivery;

import com.encircle360.oss.kanzleibote.company.Company;
import com.encircle360.oss.kanzleibote.company.Kind;
import java.nio.file.Path;

/** Where the documents of one call go, decided by configuration alone. */
public sealed interface Route {

  String company();

  Kind kind();

  /**
   * To the watched folder of a company on its folder site.
   *
   * @param target the company folder found on its site
   * @param folder the company's folder for the kind
   */
  record Folder(Company target, Kind kind, Path folder) implements Route {
    @Override
    public String company() {
      return target.key();
    }
  }

  /**
   * By e-mail to the upload address of the company and kind.
   *
   * @param address the upload address; never logged
   */
  record Mail(String company, Kind kind, String address) implements Route {}
}
