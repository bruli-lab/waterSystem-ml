# watersystem-ml

Automatic watering for a bonsai collection. It combines soil sensors, weather data and machine learning models to decide **whether** a zone needs water and **for how many seconds**.

## Overview

`watersystem-ml` checks every zone every 15 minutes. When a zone needs water, it asks the irrigation controller to water it and sends a notification.

Two principles drive the decisions:

- **Falling short is worse than overwatering.** When there is doubt, the system leans towards watering, within safety limits.
- **It complements the scheduled watering.** The controller keeps its own programs, which also carry the fertilizer. This service only adds plain water in between.

## How it fits together

```mermaid
flowchart LR
    ESP[ESP32 soil sensors] --> HA[Home Assistant] --> I[(InfluxDB)]
    OM[Open-Meteo] --> DP[watersystem-data-pipeline] --> I
    RPI[raspberryWaterSystem] -- NATS --> DP
    I --> ML[watersystem-ml]
    ML <--> PG[(PostgreSQL)]
    ML -- skipped waterings, trainings, predictions --> I
    ML -- status and watering requests --> RPI
    ML --> N[ntfy]
```

| Project | Role |
|---|---|
| [raspberryWaterSystem](https://github.com/bruli-lab/raspberryWaterSystem) | Irrigation controller: valves, scheduled programs, rain and ambient sensors, REST API |
| [waterSystemAdmin](https://github.com/bruli-lab/waterSystemAdmin) | Web interface for the controller |
| [watersystem-data-pipeline](https://github.com/bruli-lab/waterSystem-data-pipeline) | Stores waterings, terrace weather and forecasts in InfluxDB |
| watersystem-ml | This repository: decides, trains and requests waterings |

## Decision rules

Nothing is watered while it is raining or when the irrigation system is disabled. Otherwise, each zone is evaluated by its soil moisture:

| Soil moisture | Decision |
|---|---|
| Above 60 % | No watering |
| 40–60 %, daytime | The drying model decides |
| 40–60 %, night (23:00–09:00) | No watering |
| Below 40 % | 20 s, day or night, without using the model |
| No valid reading for 40 minutes, or below −30 % | Safety watering |

A zone watered less than 2 hours ago is skipped, and so is a zone with a prediction still waiting to be validated. Neither check applies to safety waterings.

**Drying model.** It predicts how the soil will dry over the next 3 hours or, in the last cycle before the night, until 09:00. The zone is watered if the pessimistic estimate (20th percentile) falls below 40 %. A separate regressor estimates the duration, limited to 13–60 seconds.

**Safety watering.** It lasts 20 s and replaces the normal decision when the sensor cannot be trusted:

- In hot weather, if the zone has not been watered in the last 6 hours.
- Otherwise, if it has not been watered in the last 72 hours, and only during the day.

If the prediction fails, the zone also gets a safety watering, but only in hot weather. The 40 % rule still protects it.

**Known limitation.** A sensor stuck at a believable value, or reading too high, is not detected.

## How it works

The Go service runs these loops:

| Frequency | Task |
|---|---|
| 15 min | Evaluate the zones and request the waterings |
| 15 min | Store the drying model predictions for later analysis (never waters) |
| 1 min | Validate past predictions against the real soil moisture |
| 24 h | Retrain drying models older than 30 days |

The duration model of a zone is retrained when at least 35 % of its last 20 validations fail, at most once every 48 hours. On startup, the service trains missing models and any that cannot be loaded, for example after a scikit-learn upgrade.

### Project structure

```text
cmd/scheduler/      Service entry point and loops
internal/domain/    Business rules, without I/O
internal/app/       Use cases and ports
internal/infra/     InfluxDB, PostgreSQL, Python, ntfy, controller, tracing
internal/config/    Environment variables and zones file
python/             Data loading, training and prediction
grafana/            Dashboards and their generator
manifests/          Kubernetes manifests and zones.json
```

Go runs the Python scripts as subprocesses. `predict.py` writes only a JSON array to stdout, and its diagnostics to stderr.

## Getting started

You need Docker with Compose and [Task](https://taskfile.dev). To work outside the containers, you also need the Go version in `go.mod` and Python 3.

```bash
task docker-up
```

This starts the service with live reload, InfluxDB, PostgreSQL, a mock of the irrigation controller and a Grafana/OpenTelemetry stack on <http://localhost:3002>. Load the sample data with:

```bash
task docker-influxdb-seed
```

The local environment does not cover the whole decision cycle:

- The sample data has weather, forecasts and waterings, but no soil moisture readings, so the drying model cannot be trained.
- The controller mock only answers `GET /zones`. The scheduler also needs its status, so it cannot complete an evaluation until you add that response to `mockserver/expectations.json`.
- ntfy is not part of the Compose file, so notifications fail to send.

### Common tasks

| Command | Description |
|---|---|
| `task docker-logs` | Follow the service logs |
| `task docker-train` / `task docker-predict` | Train the duration models or predict, inside the container |
| `task docker-down` | Stop the services |
| `task install` | Create the Python virtual environment |
| `task test` / `task test-python` | Run the Go or Python tests |
| `task lint` / `task lint-python` | Run golangci-lint or ruff |
| `task check` | Format, fix, scan, lint and test the Go code |
| `task create-migration NAME=...` | Create a database migration |

Run `task --list` for the full list. The PostgreSQL and ntfy integration tests use the `infra` build tag and are not run by `task test`.

## Configuration

All variables are required, except `ENV`. `docker-compose.yaml` has working values for local development.

| Variable | Description |
|---|---|
| `SERVER_HOST` | Address of the HTTP server, for example `:8080` |
| `MODEL_DIR` | Directory where the models are stored |
| `PYTHON_PATH` | Python interpreter |
| `ZONES_FILE` | Path to `zones.json` |
| `LOG_LEVEL` | `debug`, `info`, `warn` or `error` |
| `ENV` | Environment name (default `PROD`) |
| `INFLUXDB_URL`, `INFLUXDB_TOKEN`, `INFLUXDB_ORG`, `INFLUXDB_BUCKET` | InfluxDB connection |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DATABASE`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | PostgreSQL connection |
| `WATER_SYSTEM_HOST`, `WATER_SYSTEM_PORT`, `WATER_SYSTEM_TOKEN` | Irrigation controller API |
| `NTFY_URL`, `NTFY_TOPIC`, `NTFY_USER`, `NTFY_PASSWORD` | Notifications |

Traces are configured with the standard `OTEL_*` variables. Database migrations run on startup.

### Zones and calibration

[`manifests/zones.json`](manifests/zones.json) defines each zone, its InfluxDB measurements and its calibration history:

```json
{
  "name": "Bonsai small",
  "moisture_voltage_measurement": "sensor.small_soil_moisture_voltage",
  "soil_temperature_measurement": "sensor.small_soil_temperature",
  "calibrations": [
    {"valid_from": "2026-06-07", "v40": 1.801, "v100": 1.35}
  ]
}
```

`v40` and `v100` are the sensor voltages at 40 % (too dry) and 100 % (saturated) moisture. Each reading is converted with the calibration valid at that moment, so the history stays correct.

- **To recalibrate**, add an entry to `calibrations`. Do not edit the old ones.
- **To replace a sensor**, add an entry that also has its own `moisture_voltage_measurement`. Leave the zone's original one unchanged.

The service picks the current calibration and sensor on startup, so restart it once the new entry is valid. Then regenerate the dashboards.

## Dashboards

The Grafana dashboards are in [`grafana/dashboards`](grafana/dashboards). ArgoCD deploys them as ConfigMaps ([`grafana/kustomization.yaml`](grafana/kustomization.yaml)) and Grafana loads them, so they cannot be saved from its web interface. Except for `shadow-mode.json`, they are generated:

```bash
python3 grafana/generate-dashboards.py
```

Edit the generator instead of the generated JSON files, and run it again after changing `zones.json`.

## Release and deployment

Every push runs the linters, tests and security scans. On `main`, [semantic-release](https://semantic-release.gitbook.io) then publishes a version based on the [Conventional Commits](https://www.conventionalcommits.org) messages. If there is a new version, the workflow builds an `arm64` image, pushes it to GHCR and updates the tag in `manifests/deployment.yaml`.

The service runs on Kubernetes with the Kustomize manifests in [`manifests`](manifests). Secrets come from External Secrets, and the models are kept in a persistent volume. `/healthz` is used for the health probes.
