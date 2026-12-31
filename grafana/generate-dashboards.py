import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dashboards"
DS = {"type": "influxdb", "uid": "dfg2i6c4n4yrke"}
B = 'from(bucket: "bonsai-data")'
TZ = 'import "timezone"\n\noption location = timezone.location(name: "Europe/Madrid")\n\n'


def _current_sensors():
    zones = json.loads((ROOT.parent / "manifests" / "zones.json").read_text())["zones"]
    cal = {}
    measurement = {}
    for z in zones:
        key = z["name"].removeprefix("Bonsai ").lower()
        latest = max(z["calibrations"], key=lambda c: c["valid_from"])
        cal[key] = (latest["v40"], latest["v100"])
        measurement[key] = latest.get("moisture_voltage_measurement", z["moisture_voltage_measurement"])
    return cal, measurement


CAL, MOISTURE_MEASUREMENT = _current_sensors()

_next_id = [0]


def nid():
    _next_id[0] += 1
    return _next_id[0]


def t(query, ref="A", hide=False):
    d = {"datasource": DS, "query": query, "refId": ref}
    if hide:
        d["hide"] = True
    return d


def thresholds(*steps, mode="absolute"):
    out = []
    for i, (color, value) in enumerate(steps):
        out.append({"color": color, "value": None if i == 0 else value})
    return {"mode": mode, "steps": out}


def name_override(ref, name, extra=None):
    props = [{"id": "displayName", "value": name}]
    for k, v in (extra or {}).items():
        props.append({"id": k, "value": v})
    return {"matcher": {"id": "byFrameRefID", "options": ref}, "properties": props}


