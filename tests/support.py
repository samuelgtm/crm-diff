import json
import shutil
import tempfile
from pathlib import Path
from unittest import TestCase

from crm_reconcile.baseline import EXAMPLE


class StagedCase(TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "fixture"
        self.reset_case()

    def reset_case(self):
        shutil.copytree(EXAMPLE, self.root, dirs_exist_ok=True)

    def replace(self, filename, old, new, side="staged"):
        path = self.root / side / filename
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="")

    def edit_json(self, name, edit):
        path = self.root / name
        value = json.loads(path.read_text(encoding="utf-8"))
        edit(value)
        path.write_text(json.dumps(value), encoding="utf-8")
