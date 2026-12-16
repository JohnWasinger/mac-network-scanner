/* Entry point. Runs both scanners and prints the results, or with --web
 * starts a local web UI.
 *
 *   java -cp out NetworkScannerApp              # terminal output
 *   java -cp out NetworkScannerApp --web [port] # web UI, default port 8080
 */
import java.util.ArrayList;
import java.util.List;

public class NetworkScannerApp {

    public static void main(String[] args) throws Exception {
        if (args.length > 0 && args[0].equals("--web")) {
            int port = args.length > 1 ? Integer.parseInt(args[1]) : 8080;
            new WebServer(port).start();
            return;
        }

        System.out.println("Scanning local wireless and Bluetooth interfaces...\n");
        List<DiscoveredDevice> allDevices = scanAll();

        if (allDevices.isEmpty()) {
            System.out.println("No devices found.");
        } else {
            for (DiscoveredDevice device : allDevices) {
                System.out.println(device);
            }
            System.out.println("\nTotal devices found: " + allDevices.size());
        }
    }

    public static List<DiscoveredDevice> scanAll() {
        List<DiscoveredDevice> allDevices = new ArrayList<>();
        allDevices.addAll(new WifiScanner().scan());
        allDevices.addAll(new BluetoothScanner().scan());
        return allDevices;
    }
}
