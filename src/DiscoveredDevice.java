/* Holds the data for each device found, keeping results uniform across scan
 * types. Written as a plain class (no records) so it compiles on Java 8.
 */
public class DiscoveredDevice {
    private final String type;       // "Wi-Fi" or "Bluetooth"
    private final String name;
    private final String ip;         // null for Bluetooth devices
    private final String mac;        // hardware / Bluetooth address
    private final boolean privateMac;

    public DiscoveredDevice(String type, String name, String ip, String mac, boolean privateMac) {
        this.type = type;
        this.name = name;
        this.ip = ip;
        this.mac = mac;
        this.privateMac = privateMac;
    }

    public String getType()      { return type; }
    public String getName()      { return name; }
    public String getIp()        { return ip; }
    public String getMac()       { return mac; }
    public boolean isPrivateMac() { return privateMac; }

    @Override
    public String toString() {
        String id;
        if (ip == null) {
            id = mac;
        } else {
            id = ip + " (" + mac + (privateMac ? ", private MAC" : "") + ")";
        }
        return String.format("[%-9s] %-32s | ID/IP: %s", type, name, id);
    }

    public String toJson() {
        return "{\"type\":" + json(type)
                + ",\"name\":" + json(name)
                + ",\"ip\":" + json(ip)
                + ",\"mac\":" + json(mac)
                + ",\"privateMac\":" + privateMac + "}";
    }

    static String json(String s) {
        if (s == null) {
            return "null";
        }
        StringBuilder sb = new StringBuilder("\"");
        for (char c : s.toCharArray()) {
            switch (c) {
                case '"':  sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\n': sb.append("\\n");  break;
                case '\r': sb.append("\\r");  break;
                case '\t': sb.append("\\t");  break;
                default:
                    if (c < 0x20) {
                        sb.append(String.format("\\u%04x", (int) c));
                    } else {
                        sb.append(c);
                    }
            }
        }
        return sb.append('"').toString();
    }
}
