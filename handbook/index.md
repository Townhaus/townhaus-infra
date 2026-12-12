---
title: Home
---

<div class="townhaus-intro">
  <h1>Inside Townhaus</h1>
  <p>How the home network, cameras, and automation fit together. The hardware inventory and dated journal show what runs here and how it changes.</p>
</div>

## How the house connects

```mermaid
flowchart TD
    Internet --> Router["OPNsense router"]
    Router --> UniFi["UniFi switches and Wi-Fi"]
    UniFi --> Home["Home network"]
    UniFi --> Cameras["Camera network"]
    UniFi --> WiFi["IoT and Guest Wi-Fi"]
    Home --> Beelink["Beelink · apps and storage"]
    Home --> HA["Home Assistant · automation"]
    Home --> Clients["Computers and audio Pis"]
    Cameras -. "video streams" .-> Beelink
```

OPNsense routes between networks. UniFi provides wired and wireless access. Beelink hosts shared services such as AdGuard Home, Immich, and the Frigate recorder. Home Assistant runs on its own host and uses speech services on Beelink.

## Explore the setup

<div class="grid cards" markdown>

-   **[Network](network.md)**<br>
    Follow the router, switches, access points, and network segments.

-   **[Cameras](cameras.md)**<br>
    Follow a camera stream from the camera network to Frigate.

-   **[Home Assistant & IoT](home-assistant.md)**<br>
    See how automation, MQTT, and local voice processing connect.

-   **[Hardware inventory](inventory.md)**<br>
    Look up devices, models, operating systems, and roles.

-   **[Dependencies & recovery](recovery.md)**<br>
    See what goes offline with each host and where to start a restore.

</div>

See the [December 2026 baseline](journal/2026-12-10.md) for the first dated snapshot.
