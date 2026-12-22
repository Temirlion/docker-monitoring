import json

DS = {"type": "prometheus", "uid": "prometheus"}
panels = []
counter = 0


def nid():
    global counter
    counter += 1
    return counter


def th(*pairs):
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in pairs]}


GREEN = th(("green", None))
PCT = th(("green", None), ("yellow", 70), ("red", 90))
PCT_HI = th(("green", None), ("yellow", 80), ("red", 90))


def target(expr, ref="A", legend="", instant=False, fmt=None):
    t = {"refId": ref, "datasource": DS, "expr": expr, "legendFormat": legend}
    if instant:
        t["instant"] = True
    if fmt:
        t["format"] = fmt
    return t


def row(title, y):
    panels.append({"id": nid(), "type": "row", "title": title, "collapsed": False,
                   "gridPos": {"x": 0, "y": y, "w": 24, "h": 1}, "panels": []})


def stat(title, expr, x, y, w, unit="none", thresholds=GREEN, mappings=None, decimals=None, desc=""):
    defaults = {"unit": unit, "color": {"mode": "thresholds"},
                "thresholds": thresholds, "mappings": mappings or []}
    if decimals is not None:
        defaults["decimals"] = decimals
    panels.append({
        "id": nid(), "type": "stat", "title": title, "description": desc, "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": 4},
        "targets": [target(expr, instant=True)],
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                    "colorMode": "background", "graphMode": "none", "textMode": "auto"}})


def series(title, queries, x, y, w, unit="short", vmin=None, vmax=None, desc=""):
    defaults = {"unit": unit, "color": {"mode": "palette-classic"},
                "custom": {"lineWidth": 1, "fillOpacity": 10, "showPoints": "never"}}
    if vmin is not None:
        defaults["min"] = vmin
    if vmax is not None:
        defaults["max"] = vmax
    panels.append({
        "id": nid(), "type": "timeseries", "title": title, "description": desc, "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": 8},
        "targets": [target(e, chr(65 + i), legend) for i, (e, legend) in enumerate(queries)],
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
                    "tooltip": {"mode": "multi", "sort": "desc"}}})


def timeline(title, expr, legend, x, y, w, desc=""):
    maps = [{"type": "value", "options": {
        "0": {"text": "no response", "color": "red"},
        "1": {"text": "responding", "color": "green"}}}]
    panels.append({
        "id": nid(), "type": "state-timeline", "title": title, "description": desc, "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": 8},
        "targets": [target(expr, "A", legend)],
        "fieldConfig": {"defaults": {"color": {"mode": "thresholds"}, "thresholds": th(("red", None), ("green", 1)),
                                     "mappings": maps, "custom": {"lineWidth": 0, "fillOpacity": 70}},
                        "overrides": []},
        "options": {"showValue": "auto", "mergeValues": True, "rowHeight": 0.9,
                    "legend": {"showLegend": False}, "tooltip": {"mode": "single"}}})


FS = 'fstype!~"tmpfs|overlay|squashfs|devtmpfs|fuse.*"'
NIC = 'device!~"lo|docker.*|br-.*|veth.*"'
RI = "$__rate_interval"

# ---------- Block 1: laptop ----------
row("Laptop: overview", 0)
online = [{"type": "value", "options": {"0": {"text": "DOWN", "color": "red"},
                                         "1": {"text": "UP", "color": "green"}}}]
stat("Internet", 'max(probe_success{job="internet_tcp"})', 0, 1, 4,
     thresholds=th(("red", None), ("green", 1)), mappings=online,
     desc="Up if at least one of the 4 targets responds")
stat("Targets responding (of 4)", 'sum(probe_success{job="internet_tcp"})', 4, 1, 4,
     thresholds=th(("red", None), ("yellow", 1), ("green", 4)),
     desc="1-3: connection works, but some targets are unreachable")
stat("Uptime", "time() - node_boot_time_seconds", 8, 1, 4, unit="s", desc="Time since last boot")
stat("CPU, %", '100 - avg(rate(node_cpu_seconds_total{mode="idle"}[%s])) * 100' % RI, 12, 1, 4,
     unit="percent", thresholds=PCT, decimals=1, desc="Yellow from 70%, red from 90%")
stat("Memory, %", "100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)", 16, 1, 4,
     unit="percent", thresholds=PCT_HI, decimals=1, desc="Yellow from 80%, red from 90%")
stat("Disk /, %",
     'max(100 * (1 - node_filesystem_avail_bytes{mountpoint="/",%s} / node_filesystem_size_bytes{mountpoint="/",%s}))' % (FS, FS),
     20, 1, 4, unit="percent", thresholds=PCT_HI, decimals=1, desc="Yellow from 80%, red from 90%")

series("CPU load, %",
       [('100 - avg(rate(node_cpu_seconds_total{mode="idle"}[%s])) * 100' % RI, "CPU")],
       0, 5, 12, unit="percent", vmin=0, vmax=100)
series("Memory",
       [("node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes", "Used"),
        ("node_memory_MemTotal_bytes", "Total")],
       12, 5, 12, unit="bytes", vmin=0)
series("Disks: used, %",
       [('100 * (1 - node_filesystem_avail_bytes{%s} / node_filesystem_size_bytes{%s})' % (FS, FS), "{{mountpoint}}")],
       0, 13, 8, unit="percent", vmin=0, vmax=100)
