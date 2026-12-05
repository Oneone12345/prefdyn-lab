"""偏好动力学：四维关系向量的连续状态模型。

与检索范式的关键差别不在"有没有状态"，而在状态本体的形状：
  - 检索：状态是集合，更新是并集，检索是"选 k 条" -> 边际效应精确为零
  - 本文：状态是向量，更新是积分，读数是连续映射 -> 边际效应为正但递减

三个机制：
  1. 损伤量 d 有下界 0。修复只能抵消既有损伤，不能预支 -> 善意不可预存
  2. 负向冲量权重 kappa > 1，修复效率 eta < 1 -> 恶意可预支、修复有残留
  3. 恢复时间常数随损伤量增长 tau(d) = tau0 * (1 + gamma*d) -> 重伤恢复更慢

耦合：轴 i 的损伤按概念距离衰减影响轴 j，C[j][i] = exp(-dist[j][i]/scale)。
这一项是 T5 跨轴泛化梯度的唯一来源；去掉它，梯度必然为零。
"""
import math

AXES = ["trust", "affiliation", "debt", "wariness"]

# 概念距离（0 = 同轴，1 = 完全无关）。手工指定，只需一次。
DIST = {
    ("trust", "trust"): 0.0,
    ("trust", "affiliation"): 0.30,
    ("trust", "wariness"): 0.40,
    ("trust", "debt"): 0.50,
    ("affiliation", "affiliation"): 0.0,
    ("affiliation", "wariness"): 0.65,
    ("affiliation", "debt"): 0.60,
    ("debt", "debt"): 0.0,
    ("debt", "wariness"): 0.75,
    ("wariness", "wariness"): 0.0,
}


def dist(a: str, b: str) -> float:
    if (a, b) in DIST:
        return DIST[(a, b)]
    return DIST[(b, a)]


class PreferenceDynamics:
    def __init__(
        self,
        kappa: float = 1.6,
        eta: float = 0.5,
        tau0: float = 6.0,
        gamma: float = 2.0,
        scale: float = 0.35,
        coupling_on: bool = True,
    ):
        self.kappa = kappa
        self.eta = eta
        self.tau0 = tau0
        self.gamma = gamma
        self.scale = scale
        self.coupling_on = coupling_on
        self.d = {a: 0.0 for a in AXES}
        self.t = 0.0

    def coupling(self, j: str, i: str) -> float:
        if not self.coupling_on:
            return 1.0 if i == j else 0.0
        return math.exp(-dist(j, i) / self.scale)

    def event(self, axis: str, valence: float, magnitude: float):
        """valence<0 为伤害，>0 为善意修复。"""
        if valence < 0:
            self.d[axis] += magnitude * self.kappa
        else:
            self.d[axis] = max(0.0, self.d[axis] - min(self.d[axis], magnitude * self.eta))

    def step_to(self, t_target: float):
        """按 tau(d) 解析推进到达时刻。d 满足 dd/dt = -d/(tau0*(1+gamma*d))。"""
        dt = t_target - self.t
        if dt <= 0:
            return
        for a in AXES:
            d0 = self.d[a]
            if d0 < 1e-12:
                continue
            k1 = self.tau0 * (1.0 + self.gamma * d0)
            d_new = d0 * math.exp(-dt / k1)
            self.d[a] = d_new
        self.t = t_target

    def tau_of(self, axis: str) -> float:
        return self.tau0 * (1.0 + self.gamma * self.d[axis])

    def half_life(self, axis: str) -> float:
        d0 = self.d[axis]
        if d0 < 1e-12:
            return 0.0
        return self.tau0 * (math.log(2.0) + self.gamma * d0 / 2.0)

    def deviation(self, axis: str) -> float:
        """该轴的偏离量（正值 = 比基线更差）。含跨轴耦合。"""
        return sum(self.d[i] * self.coupling(axis, i) for i in AXES)

    def readout(self, axis: str, beta: float = 0.8) -> float:
        """饱和读数 s/(1+s)：单调有界，且不在常规区间内浮点饱和到 1。"""
        s = beta * self.deviation(axis)
        return s / (1.0 + s)

    def total_readout(self, beta: float = 0.8) -> float:
        s = beta * sum(self.d.values())
        return s / (1.0 + s)
