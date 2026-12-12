# Home Assistant & IoT

Home Assistant runs on a dedicated AWOW AK41 mini PC on the home LAN. Caddy on Beelink forwards browser requests to it. Beelink runs Piper for local text-to-speech and can run Whisper for local speech-to-text on demand.

```mermaid
flowchart TD
    Browser["Browser or app"] --> Caddy["Caddy · Beelink"]
    Caddy --> HA["Home Assistant · separate host"]
    HA <-->|"Wyoming"| Whisper["Whisper · opt-in speech to text"]
    HA <-->|"Wyoming"| Piper["Piper · text to speech"]
    HA <-->|"status and controls"| MQTT["MQTT"]
    MQTT <--> Pis["Raspberry Pi audio devices"]
    HA <--> ESP["ESPHome devices"]
    HA <--> ZWave["Z-Wave · AEON Labs ZW090"]
    HA <--> Zigbee["Zigbee devices"]
```

## Example · Vinyl playback activity

The audio Pis monitor an audio interface for a signal. When playback starts or stops, the capture service publishes activity over MQTT. Home Assistant can show that state and send recording controls back over MQTT.

Home Assistant's [connected devices inventory](connected-devices.md) lists the reported ESPHome, Z-Wave, Zigbee, and Shelly hardware. Individual IoT VLAN assignments still need to be checked. A wired ESP32 sensor is documented on the camera network.

[Voice services](https://github.com/Townhaus/townhaus-infra/blob/main/docs/voice.md) · [Audio capture](https://github.com/Townhaus/townhaus-infra/blob/main/docs/pi-cam.md)
