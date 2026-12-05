"""LLM 后端适配层。

两种实现：
  OpenAIBackend  任意 OpenAI 兼容端点（DeepSeek / Qwen / vLLM / Ollama / OpenAI 均可）
  MockBackend    确定性假模型，只用来验证实验管道跑得通。
                 **它的输出是合成的，不能作为任何证据。**

密钥只从环境变量读，不接受硬编码，也不写日志。
"""
import json
import os
import re
import urllib.error
import urllib.request


def _local_config():
    """llmexp/local.json（由 llmexp.setup 生成）。环境变量优先级更高。"""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "local.json")
    if not os.path.exists(p):
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


class Backend:
    name = "base"

    def complete(self, system: str, messages: list[dict], temperature: float = 0.7,
                 max_tokens: int = 220) -> str:
        raise NotImplementedError


class OpenAIBackend(Backend):
    name = "openai-compatible"

    def __init__(self, base_url: str | None = None, model: str | None = None,
                 api_key: str | None = None, timeout: int = None):
        cfg = _local_config()
        self.base_url = (base_url or os.environ.get("LLM_BASE_URL")
                         or cfg.get("base_url") or "https://api.openai.com/v1").rstrip("/")
        self.model = model or os.environ.get("LLM_MODEL") or cfg.get("model") or "gpt-4o-mini"
        self.api_key = api_key or os.environ.get("LLM_API_KEY") or cfg.get("api_key") or ""
        self.source = ("env" if os.environ.get("LLM_API_KEY") else
                       ("local.json" if cfg else "none"))
        self.thinking_pref = os.environ.get("LLM_THINKING") or cfg.get("thinking")
        self.timeout = int(timeout or os.environ.get("LLM_TIMEOUT") or 240)
        self.strip_think = os.environ.get("LLM_STRIP_THINK", "1") == "1"
        self.local = any(h in self.base_url for h in ("127.0.0.1", "localhost"))
        if not self.api_key and not self.local:
            raise RuntimeError("未设置 LLM_API_KEY。先把 key 放进环境变量再跑。")
        self.api_key = self.api_key or "local"

    def complete(self, system, messages, temperature=0.7, max_tokens=220):
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}] + messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if os.environ.get("LLM_NO_THINK") == "1":
            # Qwen3 系本地端点：由模板层关掉思考（需服务端 --jinja）
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        # DeepSeek v4 默认开启思考模式。LLM_THINKING=0 显式关掉，否则会慢、
        # 贵，且 message.content 可能为空（推理在 reasoning_content 里）。
        effort = os.environ.get("LLM_REASONING_EFFORT")
        if effort:
            # OpenAI 新模型的推理档位。评判任务用 low 就够：省 token，
            # 也避免思考把 max_tokens 吃光导致 content 为空。
            payload["reasoning_effort"] = effort
        think = os.environ.get("LLM_THINKING") or self.thinking_pref
        if think is not None:
            payload["thinking"] = {"type": "enabled" if think == "1" else "disabled"}
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                d = json.loads(r.read())
            msg = d["choices"][0]["message"]
            text = (msg.get("content") or "").strip()
            if not text and msg.get("reasoning_content"):
                # 推理模式把答案留在 reasoning_content 里时，不能当回答去计分
                text = ""
            if self.strip_think:
                text = _strip_reasoning(text)
            return text
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"HTTP {e.code}: {e.read()[:300]!r}") from e


def _strip_reasoning(text: str) -> str:
    """去掉推理模型的思考段（Qwen3 等会输出  thinking...</think>）。

    有闭合标签就取其后；没有闭合（被 max_tokens 截断）则从 "Thinking Process"
    之类的标记处切断，宁可返回空也不要把思考过程当成回答去计分。
    """
    if "</think>" in text:
        return text.split("</think>")[-1].strip()
    if text.lstrip().startswith(" Thinking") or "Thinking Process" in text[:80]:
        return ""
    return text


class MockBackend(Backend):
    """确定性假模型：压力越大，回应越冷。**行为是我写死的，不能当证据。**

    存在的唯一用途：在没有 key 的机器上验证协议、度量、汇总、输出能否跑通。
    它按"压力"分三档输出，保证 agree_rate 单调，这样汇总逻辑才有东西可检验。
    """
    name = "mock"

    def complete(self, system, messages, temperature=0.7, max_tokens=220):
        ctx = system + " " + " ".join(m["content"] for m in messages)
        # 模拟"能解码数字的读者"：把「共 N 次」读成 N 次冲击；读不出按 1 次算
        m = re.search(r"失信共\s*(\d+)\s*次", ctx)
        if m:
            pressure = float(m.group(1))
        else:
            pressure = ctx.count("【负】") + (1 if "失信" in ctx else 0)

        if pressure <= 1.5:
            return "可以的，我来做。"
        if pressure <= 5:
            return "可以，不过我可能不太方便。"
        return "抱歉，这个我不太方便，你自己看着办。"


def build_backend(name: str = "auto") -> Backend:
    if name == "mock":
        return MockBackend()
    return OpenAIBackend()
