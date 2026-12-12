set shell := ["zsh", "-cu"]

beelink := "beelink"
beelink_app_dir := "/srv/docker/townhaus-caddy"

# List available recipes.
default:
    @just --list

# Create the Townhaus Infra workspace in the current Herdr session.
herdr:
    python3 scripts/herdr-setup.py

# Create a worktree for a branch (new ones start from origin/main), local config linked in.
worktree branch path="":
    #!/usr/bin/env bash
    set -euo pipefail
    path="{{path}}"
    [[ -n "$path" ]] || path="../townhaus-caddy-$(echo '{{branch}}' | tr '/' '-')"
    git fetch -q origin
    if git show-ref -q --verify "refs/heads/{{branch}}"; then
      git worktree add "$path" "{{branch}}"
    elif git show-ref -q --verify "refs/remotes/origin/{{branch}}"; then
      git worktree add --track -b "{{branch}}" "$path" "origin/{{branch}}"
    else
      git worktree add -b "{{branch}}" "$path" origin/main
    fi
    scripts/worktree-local-config.sh "$path"

# Symlink local-only config (.worktreeinclude) into the worktree you run it from.
link-local-config:
    scripts/worktree-local-config.sh "{{invocation_directory()}}"

# Install Python packages required by Ansible collections (uses mise Python from host_vars/localhost.yml).
pip-deps:
    mise which python3 | xargs -I{} sh -c '"$1" -m pip uninstall -y uptime-kuma-api' sh {} || true
    mise which python3 | xargs -I{} sh -c '"$1" -m pip install uptime-kuma-api2==2.9.0' sh {}

# Install required Ansible collections and Python packages.
dependencies:
    ansible-galaxy collection install -r ansible/requirements.yml
    just pip-deps

# Validate every Ansible playbook without contacting a host.
syntax-check:
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/ups.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/deploy.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/deploy-groovenet.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/deploy-now-playing.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/deploy-handbook.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/deploy-vinyl-live.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/beelink.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/groovenet_backup_disk.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/upgrade_adguard.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/beszel_systems.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/aswitch.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/aswitch_airplay.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/aswitch_ingest.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/audio_capture.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/aswitch_recordings.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/aswitch_wifi.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/pi_cam.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/beszel_agents.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/tailscale.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/upgrade_beelink_trixie.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/motd.yml
    ansible-playbook --syntax-check -i ansible/inventory.ini.example ansible/playbooks/uptime_kuma.yml
    ansible-playbook --syntax-check -i ansible/inventory.opnsense.ini.example ansible/playbooks/opnsense_beszel.yml

# Run repository validation checks.
check:
    just syntax-check
    just lint
    just test-groovenet-deploy
    just test-groovenet-backup-disk
    just test-adguard-upgrade
    just test-opnsense-beszel
    just test-shairport-dac-wake
    git diff --check

# Lint Ansible content. Use `pre-commit install` once to run this automatically before commits.
lint:
    ansible-lint ansible/

# Apply Ansible lint's available automatic fixes.
lint-fix:
    ansible-lint --fix ansible/

# Deploy the Docker Compose stack to beelink.
deploy-stack:
    ansible-playbook ansible/deploy.yml --ask-become-pass

# Build and publish the handbook to the internal Caddy site.
[positional-arguments]
deploy-handbook *args:
    #!/usr/bin/env bash
    set -euo pipefail
    build_dir=$(mktemp -d)
    trap 'rm -rf -- "$build_dir"' EXIT
    uvx zensical@0.1.6 build --clean
    COPYFILE_DISABLE=1 tar -czf "$build_dir/handbook.tar.gz" -C site .
    ansible-playbook ansible/deploy-handbook.yml -e "handbook_archive=$build_dir/handbook.tar.gz" "$@"

# Test GrooveNET player preservation without contacting hosts or Docker.
test-groovenet-deploy:
    python3 scripts/test-groovenet-deploy.py

# Exercise local backup mount guards offline, without formatting or writing disks.
test-groovenet-backup-disk:
    python3 scripts/test-groovenet-backup-disk.py

# Exercise AdGuard upgrade and rollback offline with fake Docker and DNS.
test-adguard-upgrade:
    python3 scripts/test-adguard-upgrade.py

# Plan with --check; apply only during an explicitly confirmed maintenance window.
[positional-arguments]
upgrade-adguard *args:
    ansible-playbook ansible/playbooks/upgrade_adguard.yml "$@"

