"""结构性质的属性测试。

这些测试断言的是"三个零"——它们是 top-k 作为选择算子的必然结果，
所以可以被断言，而不是被"观察到"。

注意：MB（MemoryBank）的路径独立性在数学上同样成立，但它的随机遗忘会引入
采样噪声（不同写入顺序导致 rid 不同，被抹掉的记录可能是不同极性的）。
所以对 MB 只断言"不显著"，对 GA / TOPK 断言精确为零。这是有意的宽松，
不是掩盖——README 里写明了。
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from prefdyn import experiments as E


class TestSaturation(unittest.TestCase):
    def test_saturation_equals_k(self):
        """第 k+1 个同质事件不改变 top-k 集合，因此饱和点恰为 k。"""
        for k in (4, 8, 16):
            rows = E.t1_dose("GA", k=k, nmax=k + 4)
            self.assertEqual(E.hard_saturation(rows), k, f"k={k}")

    def test_dynamics_has_no_hard_saturation(self):
        """动力学侧边际效应恒为正（无硬零）。"""
        rows = E.t1_dose_dyn(nmax=40)
        for n, _, g in rows[1:]:
            self.assertGreater(g, 0.0, f"N={n}")


class TestPathIndependence(unittest.TestCase):
    def test_retrieval_is_path_independent(self):
        """终态集合相同 -> 检索输出相同，与写入顺序无关。"""
        for kind in ("GA", "TOPK"):
            _, _, d = E.t2_path(kind, k=8)
            self.assertEqual(d, 0.0, kind)

    def test_memorybank_is_path_independent_within_noise(self):
        _, _, d = E.t2_path("MB", k=8)
        self.assertLessEqual(d, 1e-6)

    def test_dynamics_is_path_dependent(self):
        """善意不可预存（损伤下界为 0），故两路径终态不同。"""
        _, _, d = E.t2_path_dyn()
        self.assertGreater(d, 0.01)


class TestRecovery(unittest.TestCase):
    def test_memorybank_half_life_ignores_magnitude(self):
        """S 只随访问次数增长，事件强度不是字段。"""
        _, base = E.t3_tau("MB")
        half = [b[1] for b in base]
        self.assertLess(max(half) - min(half), 1e-9)

    def test_dynamics_half_life_grows_with_magnitude(self):
        dyn, _ = E.t3_tau("MB")
        half = [h for _, h in dyn]
        self.assertEqual(half, sorted(half))
        self.assertGreater(half[-1] / half[0], 1.5)


class TestRepair(unittest.TestCase):
    def test_repair_has_no_positive_contribution(self):
        """修复记录在检索范式里没有撤销语义，收益恒为 0。"""
        d = E.t4_relapse("GA", k=8, n_new=0)
        self.assertAlmostEqual(d["repair_benefit"], 0.0, places=9)

    def test_repair_record_is_evicted(self):
        """追加足够多同类冲突后，修复记录掉出 top-k。"""
        d = E.t4_relapse("GA", k=8, n_new=8)
        self.assertFalse(d["repair_in_topk"])
        self.assertGreater(d["repair_rank"], 8)

    def test_dynamics_repair_keeps_residual_benefit(self):
        d = E.t4_relapse_dyn(n_new=8)
        self.assertGreater(d["repair_benefit"], 0.0)


class TestGeneralization(unittest.TestCase):
    def test_retrieval_has_zero_offaxis_slope(self):
        g = E.t5_gradient("GA", k=8)
        self.assertAlmostEqual(E.slope_offaxis(g, "retrieval"), 0.0, places=9)
        self.assertAlmostEqual(E.level_offaxis(g, "retrieval"), 0.0, places=9)

    def test_context_inference_is_flat_but_high(self):
        g = E.t5_gradient("GA", k=8)
        self.assertAlmostEqual(E.slope_offaxis(g, "global"), 0.0, places=9)
        self.assertGreater(E.level_offaxis(g, "global"), 0.1)

    def test_dynamics_produces_a_gradient(self):
        g = E.t5_gradient("GA", k=8)
        self.assertLess(E.slope_offaxis(g, "dynamics"), -0.1)


class TestShippedBaseline(unittest.TestCase):
    """官方实现作为一等基线。它存在的意义是让"结论是否依赖我的简化"可被检验。"""

    def test_shipped_reproduces_saturation(self):
        """官方权重下 T1 仍在 N=k 饱和（结论不依赖等权简化）。"""
        rows = E.t1_dose("GA_SHIPPED", k=8, nmax=20)
        self.assertEqual(E.hard_saturation(rows), 8)

    def test_shipped_has_zero_offaxis_slope(self):
        """官方权重下跨轴泛化仍为 0。"""
        g = E.t5_gradient("GA_SHIPPED", k=8)
        self.assertAlmostEqual(E.slope_offaxis(g, "retrieval"), 0.0, places=9)

    def test_shipped_path_difference_is_nonzero(self):
        """官方时近项按列表序号，时间戳并列时顺序影响打分 -> 路径差非零。

        这条测试记录的是对原结论的反转，不是 bug。见 AUDIT.md §2.5。
        """
        _, _, d = E.t2_path("GA_SHIPPED", k=8)
        self.assertGreater(d, 0.05)


class TestOrderSensitivity(unittest.TestCase):
    def test_order_only_matters_when_relevance_is_weak(self):
        """相关度足够时顺序无关；相关度弱时顺序主导结果。"""
        r = E.t9_order_sensitivity("GA_SHIPPED", k=8, n_harm=3)
        topic = [r[("topic", o)] for o in ("harms_last", "harms_first", "shuffled")]
        chars = [r[("chars", o)] for o in ("harms_last", "harms_first", "shuffled")]
        self.assertLess(max(topic) - min(topic), 1e-9)
        self.assertGreater(max(chars) - min(chars), 0.3)


class TestConsolidation(unittest.TestCase):
    """维护算子（摘要/合并）是否保住剂量。这是判断"检索范式能否自救"的关键。"""

    def test_raw_saturates_at_k(self):
        Ns, out = E.t10_consolidation(kind="GA", k=8)
        raw = out[("raw", True)]
        self.assertAlmostEqual(raw[-1], raw[Ns.index(9)], places=9)

    def test_vague_summary_is_worse_than_no_maintenance(self):
        Ns, out = E.t10_consolidation(kind="GA", k=8)
        raw, vague = out[("raw", True)], out[("consol_vague", True)]
        self.assertLess(vague[4], raw[4])          # 同期更低

    def test_count_preserving_summary_breaks_the_ceiling(self):
        Ns, out = E.t10_consolidation(kind="GA", k=8)
        raw, cnt = out[("raw", True)], out[("consol_count", True)]
        self.assertGreater(cnt[-1], raw[-1] + 0.1)

    def test_advantage_lives_in_the_reader_not_the_store(self):
        """保留数字但读者读不出 -> 与"丢失次数"完全一致。

        这条断言把优势归因钉死在"解码能力"上：存储里存了数字不算数。
        """
        Ns, out = E.t10_consolidation(kind="GA", k=8)
        self.assertEqual([round(x, 9) for x in out[("consol_count", False)]],
                         [round(x, 9) for x in out[("consol_vague", False)]])


if __name__ == "__main__":
    unittest.main()
