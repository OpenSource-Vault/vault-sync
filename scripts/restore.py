import argparse
import pathlib
import subprocess

def main():
    p = argparse.ArgumentParser()
    p.add_argument("snapshot")
    p.add_argument("destination")
    a = p.parse_args()
    source = pathlib.Path(a.snapshot).resolve(strict=True)
    dest = pathlib.Path(a.destination).resolve()
    if dest.exists():
        p.error("Destination must not exist")
    subprocess.run(["git","-C",str(source),"fsck","--full"],check=True)
    subprocess.run(["git","clone","--mirror","--no-local","--",str(source),str(dest)],check=True)
    subprocess.run(["git","-C",str(dest),"fsck","--full"],check=True)

if __name__ == "__main__":
    main()
