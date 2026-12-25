import json
import sys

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


def test_models_saved_with_the_installed_version_are_not_outdated(zone_dir, save_model):
    save_model(zone_dir / "classifier.joblib")
    save_model(zone_dir / "regressor.joblib")

    assert not model_io.zone_models_outdated(ZONE)


@pytest.mark.parametrize("old", ["classifier.joblib", "regressor.joblib"])
def test_a_model_saved_with_another_version_is_outdated(zone_dir, save_model, old):
    save_model(zone_dir / "classifier.joblib")
    save_model(zone_dir / "regressor.joblib")
    save_model(zone_dir / old, version="1.0.0")

    assert model_io.zone_models_outdated(ZONE)


def test_a_model_that_cannot_be_unpickled_is_outdated(zone_dir):
    (zone_dir / "classifier.joblib").write_bytes(b"not a model")

    assert model_io.zone_models_outdated(ZONE)


def test_a_zone_without_models_is_not_outdated(zone_dir):
    assert not model_io.zone_models_outdated(ZONE)


def test_script_prints_only_the_json_result(zone_dir, save_model, monkeypatch, capsys):
    save_model(zone_dir / "classifier.joblib", version="1.0.0")
    monkeypatch.setattr(sys, "argv", ["outdated_models.py", "--zone", ZONE])

    outdated_models.main()

    assert json.loads(capsys.readouterr().out) == {"zone": ZONE, "outdated": True}


@pytest.mark.parametrize(("version", "usable"), [(None, True), ("1.0.0", False)])
def test_drying_model_is_usable_only_with_the_installed_version(zone_dir, save_model, version, usable):
    save_model(zone_dir / "drying_median.joblib")
    save_model(zone_dir / "drying_p20.joblib", version=version)
    (zone_dir / "drying_metadata.json").write_text("{}")

    assert train_drying.drying_model_usable(ZONE) is usable


def test_drying_model_is_not_usable_when_it_is_missing(zone_dir):
    assert not train_drying.drying_model_usable(ZONE)
