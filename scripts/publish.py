import argparse
import pathlib
import re
import subprocess

def main():
    p = argparse.ArgumentParser()
    p.add_argument("snapshot")
    p.add_argument("destination")
    a = p.parse_args()
    if not re.fullmatch(r"https://github\.com/OpenSource-Vault/mirror-[A-Za-z0-9_.-]+\.git", a.destination):
        p.error("Destination must be an OpenSource-Vault mirror repository")
    path = pathlib.Path(a.snapshot).resolve()
    def git(*args):
        return subprocess.run(["git", "-C", str(path), *args], check=True, text=True, stdout=subprocess.PIPE).stdout
    if git("rev-parse", "--is-bare-repository").strip() != "true":
        p.error("Expected bare snapshot")
    git("fsck", "--full")
    refs = git("for-each-ref", "--format=%(refname)", "refs/heads", "refs/tags").splitlines()
    if not refs:
        p.error("No branches or tags to publish")
    # Atomic, non-forced push: never prune destination refs.
    git("push", "--atomic", "--", a.destination, *[r + ":" + r for r in refs])

if __name__ == "__main__":
    main()
