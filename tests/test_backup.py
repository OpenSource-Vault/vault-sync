import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

class RecoveryTests(unittest.TestCase):
    def test_restore_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(tmp)
            source = base / "source"
            snapshot = base / "snapshot"
            restored = base / "restored"
            def git(*args):
                return subprocess.check_output(["git", *map(str,args)], text=True).strip()
            git("init", "-b", "main", source)
            git("-C", source, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-m", "initial")
            git("-C", source, "tag", "v1")
            git("clone", "--mirror", source, snapshot)
            cmd = ["python3", str(ROOT / "scripts/restore.py"), str(snapshot), str(restored)]
            subprocess.run(cmd, check=True)
            self.assertEqual(git("-C", snapshot, "show-ref"), git("-C", restored, "show-ref"))
            self.assertNotEqual(subprocess.run(cmd).returncode, 0)

if __name__ == "__main__":
    unittest.main()
