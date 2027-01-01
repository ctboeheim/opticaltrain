"""Browse the local Optical Train component catalog."""
import argparse
from pathlib import Path
import sqlite3

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from lib.catalog import read_catalog
from lib.catalog_view import CatalogView
from lib.reference_sizes import DATABASE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", nargs="?", type=Path, default=DATABASE)
    args = parser.parse_args()
    app = QApplication([])
    app.setApplicationName("Optical Train")
    try:
        rows = read_catalog(args.database)
    except (sqlite3.Error, ValueError, TypeError) as error:
        QMessageBox.critical(None, "Cannot open catalog", f"{args.database}\n{error}")
        return 1
    window = CatalogView(rows, QSettings("OpticalTrain", "Catalog"), database=args.database)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
