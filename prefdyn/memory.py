"""三个检索式记忆系统的忠实复现（基线）。

设计原则：基线必须"最强"，否则测出来的缺陷是稻草人的缺陷。
所以：
  1. 实现的是公开文献里可查的机制，不是简化版
  2. relevance 用"完美话题分类器"（同轴 = 高相关），避免把缺陷归因于
     粗糙的字符相似度。跨轴时仍然按文本相似度细排，保证排序有区分度。

  GA  : Generative Agents (Park et al., 2023)
        score = (recency + importance + relevance) / 3；recency = decay^hours
  MB  : MemoryBank (Zhong et al., 2024)
        保留率 R = exp(-t/S)，S = 1 + 访问次数；检索在存活记录中按相关度排序
  TOPK: 纯相关度 top-k（最朴素 RAG 基线）
"""
import math
import random
from dataclasses import dataclass

from . import textsim


@dataclass
class Record:
    rid: int
    text: str
    ts: float
    importance: float = 5.0
    axis: str = ""
    valence: float = 0.0
    access: int = 0
    last_access_ts: float = 0.0
    alive: bool = True


class BaseMemory:
    kind = "base"

    def __init__(self, k: int = 8, seed: int = 0):
        self.k = k
        self.records: list[Record] = []
        self._next = 0
        self.rng = random.Random(seed)

    def add(self, text, ts, importance=5.0, axis="", valence=0.0):
        r = Record(self._next, text, ts, importance, axis, valence, 0, ts)
        self._next += 1
        self.records.append(r)
        return r

    @staticmethod
    def relevance(r: Record, query: str, qaxis: str) -> float:
        c = textsim.cosine(query, r.text)
        if qaxis and r.axis == qaxis:
            return 0.85 + 0.15 * c          # 同轴：话题必然相关，按文本细排
        return 0.05 * c                      # 异轴：只能靠字面命中

    def _score(self, r, query, ts, qaxis):
        raise NotImplementedError

    def retrieve(self, query, ts, k=None, qaxis=""):
        k = self.k if k is None else k
        cands = [r for r in self.records if r.alive]
        scored = sorted(((self._score(r, query, ts, qaxis), r) for r in cands),
                        key=lambda t: t[0], reverse=True)
        picked = scored[:k]
        for _, r in picked:
            r.access += 1
            r.last_access_ts = ts
        return picked

    def all_scores(self, query, ts, qaxis=""):
        return [(self._score(r, query, ts, qaxis), r) for r in self.records if r.alive]


class GenerativeAgentsMemory(BaseMemory):
    kind = "GA"

    def __init__(self, k=8, seed=0, recency_decay=0.995):
        super().__init__(k, seed)
        self.decay = recency_decay

    def _score(self, r, query, ts, qaxis):
        hours = max(0.0, (ts - r.ts) / 3600.0)
        recency = self.decay ** hours
        return (recency + r.importance / 10.0 + self.relevance(r, query, qaxis)) / 3.0


class MemoryBankMemory(BaseMemory):
    kind = "MB"

    @staticmethod
    def retention(r, ts):
        """时间以「天」为单位。用小时会让 63% 记录单次检索即被抹掉，不符合原论文的量级。"""
        S = 1.0 + r.access
        days = max(0.0, (ts - r.last_access_ts) / 86400.0)
        return math.exp(-days / S)

    def retrieve(self, query, ts, k=None, qaxis=""):
        for r in self.records:
            if r.alive and self.rng.random() > self.retention(r, ts):
                r.alive = False
        return super().retrieve(query, ts, k, qaxis)

    def _score(self, r, query, ts, qaxis):
        return self.relevance(r, query, qaxis) * self.retention(r, ts)


class PlainTopK(BaseMemory):
    kind = "TOPK"

    def _score(self, r, query, ts, qaxis):
        return self.relevance(r, query, qaxis)


MEMS = {"GA": GenerativeAgentsMemory, "MB": MemoryBankMemory, "TOPK": PlainTopK}


def build(kind, k=8, seed=0):
    return MEMS[kind](k=k, seed=seed)
