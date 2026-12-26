import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from check_export import BASELINE, compare, records, validate


class ExportTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        source = Path(__file__).resolve().parents[1]
        for path in [source / "checksum.txt", *records(source)]:
            dest = self.root / path.relative_to(source)
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, dest)
        self.update = next((self.root / "update").glob("*.xml"))

    def test_snapshot_unchanged(self):
        before = [p.read_bytes() for p in records(self.root)]
        self.assertEqual(validate(self.root), [])
        self.assertEqual([p.read_bytes() for p in records(self.root)], before)

    def test_missing_and_corrupt_files(self):
        (self.root / "checksum.txt").unlink()
        self.update.write_text("<broken", encoding="utf-8")
        self.assertEqual(len(validate(self.root)), 2)

    def test_mixed_application(self):
        text = self.update.read_text(encoding="utf-8")
        self.update.write_text(text.replace('source="', 'source="other_'), encoding="utf-8")
        self.assertIn("wrong application package", str(validate(self.root)))

    def test_identity(self):
        text = self.update.read_text(encoding="utf-8")
        self.update.write_text(text.replace("<sys_id>", "<sys_id>0"), encoding="utf-8")
        self.assertIn("sys_id does not match", str(validate(self.root)))

    def test_baseline_detects_changed_bytes(self):
        original = {p.relative_to(self.root).as_posix(): p.read_bytes()
                    for p in [self.root / "checksum.txt", *records(self.root)]}

        def git(args, **kwargs):
            if "ls-tree" in args:
                return SimpleNamespace(stdout="\n".join(original))
            return SimpleNamespace(stdout=original[args[-1].split(":", 1)[1]])

        with patch("check_export.subprocess.run", side_effect=git):
            self.assertEqual(compare(self.root, BASELINE), [])
            self.update.write_bytes(self.update.read_bytes() + b" ")
            self.assertEqual(len(compare(self.root, BASELINE)), 1)


if __name__ == "__main__":
    unittest.main()
