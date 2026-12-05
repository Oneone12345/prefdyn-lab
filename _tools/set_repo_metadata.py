"""设置仓库 description / topics / homepage。只需要一个 PAT。

用法：
  python _tools/set_repo_metadata.py --dry-run
  GITHUB_TOKEN=github_pat_xxx python _tools/set_repo_metadata.py --yes

所需 token 权限（fine-grained）：Administration: Read and write。
这是唯一需要写权限的两项元数据；代码本身已经通过 SSH 推送，不需要 token。
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
OWNER, REPO = "Oneone12345", "prefdyn-lab"

DESCRIPTION = ("Five objective diagnostics showing retrieval-based agent memory cannot "
               "represent a relational state. Mechanism-level only. Dependency-free, "
               "reproducible in 2 seconds.")

HOMEPAGE = f"https://github.com/{OWNER}/{REPO}/blob/main/docs/report.zh.md"

TOPICS = [
    "llm-agents", "agent-memory", "memory-architecture", "preference-dynamics",
    "trust-dynamics", "relational-state", "reproducibility", "negative-result",
    "python", "no-dependencies",
]


def call(method, path, token, payload=None):
    req = urllib.request.Request(
        API + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        method=method,
        headers={"Authorization": f"Bearer {token}",
                 "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json",
                 "User-Agent": "prefdyn-lab-metadata"},
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        body = e.read()
        try:
            return e.code, json.loads(body or b"{}")
        except Exception:
            return e.code, {"message": body[:200].decode("utf-8", "ignore")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true")
    args = ap.parse_args()

    print(f"repo      : {OWNER}/{REPO}")
    print(f"description: {DESCRIPTION}")
    print(f"homepage   : {HOMEPAGE}")
    print(f"topics     : {', '.join(TOPICS)} ({len(TOPICS)} 个，上限 20)")

    if args.dry_run:
        print("\n[dry-run] 未做任何远端操作。")
        return 0
    if not args.yes:
        print("\n拒绝执行：需要 --yes 明确确认。")
        return 2

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("缺少 GITHUB_TOKEN。")
        return 2

    code, me = call("GET", "/user", token)
    if code != 200:
        print(f"token 无效 HTTP {code}: {me.get('message')}")
        return 2
    print(f"\n已认证为 {me['login']}")

    code, r = call("PATCH", f"/repos/{OWNER}/{REPO}", token,
                   {"description": DESCRIPTION, "homepage": HOMEPAGE})
    print(f"description/homepage: HTTP {code}")
    if code != 200:
        print("  ", r.get("message"))

    code, r = call("PUT", f"/repos/{OWNER}/{REPO}/topics", token, {"names": TOPICS})
    print(f"topics: HTTP {code} -> {len(r.get('names', []))} 个生效")

    code, r = call("GET", f"/repos/{OWNER}/{REPO}", token)
    if code == 200:
        print(f"\n校验: description={'有' if r.get('description') else '无'} "
              f"topics={len(r.get('topics', []))} homepage={'有' if r.get('homepage') else '无'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
