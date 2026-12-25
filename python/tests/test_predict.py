import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import predict

ZONE = "Bonsai small"


def trajectory(**overrides):
    return {
        "zone": ZONE,
        "humidity": 58.9,
        "horizon_hours": 3,
        "min_median": 51.5,
        "min_pessimistic": 46.7,
        "model_trained_at": "x",
        **overrides,
    }


@pytest.fixture
def run(monkeypatch, capsys):
    def execute(result, seconds=23.0):
        def fake(zone, *_):
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(sys, "argv", ["predict.py", "--json"])
        monkeypatch.setattr(predict, "zone_names", lambda: [ZONE])
        monkeypatch.setattr(predict, "load_weather_data", lambda **_: pd.DataFrame())
        monkeypatch.setattr(predict, "load_forecast_data", lambda **_: pd.DataFrame())
        monkeypatch.setattr(predict.shadow, "predict_zone", fake)
        monkeypatch.setattr(predict, "watering_seconds", lambda zone: seconds)
        predict.main()
        return json.loads(capsys.readouterr().out)

    return execute


def test_does_not_water_when_the_pessimistic_minimum_stays_above_40(run):
    [result] = run(trajectory())
    assert result["should_water"] is False
    assert result["predicted_seconds"] == 0
    assert "46.7" in result["decision_reason"]
    assert "error" not in result


def test_waters_when_the_pessimistic_minimum_drops_below_40(run):
    [result] = run(trajectory(humidity=45.0, min_median=41.0, min_pessimistic=39.9))
    assert result["should_water"] is True
    assert result["predicted_seconds"] == 23.0


@pytest.mark.parametrize("failure", [RuntimeError("boom"), {"zone": ZONE, "error": "boom"}])
def test_a_failed_trajectory_is_reported_as_an_error(run, failure):
    [result] = run(failure)
    assert result["should_water"] is False
    assert "boom" in result["error"]


def test_every_zone_fails_when_the_context_data_cannot_be_loaded(run, monkeypatch, capsys):
    run(trajectory())

    def fail(**_):
        raise RuntimeError("influx down")

    monkeypatch.setattr(predict, "load_weather_data", fail)
    predict.main()
    [result] = json.loads(capsys.readouterr().out)
    assert "influx down" in result["error"]


def context_row():
    return pd.DataFrame([{"temperature": 18.0, "forecast_drying_factor": 0.6}])


class ConstantRegressor:
    def __init__(self, seconds):
        self.seconds = seconds

    def predict(self, X):
        return [self.seconds] * len(X)


@pytest.mark.parametrize(("raw", "expected"), [(23.4, 23.4), (5.0, 13.0), (90.0, 60.0)])
def test_seconds_come_from_the_regressor_within_limits(monkeypatch, raw, expected):
    monkeypatch.setattr(predict, "load_prediction_data", lambda **_: context_row())
    monkeypatch.setattr(predict, "build_prediction_dataset", lambda df, metadata: (df, df))
    monkeypatch.setattr(predict, "load_regressor_for_zone", lambda zone: (ConstantRegressor(raw), {}))
    assert predict.watering_seconds(ZONE) == expected


def test_seconds_use_the_fallback_rule_without_a_regressor(monkeypatch):
    def missing(zone):
        raise FileNotFoundError

    monkeypatch.setattr(predict, "load_prediction_data", lambda **_: context_row())
    monkeypatch.setattr(predict, "load_regressor_for_zone", missing)
    assert predict.watering_seconds(ZONE) == 23.0


def test_seconds_use_the_default_without_context_data(monkeypatch):
    def fail(**_):
        raise ValueError("no weather")

    monkeypatch.setattr(predict, "load_prediction_data", fail)
    assert predict.watering_seconds(ZONE) == 20.0
