"""Print the Backfocus source audit without accessing the live database."""
import argparse
from pathlib import Path

from lib.backfocus import import_report, load_backfocus


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?",
                        default=Path(__file__).resolve().parents[2] / "backfocus/backfocus_data.json")
    args = parser.parse_args()
    print(import_report(load_backfocus(args.source)), end="")


if __name__ == "__main__":
    main()
