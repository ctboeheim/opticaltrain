"""Launch the Optical Train stack builder."""
import argparse
from pathlib import Path
import sqlite3

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from lib.reference_sizes import DATABASE
from lib.stack_view import StackBuilder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", nargs="?", type=Path, default=DATABASE)
    parser.add_argument("--diagram", action="store_true", help="open in optical path view")
    args = parser.parse_args()
    app = QApplication([])
    app.setApplicationName("Optical Train")
    try:
        builder = StackBuilder(args.database, QSettings("OpticalTrain", "StackBuilder"))
    except (sqlite3.Error, ValueError, KeyError) as exc:
        QMessageBox.critical(None, "Cannot open stack builder", str(exc))
        return 1
    builder.show()
    if args.diagram:
        builder.show_diagram(True)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
