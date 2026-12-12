# Dependencies & recovery

Use this page to identify which part of the setup could explain an outage. Each arrow points from a service to something it relies on.

```mermaid
flowchart TD
    Clients["Home devices"] --> Router["OPNsense · routing and DHCP"]
    Clients --> Network["UniFi switches and access points"]
    Clients --> DNS["AdGuard Home · DNS"]
    AUI["Home Assistant in a browser"] --> DNS
    AUI --> Caddy["Caddy · internal HTTPS"]
    Caddy --> HA["Home Assistant host"]
    HA --> Voice["Piper and opt-in Whisper · local voice"]
    HA --> MQTT["MQTT broker · Home Assistant host"]
    Audio["Audio Pis · MQTT features"] --> MQTT
    Frigate["Frigate recorder"] --> Camera["Camera streams"]
    Frigate --> Storage["Beelink storage"]
    Frigate -. "events" .-> MQTT
    DNS --> Beelink["Beelink"]
    Caddy --> Beelink
    Voice --> Beelink
    Frigate --> Beelink
```

## What to check when something goes down

| What went down | What to expect |
| --- | --- |
| **OPNsense router** | Internet access, routing between VLANs, and DHCP are affected. Powered devices on the same segment may still communicate using addresses they already have. Frigate needs routing to reach the separate camera network. |
| **UniFi switch, AP, or camera PoE switch** | Devices downstream of that hardware lose connectivity. A camera PoE switch failure can remove both power and connectivity from its cameras. |
| **UniFi controller on Beelink** | Management and configuration changes are interrupted. Powered switches and APs continue using their last configuration. |
| **Beelink** | AdGuard DNS, Caddy's internal URLs, Frigate recording, Immich, shared storage, and local speech processing are affected. Home Assistant can still run on its own host. |
| **Home Assistant host** | Automations and the MQTT broker are affected, including audio features that use MQTT and Frigate event delivery over MQTT. Frigate recording still has its own path to the cameras and storage on Beelink. |
| **Beelink shared storage** | Immich's library and Frigate's recordings depend on the shared filesystem. Check the mount and available space if several storage-backed services fail together. |

[UniFi controller migration](https://github.com/Townhaus/townhaus-infra/blob/main/docs/unifi-os-server.md) · [Camera network operations](https://github.com/Townhaus/townhaus-infra/blob/main/docs/camera-network.md) · [Local speech services](https://github.com/Townhaus/townhaus-infra/blob/main/docs/voice.md)

## Where recovery starts

| System | Backup and cadence | Restore reference |
| --- | --- | --- |
| **OPNsense** | On-demand configuration export. The runbook defaults to a protected local directory and recommends keeping a copy on separate storage. The current off-device copy and last restore test are unverified. | [Network backups](https://github.com/Townhaus/townhaus-infra/blob/main/docs/network-backups.md) |
| **UniFi OS Server** | On-demand full UniFi OS configuration export. A Network-only export is also available. The current off-device copy and last restore test are unverified. | [Network backups](https://github.com/Townhaus/townhaus-infra/blob/main/docs/network-backups.md) · [Controller migration and verification](https://github.com/Townhaus/townhaus-infra/blob/main/docs/unifi-os-server.md#migrate-and-verify) |
| **Home Assistant** | The Backup component is present. Schedule, destinations, and last successful backup still need to be checked in Home Assistant. | [Home Assistant backup and restore](https://www.home-assistant.io/common-tasks/general/backups/) |
| **Immich** | Daily Restic backup to a private Backblaze B2 bucket and a weekly repository check. The backup includes the media library and a database dump. Both timers were present on December 10. | [Immich backup and restore notes](https://github.com/Townhaus/townhaus-infra/blob/main/README.md#immich-backups) |
| **Frigate** | The repo documents a local pre-upgrade copy of its configuration. Recurring backup coverage for configuration and recordings is unverified. | [Frigate deployment and rollback](https://github.com/Townhaus/townhaus-infra/blob/main/README.md#frigate-nvr) |
| **Beelink host** | Compose and Ansible cover service configuration in Git. The host's operating system and service data still need separate recovery coverage. A full host restore has not been verified. | [Deployment runbook](https://github.com/Townhaus/townhaus-infra/blob/main/README.md#deploying) · [Routine operations](https://github.com/Townhaus/townhaus-infra/blob/main/docs/operations.md) |