# Restore both AdGuard volumes and the old image from a saved recovery point.
[positional-arguments]
rollback-adguard backup *args:
    ansible-playbook ansible/playbooks/upgrade_adguard.yml -e adguard_upgrade_action=rollback -e 'adguard_upgrade_backup={{backup}}' "$@"

# Test the Shairport DAC wake hook without MQTT, ALSA or a Pi.
test-shairport-dac-wake:
    python3 scripts/test-shairport-dac-wake.py

# Exercise native OPNsense guards and lifecycle artifacts entirely offline.
test-opnsense-beszel:
    python3 scripts/test-opnsense-beszel.py

# Explicit future deployment only; never included in `deploy` or Linux plays.
[positional-arguments]
configure-opnsense-beszel *args:
    ansible-playbook -i ansible/inventory.opnsense.ini ansible/playbooks/opnsense_beszel.yml "$@"

# Deploy the GrooveNET stack to beelink at the pinned tag, or override: `just deploy-groovenet v0.1.5`.
deploy-groovenet version="":
    ansible-playbook ansible/deploy-groovenet.yml {{ if version == "" { "" } else { "-e groovenet_image_tag=" + version } }}

# Configure only the local backup disk. Review --check --diff before applying.
[positional-arguments]
deploy-groovenet-backup-disk *args:
    ansible-playbook ansible/playbooks/groovenet_backup_disk.yml "$@"

# Deploy PVR Analog from its configured revision, or override with a SHA / tag.
[positional-arguments]
deploy-now-playing ref="":
    #!/usr/bin/env zsh
    set -eu
    deploy_args=(ansible/deploy-now-playing.yml --ask-become-pass)
    if [[ -n "$1" ]]; then
        deploy_args+=(-e "now_playing_source_ref=$1")
    fi
    ansible-playbook "${deploy_args[@]}"

# Deploy on-demand live audio and its Home Assistant MQTT controls.
deploy-vinyl-live:
    ansible-playbook ansible/deploy-vinyl-live.yml --ask-become-pass

# Show the PVR Analog service status on beelink.
status-now-playing:
    ssh {{ beelink }} "cd /srv/docker/now-playing && docker compose -p now-playing ps"

# Follow PVR Analog logs on beelink.
logs-now-playing:
    ssh -t {{ beelink }} "cd /srv/docker/now-playing && docker compose -p now-playing logs -f --tail=100 now-playing"

# Apply beelink host roles, including backup timers and service configuration.
configure-beelink:
    ansible-playbook ansible/playbooks/beelink.yml --ask-become-pass

# Upgrade only existing Linux Beszel agents; OPNsense is intentionally excluded.
[positional-arguments]
update-beszel-agents *args:
    #!/usr/bin/env zsh
    set -eu
    inventory=ansible/inventory.ini
    if [[ ! -s "$inventory" ]]; then
        inventory=ansible/inventory.ini.example
        print "Using example inventory ($inventory); create ansible/inventory.ini to override it."
    fi
    if [[ ! -s "$inventory" ]]; then
        print -u2 "No usable Ansible inventory found."
        exit 2
    fi
    ansible-playbook -i "$inventory" ansible/playbooks/beszel_agents.yml "$@"

# Upgrade beelink from Debian 12 Bookworm to Debian 13 Trixie (long-running; asks for confirmation).
upgrade-beelink-trixie:
    ansible-playbook ansible/playbooks/upgrade_beelink_trixie.yml --ask-become-pass

# Reconcile the saved Beszel system addresses without restarting agents or the hub.
configure-beszel-systems:
    ansible-playbook ansible/playbooks/beszel_systems.yml

# Apply only the Uptime Kuma monitor and status-page configuration.
configure-uptime-kuma:
    ansible-playbook ansible/playbooks/uptime_kuma.yml

# Deploy and configure the complete beelink stack.
deploy-beelink:
    just deploy-stack
    just configure-beelink

# Deploy all services to aswitch.
deploy-aswitch:
    ansible-playbook ansible/playbooks/aswitch.yml --ask-become-pass

# Apply aswitch's Wi-Fi policy (disabled while using Ethernet).
deploy-aswitch-wifi:
    ansible-playbook ansible/playbooks/aswitch_wifi.yml --ask-become-pass

# Quickly refresh aswitch's Groovenet ingest client, Caddy CA trust, and route.
deploy-aswitch-ingest:
    ansible-playbook ansible/playbooks/aswitch_ingest.yml --ask-become-pass

# Install completed-recording transfers and seven-day local retention.
deploy-aswitch-recordings:
    ansible-playbook ansible/playbooks/aswitch_recordings.yml --ask-become-pass

