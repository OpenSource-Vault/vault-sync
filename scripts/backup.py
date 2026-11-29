import argparse
import pathlib
import re
import subprocess

def main():
    p = argparse.ArgumentParser()
    p.add_argument("source")
    p.add_argument("destination")
    a = p.parse_args()
    if not re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\.git", a.source):
        p.error("Expected a GitHub HTTPS clone URL")
    dest = pathlib.Path(a.destination).resolve()
    if dest.exists():
        p.error("Destination must not exist; existing snapshots are protected")
    subprocess.run(["git", "-c", "protocol.file.allow=never", "clone", "--mirror", "--", a.source, str(dest)], check=True)
    subprocess.run(["git", "-C", str(dest), "fsck", "--full"], check=True)

if __name__ == "__main__":
    main()
