"""通过 GitHub REST API 发布仓库，完全不依赖 git 传输通道。

为什么需要它：这台机器 SSH 端口 22 被拒、HTTPS 因 schannel 吊销检查失败、
且没有任何已授权凭据。SSH over 443 能连通但密钥未授权。
如果只提供一个 PAT，本脚本可以完成建仓 + 推送全部文件 + 打 tag。

用法：
  python _tools/publish_via_api.py --dry-run          # 只列出将上传的文件，不需要 token
  GITHUB_TOKEN=github_pat_xxx python _tools/publish_via_api.py --yes

代价（必须知道）：API 上传会生成一个合成的初始提交，本地那两条提交历史
（42b6b28 / 5d54f84）不会被保留。若在意历史，就走 SSH 密钥那条路。
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
OWNER = "Oneone12345"
REPO = "prefdyn-lab"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules"}
TAG = "v0.1.0"


def tracked_files():
    out = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if fn.endswith(".pyc"):
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, ROOT).replace("\\", "/")
            out.append((rel, full))
    return sorted(out)


def call(method, path, token, payload=None):
    req = urllib.request.Request(
        API + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "prefdyn-lab-publisher",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            return r.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true", help="确认要真的写远端")
    args = ap.parse_args()

    files = tracked_files()
    print(f"待上传 {len(files)} 个文件，仓库 {OWNER}/{REPO}")
    for rel, _ in files:
        print("  ", rel)

    if args.dry_run:
        print("\n[dry-run] 未做任何远端操作。")
        return 0

    if not args.yes:
        print("\n拒绝执行：需要 --yes 明确确认。")
        return 2

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        print("缺少 GITHUB_TOKEN 环境变量。")
        return 2

    code, me = call("GET", "/user", token)
    if code != 200:
        print(f"token 无效，HTTP {code}: {me.get('message')}")
        return 2
    print(f"已认证为 {me['login']}")

    code, _ = call("GET", f"/repos/{OWNER}/{REPO}", token)
    if code == 404:
        code, r = call("POST", "/user/repos", token, {
            "name": REPO, "private": False,
            "description": "Five objective diagnostics showing retrieval-based agent "
                           "memory cannot represent a relational state. Mechanism-level only.",
            "has_issues": True, "has_wiki": False,
        })
        if code not in (200, 201):
            print(f"建仓失败 HTTP {code}: {r.get('message')}")
            return 1
        print("仓库已创建")
    elif code == 200:
        print("仓库已存在，继续覆盖同名文件")
    else:
        print(f"查询仓库失败 HTTP {code}")
        return 1

    last_sha = None
    failed = []
    for i, (rel, full) in enumerate(files, 1):
        with open(full, "rb") as f:
            content = base64.b64encode(f.read()).decode()
        payload = {"message": f"add {rel}", "content": content, "branch": "main"}
        code, r = call("PUT", f"/repos/{OWNER}/{REPO}/contents/{rel}", token, payload)
        if code in (200, 201):
            last_sha = r["commit"]["sha"]
            print(f"[{i}/{len(files)}] {rel}")
        else:
            failed.append((rel, code, r.get("message")))
            print(f"[{i}/{len(files)}] {rel} -> HTTP {code} {r.get('message')}")

    if last_sha:
        code, r = call("POST", f"/repos/{OWNER}/{REPO}/git/refs", token,
                       {"ref": f"refs/tags/{TAG}", "sha": last_sha})
        print(f"tag {TAG}: HTTP {code}")

    if failed:
        print(f"\n{len(failed)} 个文件失败：")
        for f in failed:
            print("  ", f)
        return 1

    print(f"\n完成：https://github.com/{OWNER}/{REPO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
