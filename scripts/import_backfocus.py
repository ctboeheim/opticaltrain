"""Preview a Backfocus import or write it to a new database."""
import argparse
import sqlite3
from pathlib import Path

from lib.backfocus import import_report, load_backfocus
from lib.database import migrate_catalog, refresh_reference, write_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("-o", "--output", type=Path, help="new SQLite file (default: preview only)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--refresh-reference", action="store_true", help="replace only the Backfocus catalog")
    mode.add_argument("--migrate", action="store_true", help="back up and split a single catalog")
    mode.add_argument("--rebuild", action="store_true",
                        help="drop and recreate the Optical Train tables in the output database")
    parser.add_argument("--report", type=Path, help="new Markdown file for source counts and warnings")
    args = parser.parse_args()
    if args.report and args.output and args.report.resolve() == args.output.resolve():
        parser.error("Use separate paths for the database and report.")
    if (args.rebuild or args.refresh_reference or args.migrate) and not args.output:
        parser.error("Database changes require --output")
    try:
        result = load_backfocus(args.source)
        owned = sum(p.qty > 0 for p in result.components)
        print(f"{len(result.components)} components ({owned} owned entries), "
              f"{len(result.stacks)} stacks")
        for stack in result.stacks:
            print(f"{stack.name}: {stack.length()} mm, {stack.mass()} g")
        print(f"{len(result.warnings)} items to review")
        for warning in result.warnings:
            print(warning)
        if args.report:
            with args.report.open("x", encoding="utf-8") as report:
                report.write(import_report(result))
            print(f"Created {args.report}")
        if args.migrate:
            print(f"Original saved to {migrate_catalog(result, args.output)}")
        elif args.refresh_reference:
            refresh_reference(result, args.output)
            print(f"Refreshed Backfocus in {args.output}")
        elif args.output:
            write_snapshot(result, args.output, rebuild=args.rebuild)
            print(f"Created {args.output}")
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
