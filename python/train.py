import argparse

from data_loader import load_training_data
from features import build_training_dataset, normalize_zone
from model_io import save_regressor_for_zone
from sklearn.ensemble import RandomForestRegressor


def train_zone(zone: str) -> None:
    zone = normalize_zone(zone)

    print(f"\n=== Entrenant zona: {zone} ===")

    df = load_training_data(zone=zone, start="-90d")

    if df.empty:
        print(f"Sense dades per a la zona {zone}")
        return

    X, y, metadata = build_training_dataset(df)
    print(f"Regs dins de la franja intermèdia: {len(X)}")

    if X.empty:
        print(f"Sense dades suficients per al regressor a {zone}")
        return

    reg = RandomForestRegressor(n_estimators=100, random_state=42, min_samples_leaf=2)
    reg.fit(X, y)

    save_regressor_for_zone(zone, reg, {**metadata, "samples_regressor": len(X)})
    print(f"Model de durada guardat per a {zone}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Entrena el model de durada d'una zona concreta."
    )
    parser.add_argument(
        "--zone",
        required=True,
        help='Zona a entrenar, per exemple: "Bonsai big" o "Bonsai small".',
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    train_zone(args.zone)


if __name__ == "__main__":
    main()
