import org.springframework.boot.gradle.plugin.SpringBootPlugin

plugins {
    java
    jacoco
    id("org.springframework.boot") version "4.2.1"
    id("org.graalvm.buildtools.native") version "1.1.21"
    id("com.diffplug.spotless") version "8.12.0"
}

group = "com.encircle360.oss"
version = "0.1.0-SNAPSHOT"

java {
    toolchain {
        languageVersion = JavaLanguageVersion.of(25)
    }
}

repositories {
    mavenCentral()
}

// META-INF/build-info.properties gives GET /v1 the version; without the time, the file stays the
// same between builds of the same version.
springBoot {
    buildInfo {
        excludes = setOf("time")
    }
}

dependencies {
    // The Spring Boot BOM pins every version below that carries none.
    implementation(platform(SpringBootPlugin.BOM_COORDINATES))
    implementation("org.springframework.boot:spring-boot-starter-webmvc")
    implementation("org.springframework.boot:spring-boot-starter-actuator")
    // Mail mode sends through Jakarta Mail (Angus), with the reachability metadata of the native image.
    implementation("org.springframework.boot:spring-boot-starter-mail")
    // The reply codes of the SMTP exceptions; the BOM pins the version.
    implementation("org.eclipse.angus:angus-mail")

    testImplementation(platform(SpringBootPlugin.BOM_COORDINATES))
    testImplementation("org.springframework.boot:spring-boot-starter-test")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

tasks.withType<JavaCompile>().configureEach {
    options.encoding = "UTF-8"
    options.release = 25
    options.compilerArgs.add("-parameters")
}

// Every warning of the own sources is an error; the sources Spring generates for the native image
// are compiled without that rule.
listOf("compileJava", "compileTestJava").forEach { name ->
    tasks.named<JavaCompile>(name) {
        options.compilerArgs.addAll(listOf("-Xlint:all", "-Xlint:-processing", "-Xlint:-serial", "-Werror"))
    }
}

tasks.test {
    useJUnitPlatform()
    systemProperty("java.net.preferIPv4Stack", "true")
    // OpenApiTest compares the description of the interface with the code.
    inputs.file("openapi.yaml")
    systemProperty("kanzleibote.openapi", file("openapi.yaml").absolutePath)
    finalizedBy(tasks.jacocoTestReport)
}

jacoco {
    toolVersion = "0.8.16"
}

val coverageExclusions = listOf("com/encircle360/oss/kanzleibote/KanzleiboteApplication*")

tasks.jacocoTestReport {
    dependsOn(tasks.test)
    reports {
        xml.required = true
        html.required = true
    }
    classDirectories.setFrom(files(classDirectories.files.map { fileTree(it) { exclude(coverageExclusions) } }))
}

tasks.jacocoTestCoverageVerification {
    dependsOn(tasks.test)
    classDirectories.setFrom(files(classDirectories.files.map { fileTree(it) { exclude(coverageExclusions) } }))
    violationRules {
        rule {
            limit {
                counter = "LINE"
                value = "COVEREDRATIO"
                minimum = "1.00".toBigDecimal()
            }
            limit {
                counter = "BRANCH"
                value = "COVEREDRATIO"
                minimum = "1.00".toBigDecimal()
            }
        }
    }
}

tasks.check {
    dependsOn(tasks.jacocoTestCoverageVerification)
}

spotless {
    java {
        target("src/*/java/**/*.java")
        googleJavaFormat("2.0.0")
        removeUnusedImports()
        trimTrailingWhitespace()
        endWithNewline()
    }
    kotlinGradle {
        trimTrailingWhitespace()
        endWithNewline()
    }
}

graalvmNative {
    binaries {
        named("main") {
            imageName = "kanzleibote-connector"
            // Everything but glibc is linked into the binary, which the distroless base provides.
            buildArgs.addAll(
                listOf(
                    "--no-fallback",
                    "--static-nolibc",
                    // ZIP entry names without the UTF-8 flag are decoded as IBM437.
                    "-H:+AddAllCharsets",
                    "-H:+ReportExceptionStackTraces",
                    // Keeps the image builder within 6 GB of heap on shared build machines.
                    "-J-Xmx6g",
                ),
            )
        }
    }
    metadataRepository {
        enabled = true
    }
}

// The tests run on the JVM with temporary folders that exist only while a test runs, so their
// application contexts cannot be prepared ahead of time; the native image is built from the main
// sources alone.
tasks.named("processTestAot") {
    enabled = false
}
