import argparse
import pathlib
import re
import subprocess


def publish(path, destination):
    def git(*args):
        return subprocess.run(['git', '-C', str(path), *args], check=True, text=True, stdout=subprocess.PIPE).stdout
    if git('rev-parse', '--is-bare-repository').strip() != 'true':
        raise ValueError('Expected bare snapshot')
    git('fsck', '--full')
    refs = git('for-each-ref', '--format=%(refname)', 'refs/heads', 'refs/tags').splitlines()
    if not refs:
        raise ValueError('No branches or tags to publish')
    git('-c', 'push.followTags=false', 'push', '--atomic', '--no-verify', '--', destination, *[r + ':' + r for r in refs])


def main():
    p = argparse.ArgumentParser()
    p.add_argument('snapshot')
    p.add_argument('destination')
    a = p.parse_args()
    if not re.fullmatch(r'https://github\.com/OpenSource-Vault/mirror-[A-Za-z0-9_.-]+\.git', a.destination):
        p.error('Destination must be an OpenSource-Vault mirror repository')
    publish(pathlib.Path(a.snapshot).resolve(strict=True), a.destination)


if __name__ == '__main__':
    main()
