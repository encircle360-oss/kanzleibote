package com.encircle360.oss.kanzleibote;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;

/** Hands documents into the folders a desktop program watches and uploads from. */
@SpringBootApplication
@ConfigurationPropertiesScan
public class KanzleiboteApplication {

  public static void main(String[] args) {
    SpringApplication.run(KanzleiboteApplication.class, args);
  }
}
