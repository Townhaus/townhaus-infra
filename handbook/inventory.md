# Hardware inventory

Live checks on December 10, 2026 verified details for the Mac mini, Beelink, Home Assistant host, both Raspberry Pis, the router, all three cameras, and two Shelly devices. Other entries draw on the repository. **Unverified** marks details that still need to be checked on the device.

## Servers, controllers, and computers

| Device | Make and model | OS | CPU, RAM, and storage | Role |
| --- | --- | --- | --- | --- |
| Beelink | Beelink EQ, exact retail variant unverified | Debian 13 (Trixie), kernel 6.12.113+deb13-amd64 | Intel Core i3-1220P (10 cores, 12 threads), 16 GB RAM, 512 GB WD PC SN540 NVMe SSD, 4 TB Seagate ST4000DM004 hard drive over USB | Caddy, DNS, Frigate, Immich, UniFi controller, monitoring, speech services, and shared storage |
| Home Assistant host | AWOW AK41 mini PC | Home Assistant OS 18.4 (generic x86-64), Core 2026.12.1 | Intel Celeron J4125 (2.00 GHz), 8 GB RAM, 128 GB Kimtigo SSD (HAOS data drive) | Home Assistant on a separate host |
| Mac mini | Apple Mac mini (Mac16,11) | macOS 27.2.1 (26B131) | Apple M4 Pro (12 CPU cores), 24 GB unified memory, 512 GB Apple AP0512Z SSD | Wired computer |
| aswitch | Raspberry Pi 3 Model B Rev 1.2 | Debian 13 (Trixie), ARM64, kernel 6.18.60+rpt-rpi-v8 | Quad-core Cortex-A53, 1 GB RAM, 32 GB microSD | AirPlay receiver, audio routing, and vinyl capture |
| pi-cam | Raspberry Pi 3 Model B Rev 1.2 | Debian 13 (Trixie), ARM64, kernel 6.18.60+rpt-rpi-v8 | Quad-core Cortex-A53, 1 GB RAM, 32 GB microSD | AirPlay receiver, CamillaDSP, amplifier control, and vinyl capture |

## Network, cameras, and IoT

| Device | Make and model | OS or firmware | Role |
| --- | --- | --- | --- |
| Router | Intel NUC6CAYH | OPNsense 26.7.11 (amd64) | Routing, DHCP, and firewall. Intel Celeron J3455 (1.50 GHz, 4 logical CPUs), 8 GB RAM, 240 GB Crucial CT240M500SSD1 SSD. |
| Managed switches | 2 × Ubiquiti USW Flex 2.5G 5 (USWED35, hardware 10) | 2.1.8.971 | Wired switching |
| Access points | 2 × Ubiquiti U7 Lite (UAPA693, hardware 12) | 8.8.16.20189 | Wi-Fi |
| Camera switch | Unmanaged PoE switch, model unverified | Unverified | Wired camera connections |
| Doorbell | Reolink Video Doorbell PoE (DB_566128M5MP_P) | v3.0.0.7106_2609241883 | Video doorbell |
| Camera | Amcrest IP8M-T2599EW-AI-V3 (hardware 1.00) | 2.880.00AC001.0.R, build 2023-09-07 | Video feed for Frigate |
| Camera | Amcrest IP5M-T1179EW-AI-V3 (hardware 1.00) | 2.880.00AC003.0.R, build 2025-03-19 | Video feed for Frigate |
| Sensor | ESP32, exact board unverified | Unverified | Wired sensor |
| Gas sensor | Shelly Gas (SHGS-1) | Shelly firmware 1.14.0 | Gas detection |
| Relay | Shelly Plus 1 (SNSW-001X15UL) | Shelly firmware 1.7.6 | Relay for home automation |

The [connected devices inventory](connected-devices.md) lists the ESPHome boards, Z-Wave and Zigbee devices, appliances, and clients reported by Home Assistant.

[Network hardware record](https://github.com/Townhaus/townhaus-infra/blob/main/terraform/unifi/README.md) · [Audio Pi hardware](https://github.com/Townhaus/townhaus-infra/blob/main/services/aswitch/README.md) · [Beelink CPU reference](https://github.com/Townhaus/townhaus-infra/blob/main/docs/voice.md#models-and-resource-limits)

## Power

The UPS connected to Beelink reports **CyberPower ST Series** and **375 W nominal** over USB. The operational notes list a CyberPower CP1500 AVR. Check the chassis label to confirm the exact model.
