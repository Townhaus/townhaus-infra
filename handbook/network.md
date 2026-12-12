# Network

OPNsense runs on an Intel NUC6CAYH and manages the network boundaries. UniFi switches and access points carry wired and wireless traffic. The UniFi controller runs on Beelink.

```mermaid
flowchart TD
    WAN["Internet uplink"] --> Router["OPNsense · Intel NUC6CAYH"]
    Router --> Switching["UniFi switching"]
    Switching --> APs["Two U7 Lite access points"]
    Switching --> Home["Home LAN · wired devices"]
    APs --> Wifi["Home Wi-Fi"]
    APs --> IoT["IoT Wi-Fi"]
    APs --> Guest["Guest Wi-Fi"]
    Switching --> PoE["PoE switch · camera network"]
    Home --> B["Beelink · AdGuard Home, Caddy, UniFi controller"]
    Home --> HA["Home Assistant"]
```

| Network | What the repository records |
| --- | --- |
| Home | The working general-purpose LAN. The Beelink, Home Assistant host, and documented Mac mini connect here. |
| Cameras | Active segmented network. The camera runbook describes its wired uplinks and Frigate access. |
| IoT | Separate VLAN and Wi-Fi for connected devices. The rollout notes record successful client connectivity and isolation tests. Individual device migrations are only partly documented. |
| Guest | Separate VLAN and Wi-Fi for visitors. The rollout notes record successful client connectivity and isolation tests. |

AdGuard Home runs on Beelink for DNS filtering. Caddy provides internal HTTPS for services, including Home Assistant.

[UniFi configuration notes](https://github.com/Townhaus/townhaus-infra/blob/main/terraform/unifi/README.md)
