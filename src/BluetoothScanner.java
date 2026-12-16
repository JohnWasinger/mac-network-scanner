/* Runs macOS's `system_profiler SPBluetoothDataType` and lists the Bluetooth
 * devices that are PAIRED with this Mac (both connected and not connected),
 * with their Bluetooth addresses.
 *
 * Note: system_profiler does not discover nearby unpaired devices. That would
 * need CoreBluetooth (Swift/Objective-C).
 */
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.ArrayList;
import java.util.List;

public class BluetoothScanner {

    public List<DiscoveredDevice> scan() {
        List<DiscoveredDevice> devices = new ArrayList<>();
        try {
            Process process = new ProcessBuilder("system_profiler", "SPBluetoothDataType").start();
            try (BufferedReader reader = new BufferedReader(
                    new InputStreamReader(process.getInputStream()))) {

                String line;
                String currentDeviceName = null;
                boolean inDevicesSection = false;

                while ((line = reader.readLine()) != null) {
                    String trimmed = line.trim();

                    // "Connected:" / "Not Connected:" on macOS 12+;
                    // "Devices (Paired, Configured, etc.):" on older releases.
                    if (trimmed.equals("Connected:") || trimmed.equals("Not Connected:")
                            || trimmed.startsWith("Devices (")) {
                        inDevicesSection = true;
                        continue;
                    }

                    if (inDevicesSection) {
                        // Device names end with a colon and have no value after it
                        if (trimmed.endsWith(":") && !trimmed.contains(": ")) {
                            currentDeviceName = trimmed.substring(0, trimmed.length() - 1);
                        } else if (trimmed.startsWith("Address:") && currentDeviceName != null) {
                            String address = trimmed.replace("Address:", "").trim();
                            devices.add(new DiscoveredDevice("Bluetooth", currentDeviceName,
                                    null, address, false));
                            currentDeviceName = null;
                        }
                    }
                }
            }
            process.waitFor();
        } catch (Exception e) {
            System.err.println("Bluetooth scan error: " + e.getMessage());
        }
        return devices;
    }
}
