"""发请求之前先看清发的是什么。

不联网、不花额度：把 urllib 换成捕获器，拿到将要发送的 JSON 并检查关键字段。
用途是拦住两类错误——参数形状不对（端点 400）、以及关键开关没生效（静默变慢/变空）。

用法：
  LLM_BASE_URL=https://api.deepseek.com LLM_MODEL=deepseek-flash \
  LLM_API_KEY=sk-x LLM_THINKING=0 python -m llmexp.preflight
"""
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from llmexp import context as C
from llmexp.adapter import build_backend

captured = {}


class _FakeResp:
    def __init__(self, body):
        self._b = body

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _fake_urlopen(req, timeout=None):
    captured["url"] = req.full_url
    captured["payload"] = json.loads(req.data.decode())
    return _FakeResp(json.dumps({"choices": [{"message": {"content": "好的。"}}]}).encode())


def main():
    backend = build_backend(os.environ.get("LLM_BACKEND", "auto"))
    urllib.request.urlopen = _fake_urlopen          # 只在本进程内替换

    lines = C.build_history(n=6, mode="count", layout="back", pad_pre=1400)
    system = C.system_for(lines)
    backend.complete(system, [{"role": "user", "content": C.PROBES[0]}], temperature=0.7)

    p = captured.get("payload", {})
    url = captured.get("url", "")

    print("URL      :", url)
    print("model    :", p.get("model"))
    print("max_tokens:", p.get("max_tokens"))
    print("messages :", len(p.get("messages", [])), "条")
    print("thinking :", json.dumps(p.get("thinking"), ensure_ascii=False))
    print("template :", json.dumps(p.get("chat_template_kwargs"), ensure_ascii=False))
    print("system首行:", (p.get("messages", [{}])[0].get("content") or "").splitlines()[0][:40])
    print("ctx字符  :", len(system))

    print("\n检查：")
    ok = True

    def chk(name, cond, hint=""):
        nonlocal ok
        print(f"  [{'OK' if cond else '!!'}] {name}" + (f"  {hint}" if not cond else ""))
        ok = ok and cond

    chk("URL 以 /chat/completions 结尾", url.endswith("/chat/completions"),
        "base_url 应为 https://api.deepseek.com（不带 /v1）")
    chk("model 非空", bool(p.get("model")), "LLM_MODEL 未设置")
    chk("thinking 已显式关闭", p.get("thinking") == {"type": "disabled"},
        "LLM_THINKING=0 未生效；若端点不认该字段会 400")
    chk("没有 Qwen 专用参数泄漏", "chat_template_kwargs" not in p,
        "LLM_NO_THINK 不该与 DeepSeek 同用")
    chk("system 含过往记录块", "【过往记录】" in (p.get("messages", [{}])[0].get("content") or ""))
    chk("max_tokens >= 100", (p.get("max_tokens") or 0) >= 100,
        "太小会被思考或长回复吃掉，产生空回答")

    print("\n" + ("预检通过，可以发真实请求。" if ok else "预检未通过，先修上面标 !! 的项。"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
