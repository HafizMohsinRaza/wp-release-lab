"""Self-tests for the corpus and the comparison runner. No network or plugin install."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

import lab


class LabTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cases = lab.cases()

    def test_each_archive_can_be_rebuilt(self):
        first = lab.build(self.root, self.cases)
        second = self.root / "again"
        second.mkdir()
        self.assertEqual(first, lab.build(second, self.cases))
        self.assertEqual(first, json.loads((self.root / "manifest.json").read_bytes()))
        for row in first:
            for name, expected in row["sha256"].items():
                path = self.root / row["name"] / name
                with self.subTest(path=path):
                    self.assertEqual(sha256(path.read_bytes()).hexdigest(), expected)
                    with zipfile.ZipFile(path) as bundle:
                        self.assertIsNone(bundle.testzip())

    def test_upgrade_is_the_reverse_of_downgrade(self):
        cases = {c.name: c for c in self.cases}
        self.assertEqual(len(cases), len(self.cases))
        self.assertEqual(cases["upgrade"].candidate, cases["downgrade"].previous)
        self.assertEqual(cases["upgrade"].previous, cases["downgrade"].candidate)
        self.assertNotEqual(cases["upgrade"].candidate, cases["upgrade"].previous)

    def test_missing_version_removes_only_the_main_version_line(self):
        cases = {c.name: c for c in self.cases}
        clean = cases["clean"].candidate
        missing = cases["missing-version"]
        main = "field-notes/field-notes.php"
        lines = clean[main].splitlines(keepends=True)
        versions = [line for line in lines if line.startswith("Version:")]
        self.assertEqual(len(versions), 1)
        lines.remove(versions[0])
        self.assertEqual(missing.candidate, {**clean, main: "".join(lines)})
        self.assertEqual(missing.expected, ("error:VERSION",))

    def test_strict_changes_only_the_exit_policy(self):
        index = {r["name"]: r for r in lab.build(self.root, self.cases)}
        normal, strict = index["php-floor"], index["strict-floor"]
        self.assertEqual(normal["sha256"], strict["sha256"])
        self.assertEqual(normal["expected"], strict["expected"])
        self.assertEqual((normal["exit"], strict["exit"]), (0, 1))

    def cli(self, *args):
        return subprocess.run([sys.executable, lab.__file__, *args], cwd=self.root,
                              capture_output=True, text=True, timeout=20)

    def test_never_replace_an_existing_export(self):
        self.assertEqual(self.cli("--case", "clean", "--export", "out").returncode, 0)
        self.assertEqual(self.cli("--export", "out").returncode, 2)
        manifest = json.loads((self.root / "out" / "manifest.json").read_bytes())
        self.assertEqual([r["name"] for r in manifest], ["clean"])

    def test_wrong_reason_cannot_pass(self):
        fake = self.root / "fake.py"
        fake.write_text('print(\'{"ok":false,"findings":[{"level":"error","code":"TAG"}]}\')\n'
                        'raise SystemExit(1)\n', encoding="utf-8")
        result = self.cli("--checker", fake, "--case", "downgrade", "--json")
        self.assertEqual(result.returncode, 1)
        self.assertFalse(json.loads(result.stdout)[0]["Checker"]["matched"])

    def test_inconsistent_or_unreadable_output_is_a_runner_error(self):
        fake = self.root / "fake.py"
        for text in ('{"ok":false,"findings":[]}', 'not json'):
            with self.subTest(text=text):
                fake.write_text(f"print({text!r})\n", encoding="utf-8")
                result = self.cli("--checker", fake, "--case", "clean")
                self.assertEqual(result.returncode, 2)
                self.assertIn("clean with fake.py", result.stderr)


if __name__ == "__main__":
    unittest.main()
