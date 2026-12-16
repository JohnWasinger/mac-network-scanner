/* Minimal web UI using the JDK's built-in HTTP server (no dependencies).
 *
 *   GET /           -> index.html (from the classpath, or docs/index.html)
 *   GET /api/scan   -> runs a scan and returns JSON
 *
 * Binds to localhost only, so other machines on your network can't trigger
 * scans or read the results.
 */
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.List;
import java.util.concurrent.Executors;

public class WebServer {
    private final int port;
    private final Object scanLock = new Object();

    public WebServer(int port) {
        this.port = port;
    }

    public void start() throws IOException {
        HttpServer server = HttpServer.create(
                new InetSocketAddress(InetAddress.getLoopbackAddress(), port), 0);
        server.createContext("/api/scan", this::handleScan);
        server.createContext("/", this::handleIndex);
        server.setExecutor(Executors.newFixedThreadPool(4));
        server.start();
        System.out.println("Web UI running at http://localhost:" + port + "/  (Ctrl+C to stop)");
    }

    private void handleIndex(HttpExchange ex) throws IOException {
        String path = ex.getRequestURI().getPath();
        if (!path.equals("/") && !path.equals("/index.html")) {
            send(ex, 404, "text/plain; charset=utf-8", "Not found".getBytes(StandardCharsets.UTF_8));
            return;
        }
        byte[] page = loadIndex();
        if (page == null) {
            send(ex, 500, "text/plain; charset=utf-8",
                    "index.html not found. Run ./build.sh first.".getBytes(StandardCharsets.UTF_8));
            return;
        }
        send(ex, 200, "text/html; charset=utf-8", page);
    }

    private void handleScan(HttpExchange ex) throws IOException {
        if (!"GET".equals(ex.getRequestMethod())) {
            send(ex, 405, "text/plain; charset=utf-8", "Use GET".getBytes(StandardCharsets.UTF_8));
            return;
        }
        long start = System.currentTimeMillis();
        List<DiscoveredDevice> devices;
        synchronized (scanLock) {             // one scan at a time
            devices = NetworkScannerApp.scanAll();
        }
        long elapsed = System.currentTimeMillis() - start;

        StringBuilder sb = new StringBuilder();
        sb.append("{\"scannedAt\":").append(DiscoveredDevice.json(Instant.now().toString()))
          .append(",\"durationMs\":").append(elapsed)
          .append(",\"devices\":[");
        for (int i = 0; i < devices.size(); i++) {
            if (i > 0) {
                sb.append(',');
            }
            sb.append(devices.get(i).toJson());
        }
        sb.append("]}");
        send(ex, 200, "application/json; charset=utf-8", sb.toString().getBytes(StandardCharsets.UTF_8));
    }

    private byte[] loadIndex() throws IOException {
        InputStream in = WebServer.class.getResourceAsStream("/index.html");
        if (in == null) {
            File f = new File("docs/index.html");
            if (!f.isFile()) {
                return null;
            }
            in = new FileInputStream(f);
        }
        try (InputStream is = in) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = is.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
            return out.toByteArray();
        }
    }

    private static void send(HttpExchange ex, int status, String type, byte[] body) throws IOException {
        ex.getResponseHeaders().set("Content-Type", type);
        ex.getResponseHeaders().set("Cache-Control", "no-store");
        ex.sendResponseHeaders(status, body.length);
        try (OutputStream os = ex.getResponseBody()) {
            os.write(body);
        }
    }
}
