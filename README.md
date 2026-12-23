# Docker & Host Monitoring Stack

A self-hosted monitoring stack for a Linux host and its Docker containers, deployed with one `docker compose up -d`. Prometheus collects metrics, Grafana shows them on a ready-made dashboard that is provisioned from code, and a blackbox probe checks internet availability against four independent targets.

Built and tested on a Linux laptop (Ubuntu Server 20.04, Docker Engine 28.0.2, Docker Compose v2.34.0, kernel 5.4), monitoring the host and a real 6-container application running 24/7.

## Screenshots

![Laptop overview](docs/screenshots/01-laptop-overview.png)
![Internet availability and latency](docs/screenshots/02-internet.png)
![Docker containers](docs/screenshots/03-containers.png)

## What you get

**Laptop: overview**
- Internet status (UP/DOWN) and how many of the 4 probe targets respond
- Host uptime, CPU %, memory %, root disk %
- Time series: CPU load, memory, disk usage per mount point, network throughput, temperature sensors
- Internet target availability timeline and ICMP latency per target

**Docker containers**
- Running containers, total container CPU, memory and network
- CPU, memory and network (receive/transmit) per container
- Table with current CPU, memory and uptime per container
- A **Container** filter (multi-select) at the top of the dashboard

Color thresholds: CPU yellow from 70% / red from 90%; memory and disk yellow from 80% / red from 90%; internet UP/DOWN; probe targets red at 0, yellow at 1-3, green at 4.

Time range: Prometheus keeps 15 days of data, so the dashboard time picker works for 15 minutes, 1 hour, 6 hours, 24 hours and 7 days.

## Architecture

```mermaid
flowchart LR
  subgraph HOST[Linux host]
    C[Docker containers] --> CA[cAdvisor]
    OS[Host OS] --> NE[node-exporter]
  end
  BB[blackbox-exporter] --> NET[Internet targets]
  P[Prometheus] -->|scrape| CA
  P -->|scrape| NE
  P -->|scrape| BB
  G[Grafana] -->|queries| P
  U[You] --> G
```

| Component | Purpose |
|---|---|
| cAdvisor | per-container CPU, memory, network and uptime (Docker containers only) |
| node-exporter | host metrics: CPU, memory, disks, network, uptime, temperatures |
| blackbox-exporter | ICMP and TCP:443 probes to 8.8.8.8, 1.1.1.1, 9.9.9.9, 208.67.222.222 |
| Prometheus | scrapes everything every 15 s, keeps 15 days of data |
| Grafana | dashboards, provisioned from files (no manual setup) |

The internet is considered **up if at least one** target answers, so one unreachable DNS provider does not raise a false alarm. Two probe types are used because some networks block ICMP while the internet still works.

## Quick start

Requirements: Linux host, Docker Engine and Docker Compose v2, Python 3 (only to regenerate the dashboard).

```bash
git clone <repo-url> docker-monitoring
cd docker-monitoring
cp .env.example .env
nano .env                # set GRAFANA_ADMIN_PASSWORD
docker compose up -d
docker compose ps
```

Open Grafana at `http://localhost:3000` (user `admin`, password from `.env`). The dashboard is in the **Docker Monitoring** folder.

Before the first start, check the Docker bridge address:

```bash
ip -4 addr show docker0
```

node-exporter listens on `172.17.0.1:9100` (see `docker-compose.yml`). If your `docker0` address is different, change `--web.listen-address` accordingly.

Verify that all targets are scraped:

```bash
docker compose exec prometheus wget -qO- 'http://localhost:9090/api/v1/query?query=up'
```

Every target should report value `"1"` (3 core targets plus 4 ICMP and 4 TCP probes).

If you are not in the `docker` group, prefix the commands with `sudo`.

## Configuration

All settings live in `.env` (template: `.env.example`).

| Variable | Meaning |
|---|---|
| `GRAFANA_ADMIN_PASSWORD` | admin password (required, Compose refuses to start without it) |
| `GRAFANA_BIND` | `127.0.0.1` = local only (default), `0.0.0.0` = reachable from the local network |
| `*_VERSION` | pinned image versions for cAdvisor, Prometheus, Grafana, node-exporter, blackbox-exporter |

## Repository layout

```text
docker-compose.yml                 services, ports, limits, healthchecks
.env.example                       configuration template (copy to .env)
prometheus/prometheus.yml          scrape jobs, including probe relabeling
blackbox/blackbox.yml              ICMP and TCP probe modules
grafana/provisioning/datasources/  Prometheus data source (uid: prometheus)
grafana/provisioning/dashboards/   dashboard provider
grafana/dashboards/overview.json   generated dashboard
tools/build_dashboard.py           generator of overview.json
```

### Changing the dashboard

`overview.json` is generated. Edit `tools/build_dashboard.py` and run:

```bash
python3 tools/build_dashboard.py
```

Grafana reloads the file within about 30 seconds. UI edits are not saved (`allowUiUpdates: false`), so the repository stays the single source of truth.

## Security

What is in place:
- Only Grafana publishes a port. Prometheus, cAdvisor, node-exporter and blackbox-exporter are not reachable from outside the host.
- Grafana is bound to `127.0.0.1` by default. LAN access is an explicit opt-in via `GRAFANA_BIND`.
- The admin password is mandatory, sign-up is disabled, anonymous access is off, usage reporting is off.
- Image versions are pinned; services have memory limits and restart policies.
- Secrets stay out of Git (`.env` is ignored, only `.env.example` is committed).

Known trade-offs:
- cAdvisor runs with `privileged: true`, as its documentation recommends. That is why its port is never published.
- With `GRAFANA_BIND=0.0.0.0` the traffic is plain HTTP. Use it only on a trusted network, and put a reverse proxy with HTTPS in front for anything else.
- Docker applies published ports outside of `ufw` rules, so a port opened this way is reachable from the whole network.

## Operations

```bash
docker compose stop                 # stop all services, keep data
docker compose start                # start them again
docker compose restart prometheus   # reload prometheus.yml
docker compose down                 # remove containers, keep volumes (data)
docker compose down -v              # remove containers AND all data
docker compose pull && docker compose up -d   # update after changing versions in .env
```

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Grafana has no dashboards or data source | the files in `grafana/provisioning/*` are missing or empty; check them, then `docker compose restart grafana` |
| Grafana is reachable only from the host | `GRAFANA_BIND` is `127.0.0.1`; set `0.0.0.0` in `.env` and run `docker compose up -d` |
| cAdvisor image `manifest unknown` | try the tag with a `v` prefix (for example `v0.61.1`) in `.env` |
| node-exporter exits right after start | the address in `--web.listen-address` does not exist on this host; compare with `ip -4 addr show docker0` |
| ICMP probes are `0`, TCP probes are `1` | ICMP is blocked or restricted; check `docker compose logs blackbox-exporter`. TCP probes remain the main availability signal |
| Memory limit warning about swap at startup | harmless: this kernel does not account for swap, so only RAM is limited |
| Temperature panel is empty | the host exposes no hardware sensors to node-exporter |

## Known limitations

- Containers in `network_mode: host` (node-exporter here) report the host's network through cAdvisor. They are excluded from the container network panels to avoid counting traffic twice. Host traffic is shown in the laptop network panel.
- node-exporter uses the host network namespace and a fixed bind address (`172.17.0.1`), which assumes the default Docker bridge.
- The dashboard tracks Docker containers only (`--docker_only=true` in cAdvisor).

## Roadmap

- Deployment to a cloud VM (AWS EC2) behind a reverse proxy with HTTPS
- Public read-only dashboard access
- Alert rules
