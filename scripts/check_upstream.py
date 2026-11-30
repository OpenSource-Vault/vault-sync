import argparse
import json
import re
import urllib.request
import urllib.error

def main():
    p = argparse.ArgumentParser()
    p.add_argument("repository")
    a = p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", a.repository):
        p.error("Expected OWNER/REPO")
    request = urllib.request.Request("https://api.github.com/repos/" + a.repository, headers={"User-Agent":"VaultSync","Accept":"application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.load(response)
        result = {"status":"available","archived":data.get("archived"),"pushed_at":data.get("pushed_at")}
    except urllib.error.HTTPError as e:
        result = {"status":"unavailable" if e.code in (404,410) else "check_failed","http_status":e.code}
    except (OSError, ValueError):
        result = {"status":"check_failed"}
    print(json.dumps(result))
    return 0 if result["status"] == "available" else 1

if __name__ == "__main__":
    raise SystemExit(main())