def row(title, y, repeat=None):
    p = {"type": "row", "title": title, "collapsed": False, "id": nid(),
         "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "panels": []}
    if repeat:
        p["repeat"] = repeat
    return p


def base(kind, title, pos, targets, unit=None, th=None, overrides=None, mappings=None,
         description=None, extra_defaults=None):
    defaults = {"color": {"mode": "thresholds"}, "mappings": mappings or [],
                "thresholds": th or thresholds(("green", None))}
    if unit:
        defaults["unit"] = unit
    defaults.update(extra_defaults or {})
    p = {"type": kind, "title": title, "id": nid(), "datasource": DS,
         "gridPos": dict(zip("xywh", pos)), "targets": targets,
         "fieldConfig": {"defaults": defaults, "overrides": overrides or []},
         "pluginVersion": "11.3.1"}
    if description:
        p["description"] = description
    return p


def stat(title, pos, targets, fields="", calc="lastNotNull", text_mode="value", graph="none",
         **kw):
    p = base("stat", title, pos, targets, **kw)
    p["options"] = {"colorMode": "value", "graphMode": graph, "justifyMode": "center",
                    "orientation": "auto", "textMode": text_mode, "wideLayout": True,
                    "showPercentChange": False,
                    "reduceOptions": {"calcs": [calc], "fields": fields, "values": False}}
    return p


def bargauge(title, pos, targets, **kw):
    p = base("bargauge", title, pos, targets, **kw)
    p["options"] = {"displayMode": "lcd", "orientation": "horizontal", "showUnfilled": True,
                    "valueMode": "color", "namePlacement": "left", "sizing": "auto",
                    "minVizHeight": 16, "minVizWidth": 8, "maxVizHeight": 300,
                    "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}}
    return p


def gauge(title, pos, targets, **kw):
    p = base("gauge", title, pos, targets, **kw)
    p["options"] = {"showThresholdLabels": False, "showThresholdMarkers": True, "sizing": "auto",
                    "minVizHeight": 75, "minVizWidth": 75, "orientation": "auto",
                    "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}}
    return p


def timeseries(title, pos, targets, unit=None, draw="line", fill=10, stacking="none",
               threshold_style="off", th=None, legend=True, time_shift=None, time_from=None,
               points="never", **kw):
    custom = {"drawStyle": draw, "lineWidth": 1 if draw != "points" else 0,
              "fillOpacity": fill if draw != "bars" else 80, "gradientMode": "none",
              "lineInterpolation": "smooth" if draw == "line" else "linear",
              "pointSize": 5, "showPoints": points, "spanNulls": False,
              "axisPlacement": "auto", "axisBorderShow": False, "axisCenteredZero": False,
              "axisColorMode": "text", "axisLabel": "", "barAlignment": 0,
              "barWidthFactor": 0.8, "insertNulls": False,
              "scaleDistribution": {"type": "linear"},
              "hideFrom": {"legend": False, "tooltip": False, "viz": False},
              "stacking": {"group": "A", "mode": stacking},
              "thresholdsStyle": {"mode": threshold_style}}
    ed = kw.pop("extra_defaults", {})
    p = base("timeseries", title, pos, targets, unit=unit, th=th,
             extra_defaults={"custom": custom, **ed}, **kw)
    if "color" not in ed:
        p["fieldConfig"]["defaults"]["color"] = {"mode": "palette-classic"}
    p["options"] = {"legend": {"calcs": [], "displayMode": "list", "placement": "bottom",
                               "showLegend": legend},
                    "tooltip": {"mode": "multi", "sort": "none"}}
    if time_from:
        p["timeFrom"] = time_from
    if time_shift:
        p["timeShift"] = time_shift
    return p


def barchart(title, pos, targets, unit=None, x_field=None, stacking="none", show_value="auto",
             legend=True, rotation=0, **kw):
    custom = {"axisBorderShow": False, "axisCenteredZero": False, "axisColorMode": "text",
              "axisLabel": "", "axisPlacement": "auto", "fillOpacity": 80,
              "gradientMode": "none", "lineWidth": 1,
              "hideFrom": {"legend": False, "tooltip": False, "viz": False},
              "scaleDistribution": {"type": "linear"}, "thresholdsStyle": {"mode": "off"}}
    p = base("barchart", title, pos, targets, unit=unit, extra_defaults={"custom": custom, **kw.pop("extra_defaults", {})}, **kw)
    p["fieldConfig"]["defaults"]["color"] = {"mode": "palette-classic"}
    p["options"] = {"barRadius": 0.05, "barWidth": 0.9, "fullHighlight": False,
                    "groupWidth": 0.7, "orientation": "auto", "showValue": show_value,
                    "stacking": stacking, "xTickLabelRotation": rotation,
                    "xTickLabelSpacing": 0,
                    "legend": {"calcs": [], "displayMode": "list", "placement": "bottom",
                               "showLegend": legend},
                    "tooltip": {"mode": "multi", "sort": "none"}}
    if x_field:
        p["options"]["xField"] = x_field
    return p


def table(title, pos, targets, overrides=None, sort_by=None):
    p = base("table", title, pos, targets, overrides=overrides)
    p["fieldConfig"]["defaults"]["custom"] = {"align": "auto", "cellOptions": {"type": "auto"},
                                              "inspect": False}
    p["options"] = {"cellHeight": "sm", "showHeader": True,
                    "footer": {"show": False, "countRows": False, "fields": "",
                               "reducer": ["sum"]}}
    if sort_by:
        p["options"]["sortBy"] = sort_by
    return p


def state_timeline(title, pos, targets, mappings):
    p = base("state-timeline", title, pos, targets, mappings=mappings)
    p["fieldConfig"]["defaults"]["custom"] = {"fillOpacity": 70, "lineWidth": 0,
                                              "spanNulls": False, "insertNulls": False,
                                              "hideFrom": {"legend": False, "tooltip": False,
                                                           "viz": False}}
    p["options"] = {"alignValue": "center", "mergeValues": True, "rowHeight": 0.8,
                    "showValue": "auto",
                    "legend": {"displayMode": "list", "placement": "bottom",
                               "showLegend": False},
                    "tooltip": {"mode": "single", "sort": "none"}}
    return p


def moisture_flux(measurement_expr, v40, v100, start, stop=None, tail=""):
    rng = f"start: {start}" + (f", stop: {stop}" if stop else "")
    return (
        f"v40 = {v40}\nv100 = {v100}\n\n"
        f"{B}\n  |> range({rng})\n"
        f'  |> filter(fn: (r) => r._measurement == {measurement_expr})\n'
        '  |> filter(fn: (r) => r._field == "value")\n'
        "  |> filter(fn: (r) => r._value >= 0.5 and r._value <= 3.3)\n"
        "  |> map(fn: (r) => ({r with _value: 100.0 - (r._value - v100) * 60.0 / (v40 - v100)}))\n"
        + tail
    )


def zone_moisture_flux(start, stop=None, tail=""):
    cal = (
        f'v40 = if "${{zone}}" == "big" then {CAL["big"][0]} else {CAL["small"][0]}\n'
        f'v100 = if "${{zone}}" == "big" then {CAL["big"][1]} else {CAL["small"][1]}\n'
        f'measurement = if "${{zone}}" == "big" then "{MOISTURE_MEASUREMENT["big"]}" '
        f'else "{MOISTURE_MEASUREMENT["small"]}"\n\n'
    )
    q = moisture_flux("measurement", 0, 0, start, stop, tail)
    return cal + q.split("\n\n", 1)[1]


MOISTURE_TH = thresholds(("purple", None), ("red", -30), ("orange", 15), ("yellow", 40),
                         ("green", 60), ("blue", 100))
SOIL_TEMP_TH = thresholds(("purple", None), ("blue", 5), ("green", 10), ("#EAB839", 15),
                          ("orange", 25), ("red", 30))
AIR_TEMP_TH = thresholds(("blue", None), ("purple", 5), ("green", 10), ("#EAB839", 25),
                         ("orange", 28), ("red", 35))
HUM_TH = thresholds(("red", None), ("orange", 30), ("green", 50), ("blue", 70),
                    ("purple", 85))
ROOT_MAPPINGS = [{"type": "value", "options": {
    "0": {"color": "dark-blue", "index": 0, "text": "Inactive ❄️"},
    "1": {"color": "yellow", "index": 1, "text": "Low activity 🌱"},
    "2": {"color": "dark-green", "index": 2, "text": "Active 🌿"},
    "3": {"color": "orange", "index": 3, "text": "Moderate stress 🥵"},
    "4": {"color": "red", "index": 4, "text": "Stress 🔥"}}}]
DRYING_MAPPINGS = [
    {"type": "range", "options": {"from": lo, "to": hi,
                                  "result": {"color": c, "index": i, "text": txt}}}
    for i, (lo, hi, c, txt) in enumerate([
        (0, 0.2, "green", "💧 Very low"), (0.2, 0.4, "green", "🌿 Low"),
        (0.4, 0.6, "yellow", "🌤️ Normal"), (0.6, 0.8, "orange", "☀️ High"),
        (0.8, 1, "red", "🔥 Very high")])]
RAIN_MAPPINGS = [{"type": "value", "options": {
    "1": {"color": "dark-blue", "index": 0, "text": "Raining 🌧️"},
    "0": {"color": "green", "index": 1, "text": "Dry"}}}]


def forecast(field, start="v.timeRangeStart", stop="v.timeRangeStop", tail=""):
    return (f"{B}\n  |> range(start: {start}, stop: {stop})\n"
            '  |> filter(fn: (r) => r._measurement == "forecast_v2")\n'
            f'  |> filter(fn: (r) => r._field == "{field}")\n' + tail)


def weather(field, start="v.timeRangeStart", stop="v.timeRangeStop", tail="", prefix=""):
    return (prefix + f"{B}\n  |> range(start: {start}, stop: {stop})\n"
            '  |> filter(fn: (r) => r._measurement == "weather")\n'
            f'  |> filter(fn: (r) => r._field == "{field}")\n' + tail)


def tomorrow(field, fn):
    return ('import "date"\n' + TZ
            + forecast(field, "date.add(d: 1d, to: today())", "date.add(d: 2d, to: today())",
                       f"  |> {fn}()"))


WEEK = 'import "experimental/date/boundaries"\n' + TZ + "week = boundaries.week()\n\n"

ANNOTATIONS = {"list": [
    {"builtIn": 1, "datasource": {"type": "grafana", "uid": "-- Grafana --"}, "enable": True,
     "hide": True, "iconColor": "rgba(0, 211, 255, 1)", "name": "Annotations & Alerts",
     "type": "dashboard"},
    {"datasource": DS, "enable": True, "hide": False, "iconColor": "blue", "name": "Waterings",
     "target": {"refId": "Anno", "query": (
         f"{B}\n  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)\n"
         '  |> filter(fn: (r) => r._measurement == "logs")\n'
         '  |> filter(fn: (r) => r._field == "seconds")\n'
         '  |> map(fn: (r) => ({_time: r._time, text: "💧 " + r.zone + ": " + string(v: r._value) + " s", tags: r.zone}))\n'
         "  |> group()")}},
    {"datasource": DS, "enable": True, "hide": False, "iconColor": "purple",
     "name": "Model trainings",
     "target": {"refId": "Anno", "query": (
         f"{B}\n  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)\n"
         '  |> filter(fn: (r) => r._measurement == "model_training")\n'
         '  |> filter(fn: (r) => r._field == "trained")\n'
         '  |> map(fn: (r) => ({_time: r._time, text: "🧠 Training " + r.model, tags: r.model}))\n'
         "  |> group()")}},
]}


def dashboard(uid, title, panels, time_from, time_to="now", variables=None, refresh="5m"):
    return {
        "annotations": ANNOTATIONS, "editable": True, "fiscalYearStartMonth": 0,
        "graphTooltip": 1, "id": None, "uid": uid, "title": title,
        "links": [{"asDropdown": False, "icon": "external link", "includeVars": False,
                   "keepTime": False, "tags": ["watersystem"], "targetBlank": False,
                   "title": "Watersystem", "type": "dashboards"}],
        "panels": panels, "preload": False, "refresh": refresh, "schemaVersion": 40,
        "tags": ["watersystem", "bonsai"], "templating": {"list": variables or []},
        "time": {"from": time_from, "to": time_to}, "timepicker": {},
        "timezone": "browser", "version": 1, "weekStart": "monday",
    }


def now_dashboard():
    p = []
    p.append(row("Weather", 0))
    y = 1
    p.append(stat("Open-Meteo now", (0, y, 4, 5),
                  [t(forecast("temperature", "-90m", "now()", "  |> last()"))],
                  unit="celsius", th=AIR_TEMP_TH,
                  description="Real outdoor temperature (Open-Meteo, hourly)."))
    p.append(stat("Cabinet (BME280)", (4, y, 4, 5),
                  [t(weather("temperature", "-2h", "now()", "  |> last()"))],
                  unit="celsius", th=thresholds(("text", None)),
                  description="Raspberry sensor inside the cabinet: reads ~7 °C above the real temperature."))
    p.append(stat("Max tomorrow", (8, y, 4, 5), [t(tomorrow("temperature", "max"))],
                  unit="celsius", th=AIR_TEMP_TH))
    p.append(stat("Rain probability next 24 h", (12, y, 4, 5),
                  [t(forecast("precipitation_probability", "now()", "24h", "  |> max()"))],
                  unit="percent",
                  th=thresholds(("text", None), ("light-blue", 30), ("blue", 60))))
    p.append(stat("Raining now", (16, y, 4, 5),
                  [t(weather("is_raining", "-2h", "now()",
                             "  |> last()\n  |> map(fn: (r) => ({r with _value: if r._value then 1 else 0}))"))],
                  mappings=RAIN_MAPPINGS, th=thresholds(("text", None))))
    p.append(stat("Drying factor now", (20, y, 4, 5),
                  [t(forecast("drying_factor", "-90m", "now()", "  |> last()"))],
                  unit="percentunit", mappings=DRYING_MAPPINGS,
                  th=thresholds(("green", None), ("yellow", 0.4), ("orange", 0.6), ("red", 0.8))))
    y += 5

    p.append(row("Bonsai ${zone}", y, repeat="zone"))
    y += 1
    p.append(stat("Soil moisture", (0, y, 5, 5),
                  [t(zone_moisture_flux("-6h", tail="  |> aggregateWindow(every: 10m, fn: mean, createEmpty: false)"))],
                  unit="percent", th=MOISTURE_TH, graph="area", calc="lastNotNull",
                  extra_defaults={"decimals": 0},
                  description="Calibrated from the voltage exactly as the ML model does (manifests/zones.json). <40 % waters without model, 40–60 % the model decides, >60 % no watering, <−30 % suspicious reading."))
    p.append(stat("Min today", (5, y, 3, 5),
                  [t(TZ + zone_moisture_flux("today()", tail="  |> min()"))],
                  unit="percent", th=MOISTURE_TH, extra_defaults={"decimals": 0}))
    p.append(stat("Last valid reading", (8, y, 3, 5),
                  [t(zone_moisture_flux("-24h", tail="  |> last()\n  |> map(fn: (r) => ({_time: r._time, _value: float(v: uint(v: now()) - uint(v: r._time)) / 1000000000.0}))"))],
                  unit="dtdurations",
                  th=thresholds(("green", None), ("orange", 1200), ("red", 2400)),
                  extra_defaults={"noValue": "Down > 24 h"},
                  description="Without a valid reading in 40 min the zone falls into soil_measure_unavailable."))
    soil_temp = ('  |> filter(fn: (r) => r._measurement == "sensor.bonsai_${zone}_bonsai_${zone}_soil_temperature")\n'
                 '  |> filter(fn: (r) => r._field == "value")\n')
    p.append(stat("Soil temperature", (11, y, 3, 5),
                  [t(f"{B}\n  |> range(start: -1h)\n" + soil_temp + "  |> last()")],
                  unit="celsius", th=SOIL_TEMP_TH))
    p.append(stat("Root activity", (14, y, 3, 5),
                  [t(f"{B}\n  |> range(start: -1h)\n" + soil_temp
                     + "  |> last()\n  |> map(fn: (r) => ({r with _value:\n"
                       "      if r._value < 5.0 then 0\n      else if r._value < 10.0 then 1\n"
                       "      else if r._value <= 25.0 then 2\n      else if r._value <= 30.0 then 3\n"
                       "      else 4\n  }))")],
                  mappings=ROOT_MAPPINGS, th=thresholds(("text", None))))
    logs = (f"{B}\n  |> range(start: -7d)\n"
            '  |> filter(fn: (r) => r._measurement == "logs")\n'
            '  |> filter(fn: (r) => r._field == "seconds")\n'
            '  |> filter(fn: (r) => r.zone == "${zone:text}")\n  |> last()\n')
    p.append(stat("Last watering", (17, y, 4, 5),
                  [t(logs + "  |> map(fn: (r) => ({_time: r._time, _value: float(v: uint(v: now()) - uint(v: r._time)) / 1000000000.0}))", "A"),
                   t(logs + "  |> map(fn: (r) => ({_time: r._time, _value: r._value}))", "B")],
                  unit="dtdurations", th=thresholds(("text", None)), text_mode="value_and_name",
                  extra_defaults={"noValue": "None in 7 days"},
                  overrides=[name_override("A", "Ago"),
                             name_override("B", "Seconds", {"unit": "s"})]))
    p.append(stat("Last skip", (21, y, 3, 5),
                  [t(f"{B}\n  |> range(start: -24h)\n"
                     '  |> filter(fn: (r) => r._measurement == "watering_skipped")\n'
                     '  |> filter(fn: (r) => r._field == "count")\n'
                     '  |> filter(fn: (r) => r.zone == "${zone:text}")\n'
                     "  |> group()\n  |> sort(columns: [\"_time\"])\n  |> last()\n"
                     "  |> map(fn: (r) => ({_time: r._time, reason: r.reason}))")],
                  fields="/^reason$/", th=thresholds(("text", None)),
                  extra_defaults={"noValue": "—"}))
    y += 5
    p.append(timeseries("Soil moisture (24 h)", (0, y, 24, 8),
                        [t(zone_moisture_flux("v.timeRangeStart", "v.timeRangeStop",
                                              "  |> aggregateWindow(every: v.windowPeriod, fn: mean, createEmpty: false)"))],
                        unit="percent", th=thresholds(("red", None), ("transparent", 40),
                                                      ("green", 60)),
                        threshold_style="area", legend=False,
                        overrides=[name_override("A", "Moisture")],
                        time_from="24h"))

    zone_var = {"type": "custom", "name": "zone", "label": "Zone",
                "query": "Bonsai big : big, Bonsai small : small",
                "multi": True, "includeAll": True, "allValue": "", "hide": 0,
                "current": {"selected": True, "text": ["All"], "value": ["$__all"]},
                "options": []}
    return dashboard("watersystem-now", "Bonsais – Now", p, "now-24h", variables=[zone_var],
                     refresh="1m")


def both_zones_moisture(tail):
    out = []
    for i, z in enumerate(["big", "small"]):
        v40, v100 = CAL[z]
        out.append(t(moisture_flux(f'"{MOISTURE_MEASUREMENT[z]}"', v40, v100, "v.timeRangeStart", "v.timeRangeStop", tail),
                     "AB"[i]))
    return out


def watering_dashboard():
    p = []
    y = 0
    p.append(row("Soil and waterings", y))
    y += 1
    p.append(timeseries("Soil moisture (calibrated) with waterings", (0, y, 24, 9),
                        both_zones_moisture("  |> aggregateWindow(every: v.windowPeriod, fn: mean, createEmpty: false)"),
                        unit="percent",
                        th=thresholds(("red", None), ("transparent", 40), ("green", 60)),
                        threshold_style="area",
                        overrides=[name_override("A", "Bonsai big"),
                                   name_override("B", "Bonsai small")],
                        description="Blue markers: waterings (logs). Purple markers: model trainings. Red band <40 %, green band >60 %."))
    y += 9

    p.append(row("Executions", y))
    y += 1
    logs = (f"{B}\n  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)\n"
            '  |> filter(fn: (r) => r._measurement == "logs")\n'
            '  |> filter(fn: (r) => r._field == "seconds")\n')
    p.append(timeseries("Executions (seconds)", (0, y, 12, 8),
                        [t(logs + '  |> group(columns: ["zone"])\n  |> keep(columns: ["_time", "_value", "zone"])')],
                        unit="s", draw="points", points="always",
                        extra_defaults={"displayName": "${__field.labels.zone}"}))
    pivot = ('  |> group()\n  |> pivot(rowKey: ["_time"], columnKey: ["zone"], valueColumn: "_value")\n')
    p.append(barchart("Executions per day", (12, y, 12, 8),
                      [t(TZ + logs + '  |> group(columns: ["zone"])\n'
                         '  |> aggregateWindow(every: 1d, fn: count, createEmpty: true, timeSrc: "_start")\n'
                         + pivot)],
                      unit="none", show_value="auto", rotation=-45))
    y += 8
    p.append(barchart("Watering seconds per day", (0, y, 12, 8),
                      [t(TZ + logs + '  |> group(columns: ["zone"])\n'
                         '  |> aggregateWindow(every: 1d, fn: sum, createEmpty: true, timeSrc: "_start")\n'
                         '  |> toFloat()\n'
                         '  |> fill(column: "_value", value: 0.0)\n' + pivot)],
                      unit="s", rotation=-45,
                      description="Total seconds of water per zone and day (proxy of the volume)."))
    p.append(barchart("Average executions per day, by month (this year)", (12, y, 12, 8),
                      [t('import "date"\n' + TZ
                         + f"{B}\n  |> range(start: date.truncate(t: now(), unit: 1y), stop: now())\n"
                         '  |> filter(fn: (r) => r._measurement == "logs")\n'
                         '  |> filter(fn: (r) => r._field == "seconds")\n'
                         '  |> group(columns: ["zone"])\n'
                         '  |> aggregateWindow(every: 1d, fn: count, createEmpty: true, timeSrc: "_start")\n'
                         '  |> aggregateWindow(every: 1mo, fn: mean, createEmpty: false, timeSrc: "_start")\n'
                         + pivot)],
                      unit="none", show_value="always",
                      extra_defaults={"decimals": 2},
                      description="Days after today are not counted, so the current month is not underestimated."))
    y += 8

    p.append(row("Skipped decisions", y))
    y += 1
    skipped = (f"{B}\n  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)\n"
               '  |> filter(fn: (r) => r._measurement == "watering_skipped")\n')
    count = skipped + '  |> filter(fn: (r) => r._field == "count")\n'
    p.append(barchart("Skipped by reason", (0, y, 8, 8),
                      [t(count + '  |> group(columns: ["reason"])\n  |> sum()\n'
                         '  |> group()\n  |> keep(columns: ["reason", "_value"])\n'
                         '  |> rename(columns: {_value: "skipped"})\n'
                         '  |> sort(columns: ["skipped"], desc: true)')],
                      x_field="reason", show_value="always", legend=False, rotation=-30))
    p.append(barchart("Skipped by zone", (8, y, 5, 8),
                      [t(count + '  |> filter(fn: (r) => exists r.zone)\n'
                         '  |> group(columns: ["zone"])\n  |> sum()\n'
                         '  |> group()\n  |> keep(columns: ["zone", "_value"])\n'
                         '  |> rename(columns: {_value: "skipped"})')],
                      x_field="zone", show_value="always", legend=False))
    p.append(timeseries("Skipped by reason over time", (13, y, 11, 8),
                        [t(count + '  |> group(columns: ["reason"])\n'
                           '  |> aggregateWindow(every: 1h, fn: sum, createEmpty: false)')],
                        unit="none", draw="bars", stacking="normal",
                        extra_defaults={"displayName": "${__field.labels.reason}"}))
    y += 8
    p.append(table("Last skipped events", (0, y, 24, 9),
                   [t(skipped + '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
                      '  |> group()\n'
                      '  |> keep(columns: ["_time", "zone", "reason", "moisture", "watering_proba"])\n'
                      '  |> sort(columns: ["_time"], desc: true)\n  |> limit(n: 100)')],
                   overrides=[
                       {"matcher": {"id": "byName", "options": "_time"},
                        "properties": [{"id": "displayName", "value": "Time"}]},
                       {"matcher": {"id": "byName", "options": "moisture"},
                        "properties": [{"id": "displayName", "value": "Moisture"},
                                       {"id": "unit", "value": "percent"},
                                       {"id": "decimals", "value": 1}]},
                       {"matcher": {"id": "byName", "options": "watering_proba"},
                        "properties": [{"id": "displayName", "value": "Watering probability"},
                                       {"id": "unit", "value": "percentunit"},
                                       {"id": "decimals", "value": 2}]}]))
    y += 9

    p.append(row("Model", y))
    y += 1
    p.append(table("Model trainings", (0, y, 12, 7),
                   [t(f"{B}\n  |> range(start: -90d)\n"
                      '  |> filter(fn: (r) => r._measurement == "model_training")\n'
                      '  |> filter(fn: (r) => r._field == "trained")\n'
                      "  |> group()\n"
                      '  |> keep(columns: ["_time", "model"])\n'
                      '  |> sort(columns: ["_time"], desc: true)')],
                   overrides=[{"matcher": {"id": "byName", "options": "_time"},
                               "properties": [{"id": "displayName", "value": "Trained at"}]},
                              {"matcher": {"id": "byName", "options": "model"},
                               "properties": [{"id": "displayName", "value": "Zone"}]}]))
    p.append(stat("Days since last training", (12, y, 12, 7),
                  [t(f"{B}\n  |> range(start: -90d)\n"
                     '  |> filter(fn: (r) => r._measurement == "model_training")\n'
                     '  |> filter(fn: (r) => r._field == "trained")\n'
                     '  |> group(columns: ["model"])\n  |> last()\n'
                     "  |> map(fn: (r) => ({_time: r._time, model: r.model, _value: float(v: uint(v: now()) - uint(v: r._time)) / 1000000000.0}))")],
                  unit="dtdurations", text_mode="value_and_name",
                  th=thresholds(("green", None), ("orange", 14 * 86400), ("red", 30 * 86400)),
                  extra_defaults={"displayName": "${__field.labels.model}", "noValue": "None in 90 days"}))
    return dashboard("watersystem-watering", "Watering & decisions", p, "now-7d")


def weather_dashboard():
    p = []
    y = 0
    p.append(row("Now", y))
    y += 1
    p.append(stat("Open-Meteo now", (0, y, 4, 6),
                  [t(forecast("temperature", "-90m", "now()", "  |> last()"))],
                  unit="celsius", th=AIR_TEMP_TH))
    p.append(stat("Cabinet now (BME280)", (4, y, 4, 6),
                  [t(weather("temperature", "-2h", "now()", "  |> last()"))],
                  unit="celsius", th=thresholds(("text", None)),
                  description="Inside the cabinet: ~7.4 °C above Open-Meteo on average."))
    p.append(bargauge("Cabinet temperature range (BME280)", (8, y, 8, 6), [
        t(weather("temperature", "today()", "now()", "  |> max()", TZ), "A"),
        t(weather("temperature", "today()", "now()", "  |> min()", TZ), "B"),
        t(weather("temperature", "week.start", "now()", "  |> max()", WEEK), "C"),
        t(weather("temperature", "week.start", "now()", "  |> min()", WEEK), "D")],
        unit="celsius", th=AIR_TEMP_TH,
        extra_defaults={"min": 0, "max": 50},
        overrides=[name_override("A", "Max today"), name_override("B", "Min today"),
                   name_override("C", "Max this week"), name_override("D", "Min this week")]))
    p.append(stat("Humidity now", (16, y, 3, 6),
                  [t(weather("humidity", "-2h", "now()", "  |> last()"))],
                  unit="humidity", th=HUM_TH))
    p.append(bargauge("Humidity range", (19, y, 5, 6), [
        t(weather("humidity", "today()", "now()", "  |> max()", TZ), "A"),
        t(weather("humidity", "today()", "now()", "  |> min()", TZ), "B"),
        t(weather("humidity", "week.start", "now()", "  |> max()", WEEK), "C"),
        t(weather("humidity", "week.start", "now()", "  |> min()", WEEK), "D")],
        unit="humidity", th=HUM_TH, extra_defaults={"min": 0, "max": 100},
        overrides=[name_override("A", "Max today"), name_override("B", "Min today"),
                   name_override("C", "Max week"), name_override("D", "Min week")]))
    y += 6

    p.append(row("Tomorrow", y))
    y += 1
    p.append(stat("Temperature tomorrow", (0, y, 6, 5),
                  [t(tomorrow("temperature", "max"), "A"), t(tomorrow("temperature", "min"), "B")],
                  unit="celsius", th=AIR_TEMP_TH, text_mode="value_and_name",
                  overrides=[name_override("A", "Max"), name_override("B", "Min")]))
    p.append(stat("Humidity tomorrow", (6, y, 6, 5),
                  [t(tomorrow("relative_humidity", "max"), "A"),
                   t(tomorrow("relative_humidity", "min"), "B")],
                  unit="humidity", th=HUM_TH, text_mode="value_and_name",
                  overrides=[name_override("A", "Max"), name_override("B", "Min")]))
    p.append(stat("Max rain probability tomorrow", (12, y, 6, 5),
                  [t(tomorrow("precipitation_probability", "max"))],
                  unit="percent",
                  th=thresholds(("text", None), ("light-blue", 30), ("blue", 60))))
    p.append(stat("Max drying factor tomorrow", (18, y, 6, 5),
                  [t(tomorrow("drying_factor", "max"))],
                  unit="percentunit", mappings=DRYING_MAPPINGS,
                  th=thresholds(("green", None), ("yellow", 0.4), ("orange", 0.6), ("red", 0.8))))
    y += 5

    p.append(row("Observed and forecast", y))
    y += 1
    p.append(timeseries("Temperature: Open-Meteo vs cabinet", (0, y, 24, 9), [
        t(forecast("temperature"), "A"), t(weather("temperature"), "B")],
        unit="celsius",
        overrides=[name_override("A", "Open-Meteo (real)",
                                 {"color": {"mode": "fixed", "fixedColor": "blue"}}),
                   name_override("B", "Cabinet (BME280)",
                                 {"color": {"mode": "fixed", "fixedColor": "orange"},
                                  "custom.lineStyle": {"fill": "dash", "dash": [10, 10]}})],
        description="Past + next days. The BME280 is inside the cabinet; heat decisions use Open-Meteo (≥ 25 °C)."))
    y += 9
    p.append(timeseries("Humidity: Open-Meteo vs cabinet", (0, y, 12, 8), [
        t(forecast("relative_humidity"), "A"), t(weather("humidity"), "B")],
        unit="humidity",
        overrides=[name_override("A", "Open-Meteo",
                                 {"color": {"mode": "fixed", "fixedColor": "blue"}}),
                   name_override("B", "Cabinet (BME280)",
                                 {"color": {"mode": "fixed", "fixedColor": "orange"}})]))
    p.append(timeseries("Rain probability", (12, y, 12, 8),
                        [t(forecast("precipitation_probability"))], unit="percent",
                        draw="bars", legend=False,
                        extra_defaults={"min": 0, "max": 100,
                                        "color": {"mode": "fixed", "fixedColor": "blue"}}))
    y += 8
    p.append(state_timeline("Raining (rain sensor)", (0, y, 24, 4),
                            [t(weather("is_raining", tail=(
                                '  |> map(fn: (r) => ({_time: r._time, _value: if r._value then 1 else 0}))')))],
                            RAIN_MAPPINGS))
    p[-1]["fieldConfig"]["overrides"] = [name_override("A", "Rain")]
    y += 4
    p.append(timeseries("Cloud cover", (0, y, 8, 8), [t(forecast("cloud_cover"))],
                        unit="percent", legend=False, fill=30,
                        extra_defaults={"min": 0, "max": 100}))
    p.append(timeseries("Solar radiation", (8, y, 8, 8), [t(forecast("shortwave_radiation"))],
                        unit="Wm2", legend=False, fill=30))
    p.append(timeseries("Drying factor", (16, y, 8, 8), [t(forecast("drying_factor"))],
                        unit="percentunit", draw="bars", legend=False,
                        th=thresholds(("green", None), ("yellow", 0.4), ("orange", 0.6),
                                      ("red", 0.8)),
                        extra_defaults={"min": 0, "max": 1}))
    p[-1]["fieldConfig"]["defaults"]["color"] = {"mode": "thresholds"}
    return dashboard("watersystem-weather", "Weather", p, "now-2d", "now+3d", refresh="15m")


for name, fn in [("bonsais-now", now_dashboard), ("watering", watering_dashboard),
                 ("weather", weather_dashboard)]:
    _next_id[0] = 0
    (OUT / f"{name}.json").write_text(json.dumps(fn(), indent=2, ensure_ascii=False) + "\n")
    print("wrote", OUT / f"{name}.json")
