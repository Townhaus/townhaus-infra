# Home Assistant voice

The root Docker Compose stack runs Piper by default. Whisper is disabled by
default and keeps its downloaded models on Beelink.

| Service | LAN TCP port | Persistent model directory |
|---|---|---|
| `wyoming-whisper` | 10300 (opt-in) | `/srv/storage/wyoming/whisper` |
| `wyoming-piper` | 10200 | `/srv/storage/wyoming/piper` |

Both image references in `docker-compose.yml` are pinned by digest. Piper uses
the standard Piper image.

Wyoming uses raw TCP, with no Caddy route or TLS. The published ports listen on
the host's interfaces; keep them on trusted networks and do not forward them
through the internet router. Home Assistant at `192.168.2.91` must be able to
reach Beelink on the port for each service it uses.

## Models and resource limits

Whisper uses faster-whisper `small-int8`, English (`--language en`), CPU int8
inference, beam size 1, and four inference threads. This starts with a balance
of recognition accuracy and CPU cost on the i3-1220P; beam size 1 reduces
decoding work. Its hard memory limit is 2 GiB. If recognition takes too long or
the container runs out of memory, change `--model small-int8` to
`--model base-int8` in `docker-compose.yml` and redeploy. The smaller model is
the faster fallback, with a possible accuracy tradeoff. Latency and peak memory
still need verification on Beelink alongside Frigate and Immich.

Piper uses `en_US-lessac-medium`, a natural-sounding US English voice with a
modest CPU and memory footprint. Its hard memory limit is 512 MiB. To change
the voice, edit `--voice` in `docker-compose.yml` using a voice from the
[Piper voice catalog](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US)
and redeploy. The selected voice downloads on first use/startup.

Both services mount their host model directory at `/data`, retain downloads
across container recreation, restart unless stopped, and rotate container logs.
Memory limits bound these services' RAM usage; they do not reserve RAM or CPU
for the rest of the stack.

## Enable Whisper

Set `townhaus_caddy_whisper_enabled: true` in
`ansible/group_vars/townhaus_caddy/voice.yml` and run the deploy and monitor
commands below. Set it back to `false` and rerun both commands to stop Whisper
and pause its monitor.

For a one-off run, use `docker compose up -d wyoming-whisper` from
`/srv/docker/townhaus-caddy` on Beelink. The next disabled stack deploy stops it.

## Deploy and monitor

From the repo checkout on the control machine:

```bash
just deploy-stack
just configure-uptime-kuma
```

`deploy-stack` creates the model directories, copies the root Compose file,
stops any existing Whisper container when disabled, pulls images, and starts
the stack. The voice services use the same inventory and 1Password configuration
as the rest of the stack.

The Kuma role appends **Wyoming Whisper** and **Wyoming Piper** TCP monitors to
the existing inventory monitors, using Docker service names on the shared
network. The role pauses or resumes Whisper's monitor based on the same setting
as the stack deploy. The monitors and the containers' Compose healthchecks test
TCP availability.
Optionally add those names to the local status page's Beelink `monitorList`
to display them there; the tracked vars example shows this. To customize or
disable the appended monitors, override `uptime_kuma_voice_monitors` in your
local vars (`[]` disables reconciliation; use `uptime_kuma_monitors_absent`
to remove monitors already created).

## Connect Home Assistant

On the separate Home Assistant host, open **Settings → Devices & services →
Add integration → Wyoming Protocol**. Add each service you intend to use:

| Service | Host | Port |
|---|---|---|
| Whisper | `beelink.local` (or Beelink's LAN IP, currently `192.168.2.151`) | 10300 |
| Piper | `beelink.local` (or the same LAN IP) | 10200 |

Use the LAN IP if mDNS resolution fails. Select Whisper for speech-to-text and
Piper for text-to-speech in the desired Assist pipeline under **Settings →
Voice assistants**. Home Assistant configuration is a manual step; this repo
does not change that host.

## Verify and troubleshoot

After deploying, test Piper from a LAN client. Run the Whisper checks after
starting it explicitly.

```bash
nc -vz beelink.local 10200
just logs wyoming-piper
nc -vz beelink.local 10300
just logs wyoming-whisper
```

On Beelink, inspect container status, logs, healthcheck output and memory use:

```bash
cd /srv/docker/townhaus-caddy
docker compose ps wyoming-whisper wyoming-piper
docker logs --tail=100 wyoming-whisper
docker logs --tail=100 wyoming-piper
docker inspect --format '{{json .State.Health}}' wyoming-whisper
docker inspect --format '{{json .State.Health}}' wyoming-piper
docker inspect --format 'OOMKilled={{.State.OOMKilled}} ExitCode={{.State.ExitCode}}' wyoming-whisper
docker inspect --format 'OOMKilled={{.State.OOMKilled}} ExitCode={{.State.ExitCode}}' wyoming-piper
docker stats --no-stream wyoming-whisper wyoming-piper
```

First startup needs internet access and disk space to download the model and
voice. The listeners may not open until downloads and model loading finish.
Each service's Compose healthcheck opens its Wyoming port every 30 seconds,
with a 10-second timeout, three retries and a five-minute startup grace period. A slow
first download can outlast that grace; watch the logs before diagnosing a
failure. Docker health status alone does not restart an unhealthy container.

If startup fails, check logs for download/DNS errors, full storage, or `/data`
permission errors. Verify both `.onnx` and `.onnx.json` files exist for Piper's
voice after an interrupted download. For OOM kills or slow Whisper responses,
try `base-int8` before increasing limits on this shared host. For refused or
timed-out LAN connections, check container health, the host/IP, port conflicts,
and firewall access from Home Assistant. TCP success only proves connectivity;
finish with a spoken Assist request to verify transcription and synthesis.