series("Laptop network, bytes/s",
       [('sum(rate(node_network_receive_bytes_total{%s}[%s]))' % (NIC, RI), "Receive"),
        ('sum(rate(node_network_transmit_bytes_total{%s}[%s]))' % (NIC, RI), "Transmit")],
       8, 13, 8, unit="Bps", vmin=0)
series("Temperature, °C", [("max by (chip) (node_hwmon_temp_celsius)", "{{chip}}")],
       16, 13, 8, unit="celsius")
timeline("Internet: target availability", 'probe_success{job="internet_tcp"}', "{{instance}}", 0, 21, 12,
         desc="TCP connection to port 443")
series("Internet: ICMP latency",
       [('probe_icmp_duration_seconds{job="internet_icmp",phase="rtt"} and on(instance) (probe_success{job="internet_icmp"} == 1)', "{{instance}}")],
       12, 21, 12, unit="s", vmin=0)

# ---------- Block 2: containers ----------
row("Docker containers", 29)
stat("Running containers", 'count((time() - container_last_seen{name!=""}) < 60)', 0, 30, 6,
     desc="Containers seen by cAdvisor in the last minute")
stat("Container CPU, % of a core", 'sum(rate(container_cpu_usage_seconds_total{name!=""}[%s])) * 100' % RI,
     6, 30, 6, unit="percent", decimals=1, desc="100% = one fully used core")
stat("Container memory", 'sum(container_memory_working_set_bytes{name!=""})', 12, 30, 6, unit="bytes")
stat("Container network, bytes/s",
     'sum(rate(container_network_receive_bytes_total{name!="",name!="monitoring-node-exporter-1"}[%s])) + sum(rate(container_network_transmit_bytes_total{name!="",name!="monitoring-node-exporter-1"}[%s]))' % (RI, RI),
     18, 30, 6, unit="Bps")

series("CPU by container, % of a core",
       [('sum by (name) (rate(container_cpu_usage_seconds_total{name=~"$container"}[%s])) * 100' % RI, "{{name}}")],
       0, 34, 12, unit="percent", vmin=0)
series("Memory by container",
       [('container_memory_working_set_bytes{name=~"$container"}', "{{name}}")],
       12, 34, 12, unit="bytes", vmin=0)
series("Network: receive by container, bytes/s",
       [('sum by (name) (rate(container_network_receive_bytes_total{name=~"$container",name!="monitoring-node-exporter-1"}[%s]))' % RI, "{{name}}")],
       0, 42, 12, unit="Bps", vmin=0)
series("Network: transmit by container, bytes/s",
       [('sum by (name) (rate(container_network_transmit_bytes_total{name=~"$container",name!="monitoring-node-exporter-1"}[%s]))' % RI, "{{name}}")],
       12, 42, 12, unit="Bps", vmin=0)


def over(field, name, unit, decimals=None):
    props = [{"id": "displayName", "value": name}, {"id": "unit", "value": unit}]
    if decimals is not None:
        props.append({"id": "decimals", "value": decimals})
    return {"matcher": {"id": "byName", "options": field}, "properties": props}


panels.append({
    "id": nid(), "type": "table", "title": "Containers: now", "datasource": DS,
    "description": "Uptime resets when a container restarts",
    "gridPos": {"x": 0, "y": 50, "w": 24, "h": 15},
    "targets": [
        target('sum by (name) (rate(container_cpu_usage_seconds_total{name=~"$container"}[%s])) * 100' % RI,
               "A", instant=True, fmt="table"),
        target('sum by (name) (container_memory_working_set_bytes{name=~"$container"})',
               "B", instant=True, fmt="table"),
        target('max by (name) (time() - container_start_time_seconds{name=~"$container"})',
               "C", instant=True, fmt="table")],
    "transformations": [
        {"id": "joinByField", "options": {"byField": "name", "mode": "outer"}},
        {"id": "organize", "options": {"excludeByName": {"Time": True, "Time 1": True, "Time 2": True, "Time 3": True}}}],
    "fieldConfig": {"defaults": {"custom": {"align": "auto"}},
                    "overrides": [over("Value #A", "CPU, % of a core", "percent", 1),
                                  over("Value #B", "Memory", "bytes"),
                                  over("Value #C", "Uptime", "s")]},
    "options": {"showHeader": True}})

variable = {
    "name": "container", "label": "Container", "type": "query", "datasource": DS,
    "query": {"query": 'label_values(container_last_seen{name!=""}, name)', "refId": "v"},
    "refresh": 2, "multi": True, "includeAll": True, "allValue": ".+", "sort": 1,
    "current": {"selected": True, "text": ["All"], "value": ["$__all"]}}

dashboard = {
    "uid": "docker-host-overview", "title": "Laptop and Docker: overview", "tags": ["monitoring"],
    "timezone": "browser", "schemaVersion": 39, "version": 1, "editable": True, "refresh": "30s",
    "time": {"from": "now-1h", "to": "now"},
    "timepicker": {"time_options": ["15m", "1h", "6h", "24h", "7d"],
                   "refresh_intervals": ["15s", "30s", "1m", "5m"]},
    "templating": {"list": [variable]}, "panels": panels}

with open("grafana/dashboards/overview.json", "w", encoding="utf-8") as f:
    json.dump(dashboard, f, ensure_ascii=False, indent=2)
print("Done: grafana/dashboards/overview.json, panels:", len(panels))
