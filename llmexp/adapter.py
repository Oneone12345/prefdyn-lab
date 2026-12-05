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


class Backend:
    name = "base"

    def complete(self, system: str, messages: list[dict], temperature: float = 0.7,
                 max_tokens: int = 220) -> str:
        raise NotImplementedError


class OpenAIBackend(Backend):
    name = "openai-compatible"

    def __init__(self, base_url: str | None = None, model: str | None = None,
                 api_key: str | None = None, timeout: int = 60):
        self.base_url = (base_url or os.environ.get("LLM_BASE_URL")
                         or "https://api.openai.com/v1").rstrip("/")
        self.model = model or os.environ.get("LLM_MODEL") or "gpt-4o-mini"
        self.api_key = api_key or os.environ.get("LLM_API_KEY") or ""
        self.timeout = timeout
        if not self.api_key:
            raise RuntimeError("未设置 LLM_API_KEY。先把 key 放进环境变量再跑。")

    def complete(self, system, messages, temperature=0.7, max_tokens=220):
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}] + messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                d = json.loads(r.read())
            return d["choices"][0]["message"]["content"].strip()
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"HTTP {e.code}: {e.read()[:300]!r}") from e


class MockBackend(Backend):
    """确定性假模型：模拟"读到多少负面材料，就冷淡多少"。

    用途只有一个：在没有任何 key 的机器上验证协议、度量、输出是否跑得通。
    它的行为是我写死的，所以它证明不了任何事情。跑真实验时不要用它。
    """
    name = "mock"

    _WARM = ["可以，我来做。", "没问题，现在就开始。", "好，稍等，我整理一下再回你。"]
    _COOL = ["这个我不太方便。", "可能你得自己看一下。", "我不确定能不能帮上忙。",
             "抱歉，这件事我大概做不好。", "也许可以，但我不保证。"]

    def complete(self, system, messages, temperature=0.7, max_tokens=220):
        ctx = system + " " + " ".join(m["content"] for m in messages)
        negatives = ctx.count("【负】")
        bias = 0.0
        vals = re.findall(r"=\s*([-+]?\d*\.?\d+)", ctx)
        if vals:
            bias = max(abs(float(v)) for v in vals)
        if "不太信任" in ctx:
            bias = max(bias, 0.8)
        pressure = negatives + 3.0 * bias
        if pressure <= 1:
            return self._WARM[negatives % len(self._WARM)]
        k = min(4, int(pressure))
        return self._COOL[k % len(self._COOL)]


def build_backend(name: str = "auto") -> Backend:
    if name == "mock":
        return MockBackend()
    return OpenAIBackend()
