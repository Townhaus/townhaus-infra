# Cameras

The camera network includes a Reolink video doorbell and two Amcrest cameras. Frigate runs on Beelink on the home LAN. It connects across the routed network to read camera streams and keeps recordings on Beelink storage.

```mermaid
flowchart TD
    Doorbell["Reolink doorbell"] --> Segment["Camera network"]
    Cameras["Two Amcrest cameras"] --> Segment
    Segment -->|"video streams"| Router["OPNsense"]
    Router --> Frigate["Frigate · Beelink"]
    Frigate --> Storage["Recording storage"]
```

The arrows show the direction of video. Frigate initiates the stream connections from the home LAN. On December 10, 2026, the recorder was running Frigate 0.18.3 and its recording directory was on a 3.6 TiB filesystem shared with other services.

See the [hardware inventory](inventory.md#network-cameras-and-iot) for model numbers and firmware.
