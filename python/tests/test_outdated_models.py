import json
import sys
from datetime import UTC, datetime, timedelta

import joblib
import pytest
import sklearn.base
from sklearn.dummy import DummyClassifier

sys.path.insert(0, "python")

import model_io
import outdated_models
import train_drying

ZONE = "Bonsai big"


@pytest.fixture
def zone_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(model_io, "MODEL_DIR", str(tmp_path))
    monkeypatch.setattr(train_drying, "MODEL_DIR", str(tmp_path))
    path = tmp_path / "bonsai_big"
    path.mkdir()
    return path


@pytest.fixture
def save_model(monkeypatch):
    def save(path, version=None):
        with monkeypatch.context() as m:
            if version:
                m.setattr(sklearn.base, "__version__", version)
            joblib.dump(DummyClassifier(), path)

    return save


def test_a_model_saved_with_the_installed_version_is_not_outdated(zone_dir, save_model):
    save_model(zone_dir / "regressor.joblib")

    assert not model_io.zone_models_outdated(ZONE)


def test_a_model_saved_with_another_version_is_outdated(zone_dir, save_model):
    save_model(zone_dir / "regressor.joblib", version="1.0.0")

    assert model_io.zone_models_outdated(ZONE)


def test_an_old_classifier_is_ignored(zone_dir, save_model):
    save_model(zone_dir / "regressor.joblib")
    save_model(zone_dir / "classifier.joblib", version="1.0.0")

    assert not model_io.zone_models_outdated(ZONE)


def test_a_model_that_cannot_be_unpickled_is_outdated(zone_dir):
    (zone_dir / "regressor.joblib").write_bytes(b"not a model")

    assert model_io.zone_models_outdated(ZONE)


def test_a_zone_without_models_is_not_outdated(zone_dir):
    assert not model_io.zone_models_outdated(ZONE)


def test_script_prints_only_the_json_result(zone_dir, save_model, monkeypatch, capsys):
    save_model(zone_dir / "regressor.joblib", version="1.0.0")
    monkeypatch.setattr(sys, "argv", ["outdated_models.py", "--zone", ZONE])

    outdated_models.main()

    assert json.loads(capsys.readouterr().out) == {"zone": ZONE, "outdated": True}


NOW = datetime(2026, 12, 25, tzinfo=UTC)


@pytest.mark.parametrize(
    ("version", "age_days", "stale"),
    [(None, 29, False), (None, 31, True), ("1.0.0", 1, True)],
)
def test_drying_model_is_stale_when_old_or_not_loadable(zone_dir, save_model, version, age_days, stale):
    save_model(zone_dir / "drying_median.joblib")
    save_model(zone_dir / "drying_p20.joblib", version=version)
    trained_at = (NOW - timedelta(days=age_days)).isoformat()
    (zone_dir / "drying_metadata.json").write_text(json.dumps({"trained_at": trained_at}))

    assert train_drying.drying_model_stale(ZONE, NOW) is stale


@pytest.mark.parametrize("metadata", [None, "{}", "not json"])
def test_drying_model_is_stale_without_a_valid_training_date(zone_dir, save_model, metadata):
    save_model(zone_dir / "drying_median.joblib")
    save_model(zone_dir / "drying_p20.joblib")
    if metadata is not None:
        (zone_dir / "drying_metadata.json").write_text(metadata)

    assert train_drying.drying_model_stale(ZONE, NOW)
