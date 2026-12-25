import argparse
import json
import math
import sys
import time
import traceback

import pandas as pd
import shadow
from data_loader import load_forecast_data, load_prediction_data, load_weather_data
from features import build_prediction_dataset
from model_io import load_regressor_for_zone
from zones import zone_names

MIN_SECONDS = 13.0
MAX_SECONDS = 60.0
DEFAULT_SECONDS = 20.0


def checkpoint(message: str, started_at: float | None = None) -> float:
    now = time.monotonic()
    suffix = f" ({now - started_at:.2f}s)" if started_at is not None else ""
    print(f"[prediction] {message}{suffix}", file=sys.stderr, flush=True)
    return now


def clamp_seconds(value: float) -> float:
    if value is None:
        return MIN_SECONDS

    try:
        value = float(value)
    except (TypeError, ValueError):
        return MIN_SECONDS

    if math.isnan(value):
        return MIN_SECONDS

    return max(MIN_SECONDS, min(MAX_SECONDS, value))


def fallback_seconds_from_row(row) -> float:
    drying = pd.to_numeric(pd.Series([row.get("forecast_drying_factor")]), errors="coerce").iloc[0]
    temp = pd.to_numeric(pd.Series([row.get("temperature")]), errors="coerce").iloc[0]
    raining = pd.to_numeric(pd.Series([row.get("weather_is_raining_last")]), errors="coerce").iloc[0]
    precip = pd.to_numeric(
        pd.Series([row.get("forecast_precipitation_probability")]), errors="coerce"
    ).iloc[0]

    if pd.isna(drying):
        drying = 0.0
    if pd.isna(temp):
        temp = 20.0
    if pd.isna(raining):
        raining = 0
    if pd.isna(precip):
        precip = 0.0

    seconds = 13.0

    if drying >= 0.75:
        seconds += 15.0
    elif drying >= 0.55:
        seconds += 10.0
    elif drying >= 0.35:
        seconds += 5.0

    if temp >= 30:
        seconds += 10.0
    elif temp >= 25:
        seconds += 5.0

    if raining == 1:
        seconds -= 10.0

    if precip >= 70:
        seconds -= 10.0
    elif precip >= 40:
        seconds -= 5.0

    return clamp_seconds(seconds)


def watering_seconds(zone: str) -> float:
    try:
        df = load_prediction_data(zone=zone, lookback="-30d")
    except Exception as e:
        checkpoint(f"zone {zone}: no context data for the seconds, using the default: {e!s}")
        return DEFAULT_SECONDS

    try:
        reg, metadata = load_regressor_for_zone(zone)
        X, _ = build_prediction_dataset(df, metadata)
        return clamp_seconds(reg.predict(X)[-1])
    except Exception as e:
        checkpoint(f"zone {zone}: regressor unavailable, using the fallback rule: {e!s}")
        return fallback_seconds_from_row(df.iloc[-1])


def build_error_result(zone: str, message: str) -> dict:
    checkpoint(f"zone {zone}: ERROR {message}")
    return {
        "zone": zone,
        "should_water": False,
        "decision_reason": message,
        "predicted_seconds": 0.0,
        "probability": 0.0,
        "error": message,
    }


def decide_zone(zone: str, now: pd.Timestamp, weather: pd.DataFrame, forecast: pd.DataFrame) -> dict:
    started_at = checkpoint(f"starting zone {zone}")
    try:
        trajectory = shadow.predict_zone(zone, now, weather, forecast)
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        return build_error_result(zone, f"Error predicting drying: {e!s}")
    if trajectory.get("error"):
        return build_error_result(zone, trajectory["error"])

    should_water = trajectory["min_pessimistic"] < shadow.LOW_THRESHOLD
    result = {
        "zone": zone,
        "should_water": should_water,
        "decision_reason": (
            f"Humitat {trajectory['humidity']:.1f}%, mínim previst en {trajectory['horizon_hours']} h: "
            f"{trajectory['min_pessimistic']:.1f}% (pessimista), {trajectory['min_median']:.1f}% (mediana)"
        ),
        "predicted_seconds": watering_seconds(zone) if should_water else 0.0,
        "probability": 1.0 if should_water else 0.0,
    }
    checkpoint(f"finished zone {zone}", started_at)
    return result


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--zone", help="Predict only a specific zone")
    parser.add_argument("--json", action="store_true", help="Força eixida JSON")
    return parser.parse_args()


def main():
    args = parse_args()
    started_at = checkpoint("starting prediction")
    zones = [args.zone] if args.zone else zone_names()

    now = pd.Timestamp.now(tz="UTC")
    try:
        weather = load_weather_data(start="-6h")
        forecast = load_forecast_data(start="-2d", stop="2d")
    except Exception as e:
        results = [build_error_result(zone, f"Error loading context data: {e!s}") for zone in zones]
    else:
        results = [decide_zone(zone, now, weather, forecast) for zone in zones]

    print(json.dumps(results, ensure_ascii=False, indent=2))
    checkpoint("finished prediction", started_at)


if __name__ == "__main__":
    main()
