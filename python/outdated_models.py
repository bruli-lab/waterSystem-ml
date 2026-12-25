import argparse
import json

from model_io import zone_models_outdated


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Indica si els models d'una zona no es poden carregar.")
    parser.add_argument("--zone", required=True, help='Zona a comprovar, per exemple: "Bonsai big".')
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print(json.dumps({"zone": args.zone, "outdated": zone_models_outdated(args.zone)}))


if __name__ == "__main__":
    main()
