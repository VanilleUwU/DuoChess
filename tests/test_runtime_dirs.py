import os
from pathlib import Path
import runpy
import shutil
import stat
import tempfile
import unittest


class RuntimeDirectoryTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "POSIX permissions required")
    def test_new_directories_private_and_existing_permissions_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module = root / "config.py"
            shutil.copyfile(Path(__file__).resolve().parents[1] / "config.py", module)
            existing = root / "templates"
            existing.mkdir()
            existing.chmod(0o750)
            previous = os.umask(0o022)
            try:
                runpy.run_path(str(module))
                runpy.run_path(str(module))
            finally:
                os.umask(previous)
            for name in ("engine", "config", "screenshots"):
                self.assertEqual(stat.S_IMODE((root / name).stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(existing.stat().st_mode), 0o750)
