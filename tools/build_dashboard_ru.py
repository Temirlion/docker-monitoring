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
        "0": {"text": "нет ответа", "color": "red"},
        "1": {"text": "отвечает", "color": "green"}}}]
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

# ---------- Блок 1: ноутбук ----------
row("Ноутбук: обзор", 0)
online = [{"type": "value", "options": {"0": {"text": "НЕТ", "color": "red"},
                                         "1": {"text": "Есть", "color": "green"}}}]
stat("Интернет", 'max(probe_success{job="internet_tcp"})', 0, 1, 4,
     thresholds=th(("red", None), ("green", 1)), mappings=online,
     desc="Есть, если отвечает хотя бы один из 4 адресов")
stat("Адресов отвечает (из 4)", 'sum(probe_success{job="internet_tcp"})', 4, 1, 4,
     thresholds=th(("red", None), ("yellow", 1), ("green", 4)),
     desc="1-3: связь есть, но часть адресов недоступна")
stat("Аптайм", "time() - node_boot_time_seconds", 8, 1, 4, unit="s", desc="Время с последней загрузки")
stat("CPU, %", '100 - avg(rate(node_cpu_seconds_total{mode="idle"}[%s])) * 100' % RI, 12, 1, 4,
     unit="percent", thresholds=PCT, decimals=1, desc="Жёлтый от 70%, красный от 90%")
stat("Память, %", "100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)", 16, 1, 4,
     unit="percent", thresholds=PCT_HI, decimals=1, desc="Жёлтый от 80%, красный от 90%")
stat("Диск /, %",
     'max(100 * (1 - node_filesystem_avail_bytes{mountpoint="/",%s} / node_filesystem_size_bytes{mountpoint="/",%s}))' % (FS, FS),
     20, 1, 4, unit="percent", thresholds=PCT_HI, decimals=1, desc="Жёлтый от 80%, красный от 90%")

series("Загрузка CPU, %",
       [('100 - avg(rate(node_cpu_seconds_total{mode="idle"}[%s])) * 100' % RI, "CPU")],
       0, 5, 12, unit="percent", vmin=0, vmax=100)
series("Оперативная память",
       [("node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes", "Использовано"),
        ("node_memory_MemTotal_bytes", "Всего")],
       12, 5, 12, unit="bytes", vmin=0)
series("Диски: занято, %",
       [('100 * (1 - node_filesystem_avail_bytes{%s} / node_filesystem_size_bytes{%s})' % (FS, FS), "{{mountpoint}}")],
       0, 13, 8, unit="percent", vmin=0, vmax=100)
series("Сеть ноутбука, байт/с",
       [('sum(rate(node_network_receive_bytes_total{%s}[%s]))' % (NIC, RI), "Приём"),
        ('sum(rate(node_network_transmit_bytes_total{%s}[%s]))' % (NIC, RI), "Передача")],
       8, 13, 8, unit="Bps", vmin=0)
series("Температура, °C", [("max by (chip) (node_hwmon_temp_celsius)", "{{chip}}")],
       16, 13, 8, unit="celsius")
timeline("Интернет: доступность адресов", 'probe_success{job="internet_tcp"}', "{{instance}}", 0, 21, 12,
         desc="TCP-соединение на порт 443")
series("Интернет: задержка ICMP",
       [('probe_icmp_duration_seconds{job="internet_icmp",phase="rtt"} and on(instance) (probe_success{job="internet_icmp"} == 1)', "{{instance}}")],
       12, 21, 12, unit="s", vmin=0)

# ---------- Блок 2: контейнеры ----------
row("Docker-контейнеры", 29)
stat("Запущено контейнеров", 'count((time() - container_last_seen{name!=""}) < 60)', 0, 30, 6,
     desc="Контейнеры, замеченные cAdvisor за последнюю минуту")
stat("CPU контейнеров, % ядра", 'sum(rate(container_cpu_usage_seconds_total{name!=""}[%s])) * 100' % RI,
     6, 30, 6, unit="percent", decimals=1, desc="100% = одно полностью занятое ядро")
stat("Память контейнеров", 'sum(container_memory_working_set_bytes{name!=""})', 12, 30, 6, unit="bytes")
stat("Сеть контейнеров, байт/с",
     'sum(rate(container_network_receive_bytes_total{name!="",name!="monitoring-node-exporter-1"}[%s])) + sum(rate(container_network_transmit_bytes_total{name!="",name!="monitoring-node-exporter-1"}[%s]))' % (RI, RI),
     18, 30, 6, unit="Bps")

series("CPU по контейнерам, % ядра",
       [('sum by (name) (rate(container_cpu_usage_seconds_total{name=~"$container"}[%s])) * 100' % RI, "{{name}}")],
       0, 34, 12, unit="percent", vmin=0)
series("Память по контейнерам",
       [('container_memory_working_set_bytes{name=~"$container"}', "{{name}}")],
       12, 34, 12, unit="bytes", vmin=0)
series("Сеть: приём по контейнерам, байт/с",
       [('sum by (name) (rate(container_network_receive_bytes_total{name=~"$container",name!="monitoring-node-exporter-1"}[%s]))' % RI, "{{name}}")],
       0, 42, 12, unit="Bps", vmin=0)
series("Сеть: передача по контейнерам, байт/с",
       [('sum by (name) (rate(container_network_transmit_bytes_total{name=~"$container",name!="monitoring-node-exporter-1"}[%s]))' % RI, "{{name}}")],
       12, 42, 12, unit="Bps", vmin=0)


def over(field, name, unit, decimals=None):
    props = [{"id": "displayName", "value": name}, {"id": "unit", "value": unit}]
    if decimals is not None:
        props.append({"id": "decimals", "value": decimals})
    return {"matcher": {"id": "byName", "options": field}, "properties": props}


panels.append({
    "id": nid(), "type": "table", "title": "Контейнеры: сейчас", "datasource": DS,
    "description": "Время работы сбрасывается при перезапуске контейнера",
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
                    "overrides": [over("Value #A", "CPU, % ядра", "percent", 1),
                                  over("Value #B", "Память", "bytes"),
                                  over("Value #C", "Работает", "s")]},
    "options": {"showHeader": True}})

variable = {
    "name": "container", "label": "Контейнер", "type": "query", "datasource": DS,
    "query": {"query": 'label_values(container_last_seen{name!=""}, name)', "refId": "v"},
    "refresh": 2, "multi": True, "includeAll": True, "allValue": ".+", "sort": 1,
    "current": {"selected": True, "text": ["All"], "value": ["$__all"]}}

dashboard = {
    "uid": "docker-host-overview", "title": "Ноутбук и Docker: обзор", "tags": ["monitoring"],
    "timezone": "browser", "schemaVersion": 39, "version": 1, "editable": True, "refresh": "30s",
    "time": {"from": "now-1h", "to": "now"},
    "timepicker": {"time_options": ["15m", "1h", "6h", "24h", "7d"],
                   "refresh_intervals": ["15s", "30s", "1m", "5m"]},
    "templating": {"list": [variable]}, "panels": panels}

with open("grafana/dashboards/overview.json", "w", encoding="utf-8") as f:
    json.dump(dashboard, f, ensure_ascii=False, indent=2)
print("Готово: grafana/dashboards/overview.json, панелей:", len(panels))
