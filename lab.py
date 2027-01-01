"""Build reproducible WordPress release fixtures and compare CLI diagnostics."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


@dataclass(frozen=True)
class Case:
    name: str
    purpose: str
    candidate: dict[str, str]
    expected: tuple[str, ...] = ()
    previous: dict[str, str] | None = None
    flags: tuple[str, ...] = ()


def plugin(version="2.10.0", *, slug="field-notes", php="7.4", wp="6.2"):
    header = (f"<?php\n/*\nPlugin Name: Field Notes\nVersion: {version}\n"
              f"Text Domain: {slug}\nRequires PHP: {php}\nRequires at least: {wp}\n*/\n")
    readme = (f"=== Field Notes ===\nStable tag: {version}\nRequires PHP: {php}\n"
              f"Requires at least: {wp}\nTested up to: 6.8\n\n== Description ==\nDemo.\n")
    return {f"{slug}/field-notes.php": header, f"{slug}/readme.txt": readme,
            f"{slug}/assets/main.css": "body { color: navy; }\n"}


def cases():
    a = plugin()
    main, readme = "field-notes/field-notes.php", "field-notes/readme.txt"

    def edit(path, before, after):
        assert before in a[path]
        return {**a, path: a[path].replace(before, after, 1)}

    missing = {k: v for k, v in a.items() if k != readme}
    raised = plugin("2.11.0", php="8.1")
    return [
        Case("clean", "Complete single-folder release", a),
        Case("identical", "Recheck the same ZIP", a, previous=a),
        Case("upgrade", "Upgrade from 2.9.0 to 2.10.0", a, previous=plugin("2.9.0")),
        Case("composer", "Keep a nested PHP library", {**a, "field-notes/vendor/lib.php": a[main]}),
        Case("unicode", "Allow a translated plugin name", edit(main, "Field Notes", "Carnet été")),
        Case("readme-body", "Ignore a tag inside the description",
             edit(readme, "Demo.", "Stable tag: 1.0.0")),
        Case("same-minimum", "Treat PHP 7.4 and 7.4.0 alike", edit(readme, "7.4", "7.4.0")),
        Case("downgrade", "Reject 2.9.0 after 2.10.0", plugin("2.9.0"), ("error:DOWNGRADE",), a),
        Case("no-bump", "CSS changed without a new version",
             edit("field-notes/assets/main.css", "navy", "teal"), ("error:BUMP",), a),
        Case("renamed", "Installation folder changed", plugin("2.11.0", slug="field-journal"),
             ("error:SLUG",), a),
        Case("stale-tag", "Readme still points to last release",
             edit(readme, "2.10.0", "2.9.0"), ("error:TAG",)),
        Case("unpinned", "Directory build points at trunk", edit(readme, "2.10.0", "trunk"),
             ("error:STABLE",), flags=("--wordpress-org",)),
        Case("tested", "Tested version below required WordPress",
             edit(readme, "6.8", "6.1"), ("error:TESTED",)),
        Case("version", "Release tag differs from ZIP metadata", a,
             ("error:EXPECTED",), flags=("--expect-version", "2.11.0")),
        Case("missing-version", "Main file lacks a Version header",
             edit(main, "Version: 2.10.0\n", ""), ("error:VERSION",)),
        Case("no-header", "Main file lacks a plugin name", edit(main, "Plugin Name:", "Title:"),
             ("error:MAIN",)),
        Case("two-headers", "Two top-level plugins", {**a, "field-notes/old.php": a[main]},
             ("error:MAIN",)),
        Case("case-clash", "Names differ only by case", {**a, "field-notes/assets/Main.css": ""},
             ("error:DUPLICATE",)),
        Case("extra-root", "Second installation folder", {**a, "scratch/notes.txt": "draft"},
             ("error:ROOT",)),
        Case("private", "Private build without a readme", missing, ("warning:README",)),
        Case("directory", "Directory build without a readme", missing,
             ("error:README",), flags=("--wordpress-org",)),
        Case("php-floor", "PHP minimum rises from 7.4 to 8.1", raised, ("warning:MINIMUM",), a),
        Case("strict-floor", "Same change under strict policy", raised, ("warning:MINIMUM",),
             a, ("--strict",)),
        Case("drift", "Readme and PHP requirements disagree",
             edit(readme, "7.4", "8.1"), ("warning:REQUIRES",)),
        Case("dev-files", "Development workflow accidentally shipped",
             {**a, "field-notes/.github/workflows/test.yml": "name: demo\n"}, ("warning:EXTRA",)),
    ]


def archive(path, files):
    with zipfile.ZipFile(path, "x") as output:
        for name, content in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            output.writestr(info, content.encode("utf-8"))
    return sha256(path.read_bytes()).hexdigest()


def build(root, selected):
    manifest = []
    for case in selected:
        folder = root / case.name
        folder.mkdir()
        hashes = {"candidate.zip": archive(folder / "candidate.zip", case.candidate)}
        if case.previous is not None:
            hashes["previous.zip"] = archive(folder / "previous.zip", case.previous)
        fails = any(x.startswith("error:") for x in case.expected)
        if "--strict" in case.flags and case.expected:
            fails = True
        manifest.append({"name": case.name, "purpose": case.purpose, "sha256": hashes,
                         "flags": list(case.flags), "expected": sorted(case.expected),
                         "exit": int(fails)})
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def measure(checker, folder, row):
    command = [sys.executable, str(checker), "candidate.zip", "--json", *row["flags"]]
    if "previous.zip" in row["sha256"]:
        command.extend(["--previous", "previous.zip"])
    try:
        run = subprocess.run(command, cwd=folder, capture_output=True, timeout=15)
        if run.returncode not in (0, 1):
            raise ValueError(f"unexpected exit {run.returncode}")
        result = json.loads(run.stdout)
        actual = sorted(f"{item['level']}:{item['code']}" for item in result["findings"])
        if result["ok"] is not (run.returncode == 0):
            raise ValueError("JSON ok and exit code disagree")
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"{row['name']} with {checker.name}: {exc}") from exc
    return {"findings": actual, "exit": run.returncode,
            "matched": actual == row["expected"] and run.returncode == row["exit"]}


def report(rows, labels):
    print("| Case | Expected (exit) | " + " | ".join(labels) + " |")
    print("|---|---|" + "---|" * len(labels))
    for row in rows:
        cells = [row["name"], f"{', '.join(row['expected']) or 'clean'} ({row['exit']})"]
        for label in labels:
            result = row[label]
            if result["matched"]:
                cells.append("match")
            else:
                found = ", ".join(result["findings"]) or "clean"
                cells.append(f"**miss** {found} ({result['exit']})")
        print("| " + " | ".join(cells) + " |")
    print()
    for label in labels:
        count = sum(row[label]["matched"] for row in rows)
        print(f"- {label} matched {count}/{len(rows)} cases")


def main():
    corpus = cases()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=[case.name for case in corpus], help="limit to one case")
    parser.add_argument("--export", type=Path, help="create a new directory of ZIPs and a manifest")
    parser.add_argument("--checker", type=Path, help="trusted local WP Release Check script")
    parser.add_argument("--baseline", type=Path, help="optional older checker for comparison")
    parser.add_argument("--json", action="store_true", help="emit the complete result as JSON")
    args = parser.parse_args()
    if args.baseline and not args.checker:
        parser.error("--baseline requires --checker")
    selected = [c for c in corpus if not args.case or c.name == args.case]
    tools = {label: path.resolve() for label, path in
             [("Baseline", args.baseline), ("Checker", args.checker)] if path}
    for path in tools.values():
        if not path.is_file():
            parser.error(f"checker file missing: {path}")
    try:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            if args.export:
                args.export.mkdir()
                root = args.export.resolve()
            rows = build(root, selected)
            for row in rows:
                folder = root / row["name"]
                for label, path in tools.items():
                    row[label] = measure(path, folder, row)
                    for filename, digest in row["sha256"].items():
                        if sha256((folder / filename).read_bytes()).hexdigest() != digest:
                            raise RuntimeError(f"{label} changed a fixture in {folder.name}")
    except (OSError, RuntimeError) as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(rows, indent=2))
    elif tools:
        report(rows, tools)
    else:
        for row in rows:
            print(f"{row['name']:16} {row['purpose']}")
    return int(bool(tools) and any(not row["Checker"]["matched"] for row in rows))


if __name__ == "__main__":
    sys.exit(main())
