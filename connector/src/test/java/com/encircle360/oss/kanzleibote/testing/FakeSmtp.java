package com.encircle360.oss.kanzleibote.testing;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * A small SMTP server on loopback for the tests: it answers each mail with the next reply queued in
 * {@link #replies} (250 when none is queued) and keeps every accepted message. Written for these
 * tests rather than taken from a library, so that 4xx and 5xx replies per mail can be scripted and
 * nothing is added to the build; no mail leaves the machine.
 */
public final class FakeSmtp implements AutoCloseable {

  private final ServerSocket server;
  private final Deque<String> replies = new ArrayDeque<>();
  private final List<String> accepted = new CopyOnWriteArrayList<>();
  private final List<String> recipients = new CopyOnWriteArrayList<>();

  public FakeSmtp() throws IOException {
    server = new ServerSocket(0, 10, InetAddress.getLoopbackAddress());
    Thread.ofPlatform().daemon().name("fake-smtp").start(this::serve);
  }

  public int port() {
    return server.getLocalPort();
  }

  /** Queues the reply to the end of the next mail's data, such as {@code 451 4.3.0 later}. */
  public synchronized FakeSmtp reply(String reply) {
    replies.add(reply);
    return this;
  }

  private synchronized String nextReply() {
    String reply = replies.poll();
    return reply == null ? "250 2.0.0 queued" : reply;
  }

  /** The messages the server accepted, in their raw form. */
  public List<String> accepted() {
    return accepted;
  }

  /** The recipients of every mail it was given, accepted or not. */
  public List<String> recipients() {
    return recipients;
  }

  private void serve() {
    while (!server.isClosed()) {
      try (Socket socket = server.accept()) {
        talk(socket);
      } catch (IOException e) {
        // The server was closed, or a client went away; the next one is served.
      }
    }
  }

  private void talk(Socket socket) throws IOException {
    BufferedReader in =
        new BufferedReader(new InputStreamReader(socket.getInputStream(), StandardCharsets.UTF_8));
    OutputStream out = socket.getOutputStream();
    send(out, "220 fake.invalid ESMTP");
    String line;
    while ((line = in.readLine()) != null) {
      String command = line.length() >= 4 ? line.substring(0, 4).toUpperCase() : line;
      switch (command) {
        case "EHLO", "HELO" -> send(out, "250 fake.invalid");
        case "MAIL" -> send(out, "250 2.1.0 ok");
        case "RCPT" -> {
          recipients.add(line.substring(line.indexOf(':') + 1).strip());
          send(out, "250 2.1.5 ok");
        }
        case "DATA" -> {
          send(out, "354 go ahead");
          StringBuilder message = new StringBuilder();
          String data;
          while ((data = in.readLine()) != null && !data.equals(".")) {
            message.append(data).append('\n');
          }
          String reply = nextReply();
          if (reply.startsWith("2")) {
            accepted.add(message.toString());
          }
          send(out, reply);
        }
        case "QUIT" -> {
          send(out, "221 bye");
          return;
        }
        default -> send(out, "250 ok");
      }
    }
  }

  private static void send(OutputStream out, String reply) throws IOException {
    out.write((reply + "\r\n").getBytes(StandardCharsets.UTF_8));
    out.flush();
  }

  @Override
  public void close() throws IOException {
    server.close();
  }
}