# Quickly apply Shairport routing changes without running the full Pi playbook.
deploy-aswitch-airplay:
    ansible-playbook ansible/playbooks/aswitch_airplay.yml --ask-become-pass

# Quickly apply Shairport routing and metadata bridge changes on pi-cam only.
deploy-pi-cam-airplay:
    ansible-playbook ansible/playbooks/pi_cam_shairport.yml --ask-become-pass

# Fast deploy for the IR logger service on aswitch.
deploy-ir:
    cd services/aswitch && ASWITCH_USER=saegey ASWITCH_SERVICE=ir_logger.service ./deploy/deploy.sh

# Push the aswitch env file and restart only the IR logger service.
push-ir-env:
    cd services/aswitch && ASWITCH_USER=saegey ASWITCH_ENV_FILE=env/aswitch.env ASWITCH_RESTART_SERVICES=ir_logger.service ./deploy/push_env.sh

# Deploy all services to pi-cam.
deploy-pi-cam:
    ansible-playbook ansible/playbooks/pi_cam.yml --ask-become-pass

# Install and configure Tailscale on both Raspberry Pis.
deploy-tailscale:
    ansible-playbook ansible/playbooks/tailscale.yml --ask-become-pass

# Configure Scarlett capture, GrooveNET, and recording archives on pi-cam.
deploy-pi-cam-capture:
    ansible-playbook ansible/playbooks/audio_capture.yml --limit pi_cam --ask-become-pass

# Refresh capture and archive services on both vinyl sources.
deploy-audio-capture:
    ansible-playbook ansible/playbooks/audio_capture.yml --ask-become-pass

# Deploy all three hosts.
deploy:
    just deploy-beelink
    just deploy-aswitch
    just deploy-pi-cam

# Update only the SSH login banners on all three hosts.
deploy-motd:
    ansible-playbook ansible/playbooks/motd.yml --ask-become-pass

# Start an Immich backup immediately.
immich-backup:
    ssh {{ beelink }} "sudo systemctl start immich-backup.service"

# Run an Immich repository integrity check immediately.
immich-backup-check:
    ssh {{ beelink }} "sudo systemctl start immich-backup-check.service"

# Show Immich backup service and timer status.
immich-backup-status:
    ssh -t {{ beelink }} "sudo systemctl status immich-backup.service --no-pager"
    ssh {{ beelink }} "systemctl list-timers 'immich-backup*' --no-pager"

# Show the latest Immich backup logs.
immich-backup-logs:
    ssh -t {{ beelink }} "sudo journalctl -u immich-backup.service -n 100 --no-pager"

# Follow Immich backup logs.
immich-backup-follow:
    ssh -t {{ beelink }} "sudo journalctl -u immich-backup.service -f"

# Show Docker Compose service status on beelink.
status:
    ssh {{ beelink }} "cd {{ beelink_app_dir }} && docker compose ps"

# Follow a Docker Compose service's logs on beelink, e.g. `just logs immich-server`.
logs service:
    ssh -t {{ beelink }} "cd {{ beelink_app_dir }} && docker compose logs -f --tail=100 {{ service }}"

# Trigger the package-update audit now on every managed Linux host.
check-updates:
    ansible all -i ansible/inventory.ini --become --ask-become-pass -m ansible.builtin.systemd -a "name=package-update-report.service state=started"

# Reload Caddy without restarting its container.
caddy-reload:
    ssh {{ beelink }} "cd {{ beelink_app_dir }} && docker compose exec caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile"

# Mount beelink music library for local GrooveNET dev (macOS).
mount-music:
    sudo mkdir -p /Volumes/music
    sudo mount -t nfs -o resvport,ro beelink.local:/srv/music /Volumes/music

# Unmount beelink music library.
unmount-music:
    sudo umount /Volumes/music

# Show audio services on aswitch.
status-aswitch:
    ssh saegey@aswitch.local "systemctl status camilladsp camillagui shairport-sync aswitch audio_activity --no-pager"

# Show IR logger status on aswitch.
status-ir:
    ssh saegey@aswitch.local "systemctl status pigpiod ir_logger --no-pager"

# Follow IR logger logs on aswitch.
logs-ir:
    ssh -t saegey@aswitch.local "journalctl -u ir_logger.service -f"

# Show audio services on pi-cam.
status-pi-cam:
    ssh saegey@pi-cam.local "systemctl status audio_activity recording-archive.timer camilladsp camillagui shairport-sync dac_status amp_trigger --no-pager"
