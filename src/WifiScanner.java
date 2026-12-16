/* Lists devices on the local Wi-Fi/LAN subnet.
 *
 * The ARP table (arp -a) is only a cache of hosts the Mac has recently talked
 * to, and entries expire after ~20 minutes. So we first ping every address on
 * the local subnet in parallel. Even hosts that ignore ping must answer the
 * ARP request that precedes it, which puts them in the table. Then we read
 * arp -a.
 */
import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.net.Inet4Address;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

public class WifiScanner {

    public List<DiscoveredDevice> scan() {
        sweepLocalSubnet();

        List<DiscoveredDevice> devices = new ArrayList<>();
        try {
            Process process = new ProcessBuilder("arp", "-a").start();
            try (BufferedReader reader = new BufferedReader(
                    new InputStreamReader(process.getInputStream()))) {

                String line;
                while ((line = reader.readLine()) != null) {
                    // Format: hostname (192.168.1.5) at aa:bb:cc:dd:ee:ff on en0 ...
                    if (!line.contains(" at ") || line.contains("(incomplete)")) {
                        continue;
                    }
                    String name = line.substring(0, line.indexOf(" (")).trim();
                    String ip = line.substring(line.indexOf("(") + 1, line.indexOf(")"));
                    String mac = normalizeMac(line.split(" at ")[1].split(" ")[0]);

                    if (isMulticastOrBroadcast(ip) || mac.equals("ff:ff:ff:ff:ff:ff")) {
                        continue;
                    }
                    if (name.equals("?")) {
                        name = "Unknown Wi-Fi Device";
                    }
                    devices.add(new DiscoveredDevice("Wi-Fi", name, ip, mac, isPrivateMac(mac)));
                }
            }
            process.waitFor();
        } catch (Exception e) {
            System.err.println("Wi-Fi scan error: " + e.getMessage());
        }
        return devices;
    }

    /* Ping every host on the local subnet (capped at a /24) to populate ARP. */
    private void sweepLocalSubnet() {
        Inet4Address local = null;
        int prefix = 24;
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                // Wi-Fi and Ethernet are en*; skip loopback, VPN (utun), bridges, etc.
                if (!ni.isUp() || ni.isLoopback() || !ni.getName().startsWith("en")) {
                    continue;
                }
                for (InterfaceAddress ia : ni.getInterfaceAddresses()) {
                    if (ia.getAddress() instanceof Inet4Address) {
                        local = (Inet4Address) ia.getAddress();
                        prefix = ia.getNetworkPrefixLength();
                        break;
                    }
                }
                if (local != null) {
                    break;
                }
            }
        } catch (Exception e) {
            System.err.println("Could not determine local subnet: " + e.getMessage());
        }
        if (local == null) {
            return;
        }

        int effPrefix = Math.max(prefix, 24);   // never sweep more than 254 hosts
        if (effPrefix >= 31) {
            return;
        }
        byte[] b = local.getAddress();
        int self = ((b[0] & 0xff) << 24) | ((b[1] & 0xff) << 16) | ((b[2] & 0xff) << 8) | (b[3] & 0xff);
        int mask = ~((1 << (32 - effPrefix)) - 1);
        int network = self & mask;
        int hostCount = (1 << (32 - effPrefix)) - 2;

        System.out.println("Sweeping " + toIp(network) + "/" + effPrefix + " ...");
        ExecutorService pool = Executors.newFixedThreadPool(64);
        for (int i = 1; i <= hostCount; i++) {
            int addr = network + i;
            if (addr != self) {
                final String ip = toIp(addr);
                pool.submit(() -> ping(ip));
            }
        }
        pool.shutdown();
        try {
            pool.awaitTermination(20, TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    private void ping(String ip) {
        try {
            // macOS ping: -c count, -W wait time in milliseconds
            Process p = new ProcessBuilder("ping", "-c", "1", "-W", "500", ip)
                    .redirectErrorStream(true)
                    .redirectOutput(new File("/dev/null"))  // Redirect.DISCARD is Java 9+
                    .start();
            if (!p.waitFor(3, TimeUnit.SECONDS)) {
                p.destroyForcibly();
            }
        } catch (Exception ignored) {
            // A failed ping is fine; we only care about the ARP side effect.
        }
    }

    private static String toIp(int addr) {
        return ((addr >>> 24) & 0xff) + "." + ((addr >>> 16) & 0xff) + "."
                + ((addr >>> 8) & 0xff) + "." + (addr & 0xff);
    }

    /* macOS arp drops leading zeros (14:21:3:a9...), so pad each octet. */
    private static String normalizeMac(String mac) {
        String[] parts = mac.split(":");
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < parts.length; i++) {
            if (i > 0) {
                sb.append(':');
            }
            sb.append(parts[i].length() == 1 ? "0" + parts[i] : parts[i]);
        }
        return sb.toString().toLowerCase();
    }

    /* Locally administered bit set: randomized "Private Wi-Fi Address" (iOS/macOS/Android). */
    private static boolean isPrivateMac(String mac) {
        try {
            int first = Integer.parseInt(mac.substring(0, 2), 16);
            return (first & 0x02) != 0;
        } catch (Exception e) {
            return false;
        }
    }

    private static boolean isMulticastOrBroadcast(String ip) {
        try {
            int first = Integer.parseInt(ip.split("\\.")[0]);
            return (first >= 224 && first <= 239) || ip.endsWith(".255") || ip.equals("255.255.255.255");
        } catch (Exception e) {
            return false;
        }
    }
}
