"""Create a Finance backup on stdout or verify it in a new directory."""

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

FILES = ("investments.json", "fixed_income.json")


def check_db(path, destination=None):
    if not path.is_file() or not path.stat().st_size:
        raise ValueError("Banco ausente ou vazio")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if destination:
            with closing(sqlite3.connect(destination)) as target:
                db.backup(target)
            return
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Falha no integrity_check")
        db.execute("SELECT year, month, item, amount FROM housing_costs LIMIT 0")
        db.execute("SELECT label, payload FROM months LIMIT 0")


def check_json(data, name):
    records = json.loads(data.decode("utf-8"))
    if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
        raise ValueError(f"Formato inesperado em {name}")


def create(database, directory, output, allow_missing=False):
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "finance.db"
        check_db(database, snapshot)
        check_db(snapshot)
        missing = []
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(snapshot, "finance.db")
            for name in FILES:
                try:
                    data = (directory / name).read_bytes()
                except FileNotFoundError:
                    print(f"Arquivo ausente: {name}", file=sys.stderr)
                    if not allow_missing:
                        raise
                    missing.append(name)
                    continue
                check_json(data, name)
                archive.writestr(name, data)
            manifest = {"version": 1, "missing": missing}
            archive.writestr("manifest.json", json.dumps(manifest))


def restore(source, destination):
    if destination.exists():
        raise FileExistsError(destination)
    with zipfile.ZipFile(source) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        missing = set(manifest["missing"])
        if manifest["version"] != 1 or not missing.issubset(FILES):
            raise ValueError("Manifesto inválido")
        expected = {"finance.db", "manifest.json", *FILES} - missing
        if sorted(archive.namelist()) != sorted(expected):
            raise ValueError("Conteúdo divergente do manifesto")
        with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
            stage = Path(tmp)
            for name in expected - {"manifest.json"}:
                with archive.open(name) as src, (stage / name).open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                if name in FILES:
                    check_json((stage / name).read_bytes(), name)
            check_db(stage / "finance.db")
            destination.mkdir(mode=0o700)
            for path in stage.iterdir():
                if path.name in expected:
                    path.replace(destination / path.name)
        for name in sorted(missing):
            print(f"Ausente no backup: {name}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    backup = commands.add_parser("create")
    backup.add_argument("database", type=Path)
    backup.add_argument("directory", type=Path)
    backup.add_argument("--allow-missing", action="store_true")
    verify = commands.add_parser("restore")
    verify.add_argument("archive", type=Path)
    verify.add_argument("destination", type=Path)
    check = commands.add_parser("verify")
    check.add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.action == "create":
        create(args.database, args.directory, sys.stdout.buffer, args.allow_missing)
    elif args.action == "verify":
        with tempfile.TemporaryDirectory() as tmp:
            restore(args.archive, Path(tmp) / "data")
    else:
        restore(args.archive, args.destination)


if __name__ == "__main__":
    main()
