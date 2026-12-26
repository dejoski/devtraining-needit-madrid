"""Read-only structural checks for a ServiceNow NeedIt source-control export."""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

IDENTITY = re.compile(r"([A-Za-z0-9_]+)_([a-f0-9]{32})\.xml")
# This repository's last known ServiceNow revision. No checksum generation.
BASELINE = "30ddc9811af4670531ff4aa7ab3463d752166248"


def records(root: Path):
    return sorted([*root.glob("sys_app_*.xml"), *(root / "update").rglob("*.xml")])


def read_record(path: Path):
    match = IDENTITY.fullmatch(path.name)
    if not match:
        raise ValueError("expected a table name and 32-character record ID")
    table, record_id = match.groups()
    tree = ET.parse(path).getroot()
    if tree.tag != "record_update" or tree.get("table") != table:
        raise ValueError("record_update table does not match filename")
    if len(tree) != 1 or tree[0].tag != table:
        raise ValueError("expected one record of the named table")
    record = tree[0]
    if record.get("action") != "INSERT_OR_UPDATE":
        raise ValueError("unexpected action, review manually in ServiceNow")
    if record.findtext("sys_id") != record_id:
        raise ValueError("sys_id does not match filename")
    if record.findtext("sys_class_name") not in (None, table):
        raise ValueError("sys_class_name does not match table")
    if record.findtext("sys_update_name") not in (None, path.stem):
        raise ValueError("sys_update_name does not match filename")
    return record


def validate(root: Path) -> list[str]:
    issues = []
    checksum = root / "checksum.txt"
    if not checksum.is_file() or checksum.is_symlink() or not checksum.read_bytes().strip():
        issues.append("checksum.txt is missing or empty")
    exports = records(root)
    apps = [p for p in exports if p.parent == root]
    if len(apps) != 1:
        issues.append("expected exactly one sys_app XML file")
    if len(exports) == len(apps):
        issues.append("no update XML files found")
    rows = {}
    for path in exports:
        try:
            if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                raise ValueError("expected a regular file inside the export")
            rows[path] = read_record(path)
        except (OSError, ValueError, ET.ParseError) as exc:
            issues.append(f"{path.relative_to(root)}: {exc}")
    if len(apps) == 1 and apps[0] in rows:
        app = rows.pop(apps[0])
        app_id, scope = app.findtext("sys_id"), app.findtext("scope")
        if not scope or scope != app.findtext("source"):
            issues.append("application scope and source must agree")
        seen = set()
        for path, record in rows.items():
            if path.name in seen:
                issues.append(f"{path.name}: duplicate update")
            seen.add(path.name)
            if record.findtext("sys_scope") != app_id:
                issues.append(f"{path.name}: wrong application scope")
            package = record.find("sys_package")
            if package is None or package.text != app_id or package.get("source") != scope:
                issues.append(f"{path.name}: wrong application package")
    return issues


def compare(root: Path, commit: str) -> list[str]:
    if not re.fullmatch("[a-f0-9]{40}", commit):
        raise ValueError("baseline must be a full Git commit ID")
    result = subprocess.run(
        ["git", "-C", str(root), "ls-tree", "-r", "--name-only", commit],
        capture_output=True, check=True, text=True,
    )
    expected = {p for p in result.stdout.splitlines()
                if p == "checksum.txt" or p.startswith(("sys_app_", "update/"))}
    actual = {p.relative_to(root).as_posix() for p in records(root)} | {"checksum.txt"}
    issues = [f"{p}: file set differs from baseline" for p in sorted(expected ^ actual)]
    for name in sorted(expected & actual):
        path = root / name
        baseline = subprocess.run(
            ["git", "-C", str(root), "show", f"{commit}:{name}"],
            capture_output=True, check=True,
        ).stdout
        if path.read_bytes() != baseline:
            issues.append(f"{name}: bytes differ from baseline")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path, help="Root directory of an independent export checkout")
    parser.add_argument("--baseline", nargs="?", const=BASELINE,
                        help="Also compare to the original revision or a supplied trusted commit")
    args = parser.parse_args()
    try:
        issues = validate(args.export)
        if not issues and args.baseline:
            issues.extend(compare(args.export, args.baseline))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Check unavailable: {exc}", file=sys.stderr)
        return 2
    if issues:
        print("\n".join(issues), file=sys.stderr)
        return 1
    print(f"Checked {len(records(args.export))} XML records. ServiceNow must verify importability.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
