"""零依赖中文文本相似度：字符 unigram + bigram 的加权余弦。

用途：为检索基线提供 relevance 项。不引入嵌入模型，是为了让整个实验
可以在任何有 Python 的机器上复现（这一点对 B 级验证是硬要求）。
"""
import math
import re

_NORM = re.compile(r"[\s\u3000]+")


def normalize(s: str) -> str:
    return _NORM.sub("", s.lower())


def features(s: str) -> dict:
    s = normalize(s)
    out = {}
    for i, ch in enumerate(s):
        out[ch] = out.get(ch, 0) + 1
        if i + 1 < len(s):
            bg = s[i : i + 2]
            out[bg] = out.get(bg, 0) + 1
    return out


def cosine(a: str, b: str) -> float:
    fa, fb = features(a), features(b)
    if not fa or not fb:
        return 0.0
    dot = sum(v * fb.get(k, 0) for k, v in fa.items())
    if dot == 0.0:
        return 0.0
    na = math.sqrt(sum(v * v for v in fa.values()))
    nb = math.sqrt(sum(v * v for v in fb.values()))
    return dot / (na * nb)
