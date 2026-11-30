import argparse
import pathlib
import subprocess
import sys
import tempfile
import re

def main():
    p = argparse.ArgumentParser()
    p.add_argument("source")
    p.add_argument("destination")
    p.add_argument("snapshot_root")
    a = p.parse_args()
    if not re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\.git", a.source):
        p.error("Invalid source")
    if not re.fullmatch(r"https://github\.com/OpenSource-Vault/mirror-[A-Za-z0-9_.-]+\.git", a.destination):
        p.error("Invalid destination")
    root = pathlib.Path(a.snapshot_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    run = pathlib.Path(tempfile.mkdtemp(prefix="snapshot-", dir=root))
    snapshot = run / "repo.git"
    scripts = pathlib.Path(__file__).resolve().parent
    subprocess.run([sys.executable, str(scripts/"backup.py"), a.source, str(snapshot)], check=True)
    subprocess.run([sys.executable, str(scripts/"publish.py"), str(snapshot), a.destination], check=True)
    print("Snapshot retained:", snapshot)

if __name__ == "__main__":
    main()
