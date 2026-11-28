# AdGuard DNS settings

AdGuard Home on the Beelink is the only DNS server for the LAN, Home Assistant
included. The `adguard_dns` role manages two things through the AdGuard API:

- DNS rewrites (`adguard_dns_rewrites` in group_vars), pointing short names and
  `.home.arpa` names at Caddy.
- Upstream, cache and rate-limit settings (`adguard_dns_settings` in
  `ansible/roles/adguard_dns/defaults/main.yml`), applied live through
  `/control/dns_config`. Only the listed keys are sent, and only when one of
  them differs from what AdGuard reports, so re-running the playbook is a no-op.

## Why these settings

On 2026-11-15 Home Assistant logged "Timeout while contacting DNS servers" for
Frigate, NWS and Reolink in short bursts (about 19:13, 19:56 and 20:29 PT).
AdGuard's log showed its plain-UDP queries to 1.1.1.1 / 1.0.0.1 going
unanswered for 20 s at the same moments, and an ESPHome node on the IoT VLAN
dropped at the same times, so the root cause looks like brief stalls at the
gateway. The settings make AdGuard ride those out instead of passing them on:

| Setting | Value | Reason |
|---|---|---|
| `upstream_dns` | Cloudflare and Quad9 DoH | TCP/HTTPS copes with brief packet loss better than single UDP queries. |
| `upstream_mode` | `parallel` | First answer wins; one stalled upstream no longer stalls the lookup. |
| `fallback_dns` | 9.9.9.9, 1.1.1.1 | Last resort when every upstream fails. |
| `cache_optimistic` | `true` | Serves expired entries while upstreams are unreachable. |
| `ratelimit` | `0` | The limit is per /24, so all LAN clients shared 20 queries/s and the excess was dropped silently. |

Apply with the Beelink playbook (`ansible/playbooks/beelink.yml`), which runs
the `adguard_dns` role.

## Upgrade AdGuard to v1.0

Use `ansible/playbooks/upgrade_adguard.yml` instead of a full-stack deploy.
The target image comes from this checkout's `docker-compose.yml`; merge the
reviewed image bump (PR #126 for v1.0.0) and update your checkout first. No
image pin is duplicated in the upgrade playbook. It accepts digest-pinned
v1.0.x targets from an existing v0.107.x/v1.0.x installation; other upgrade
paths require review. If the running image already matches the pin, it verifies
DNS/API access and reports no changes.

Before scheduling the DNS interruption, check any Home Assistant AdGuard
integration: Home Assistant 2026.11 includes the rewritten client library for
the current API. AdGuard v1.0 retains the v0.107 configuration schema but removes
deprecated API endpoints; see the
[AdGuard release notes](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v1.0.0).

Run a read-only plan, then explicitly confirm a maintenance window:

```bash
just upgrade-adguard --check
just upgrade-adguard -e adguard_upgrade_confirm=true
```

Both commands need the existing AdGuard username/password 1Password references
(`adguard_user_ref` / `adguard_pass_ref`) and sudo access to Docker. Secrets are
resolved on the controller, passed only at runtime and never logged. If the
host's sudo lookup causes repeated authentication prompts, reuse the scoped
wrapper pattern from the backup setup:

```bash
TOWNHAUS_BECOME_PASSWORD='op://Homelab/Beelink Sudo/password' \
op run -- just upgrade-adguard \
  -e 'ansible_become_password={{ lookup("ansible.builtin.env", "TOWNHAUS_BECOME_PASSWORD") }}' \
  -e adguard_upgrade_confirm=true
```

Check mode performs authenticated API and TCP/UDP DNS baseline checks and
checks the deployed Compose model against the running container. It does not
pull images, create backups, run validation containers, stop services or change
the deployment. The real run:

1. Locks the maintenance workflow and pulls the target image while DNS is up.
2. Checks free space, copies both named volumes into a private recovery directory,
   and runs the target's `--check-config` with an explicit config path against
   those disposable copies. The validation container has no network access or
   published ports and cannot write to the live volumes.
3. Stops only `adguardhome`, archives both volumes consistently, checks the
   archive and records its SHA-256, the old image ID, API baseline and Compose
   file. No other service is stopped or recreated.
4. Changes only the deployed AdGuard image line and recreates that service with
   `--no-deps --no-build --pull never`. It preserves the deployed `.env`.
5. Requires the expected running version, unchanged protection/DNS settings and
   rewrites, and successful public/local DNS queries over both UDP and TCP.

Recovery points are root-only directories under `/var/backups/adguard` by
default (`adguard_upgrade_backup_root` overrides it). They contain credentials
and DNS data inside the volume archive: retain them securely. A local tag
`townhaus-adguard-rollback:<recovery-point>` retains the old image. Backups and
image tags are not automatically pruned.

A startup or verification failure restores both volumes and the original
Compose file, starts the retained old image, and verifies it. A backup failure
restarts the unchanged old container. The upgrade still exits unsuccessfully
after automatic recovery, so investigate its output. If Docker or disk access
prevents recovery, the output identifies the recovery directory; DNS may remain
down and requires operator intervention.

To roll back later, use the exact recovery directory printed by the upgrade:

```bash
just rollback-adguard /var/backups/adguard/<recovery-point> \
  -e adguard_upgrade_confirm=true
```

Manual rollback verifies the archive checksum, image availability, deployment
identity and absence of later Compose or `.env` edits before stopping DNS. It discards
AdGuard settings and query-history changes made since the snapshot. It does not
revert the image pin in Git: revert the image bump too before a future deploy.
Check mode is not supported for rollback.

Defaults check `groovenet.home.arpa` against `adguard_dns_answer`, plus public
resolution of `example.com`, via local port 53 (or configured
`ADGUARD_DNS_PORT`). Override `adguard_upgrade_local_name` and
`adguard_upgrade_local_answer` for a different representative local rewrite.
The API uses `adguard_admin_port` (default 3080). Avoid simultaneous UI edits
or other deployment tools during maintenance; the lock protects only this workflow.

Run `just test-adguard-upgrade` for offline success, failure and rollback tests.

## Streamer host names

Direct host records resolve to the Pis for SSH, Ansible, and Uptime Kuma:

| Hostname | Address |
|---|---|
| `aswitch.host.home.arpa` | `192.168.2.176` (Ethernet) |
| `pi-cam.host.home.arpa` | `192.168.2.171` |

Connect with `ssh saegey@aswitch.host.home.arpa` or
`ssh saegey@pi-cam.host.home.arpa` from clients using AdGuard for DNS.
The existing `aswitch.home.arpa` and `pi-cam.home.arpa` service names still
point at Caddy. Keep the host addresses reserved in DHCP; after an address
change, update the direct host record rather than each monitor or SSH command.
