import json
import os
import re
import sys
import warnings

import joblib
from sklearn.exceptions import InconsistentVersionWarning

MODEL_DIR = os.getenv("MODEL_DIR", "./models")


def slugify_zone(zone: str) -> str:
    value = zone.strip().lower()
    value = value.replace(" ", "_")
    value = re.sub(r"[^a-z0-9_]+", "", value)
    return value


def _safe_joblib_load(path: str):
    with warnings.catch_warnings():
        warnings.filterwarnings("error", category=InconsistentVersionWarning)
        try:
            return joblib.load(path)
        except InconsistentVersionWarning as e:
            raise RuntimeError(
                f"El model '{path}' es va guardar amb una altra versió de scikit-learn. "
                f"Cal reentrenar la zona; no cal esborrar res."
            ) from e


def model_file_usable(path: str) -> bool:
    try:
        _safe_joblib_load(path)
    except Exception as e:
        print(f"Model no utilitzable '{path}': {e!s}", file=sys.stderr)
        return False
    return True


def zone_models_outdated(zone: str) -> bool:
    path = os.path.join(MODEL_DIR, slugify_zone(zone), "regressor.joblib")
    return os.path.exists(path) and not model_file_usable(path)


def save_regressor_for_zone(zone: str, reg, metadata: dict) -> None:
    zone_dir = os.path.join(MODEL_DIR, slugify_zone(zone))
    os.makedirs(zone_dir, exist_ok=True)

    joblib.dump(reg, os.path.join(zone_dir, "regressor.joblib"))

    with open(os.path.join(zone_dir, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump({**metadata, "zone": zone}, f, indent=2)


def load_regressor_for_zone(zone: str):
    zone_dir = os.path.join(MODEL_DIR, slugify_zone(zone))
    reg = _safe_joblib_load(os.path.join(zone_dir, "regressor.joblib"))

    with open(os.path.join(zone_dir, "metadata.json"), encoding="utf-8") as f:
        metadata = json.load(f)

    return reg, metadata
