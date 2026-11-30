"""Giải dầm liên tục bằng phương pháp phần tử hữu hạn (ma trận độ cứng, dầm Euler-Bernoulli).

Quy ước: tải hướng xuống là dương; mômen dương khi căng thớ dưới; độ võng dương hướng xuống.
Độ cứng EI = 1 (kN·m²) → độ võng thực = w / EI_thực. Tiết diện không đổi dọc dầm
nên nội lực không phụ thuộc EI.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence, Tuple

import numpy as np


@dataclass
class Structure:
    lengths: List[float]            # chiều dài các đoạn (m), trái → phải
    supports: List[str]             # len = n_seg + 1; "free" | "pin" | "fixed"
    n_div: int = 40

    def __post_init__(self):
        self.x_nodes_seg = np.concatenate([[0.0], np.cumsum(self.lengths)])
        self.total = float(self.x_nodes_seg[-1])


@dataclass
class LoadCase:
    q: Sequence[float]                          # tải đều từng đoạn (kN/m, xuống)
    points: Sequence[Tuple[int, float, float]] = ()   # (đoạn, a từ đầu đoạn, P kN xuống)


@dataclass
class Result:
    x: np.ndarray       # tọa độ (m) – có điểm trùng tại vị trí bước nhảy lực cắt
    M: np.ndarray       # kN·m
    V: np.ndarray       # kN
    w: np.ndarray       # độ võng × EI (xuống dương)
    reactions: np.ndarray  # phản lực tại các gối (kN, hướng lên dương)


class BeamSolver:
    def __init__(self, st: Structure):
        self.st = st
        self._mesh_points = None

    def _mesh(self, cases: Sequence[LoadCase]):
        st = self.st
        pts = set()
        for i, L in enumerate(st.lengths):
            x0 = st.x_nodes_seg[i]
            for k in range(st.n_div + 1):
                pts.add(round(x0 + L * k / st.n_div, 9))
        for c in cases:
            for (iseg, a, _P) in c.points:
                pts.add(round(st.x_nodes_seg[iseg] + min(max(a, 0.0), st.lengths[iseg]), 9))
        xs = np.array(sorted(pts))
        # đoạn chứa mỗi phần tử
        seg_of_el = np.searchsorted(st.x_nodes_seg, (xs[:-1] + xs[1:]) / 2.0) - 1
        return xs, seg_of_el

    def solve(self, cases: Sequence[LoadCase]) -> List[Result]:
        st = self.st
        xs, seg_of_el = self._mesh(cases)
        nn = len(xs)
        ndof = 2 * nn
        K = np.zeros((ndof, ndof))
        for e in range(nn - 1):
            Le = xs[e + 1] - xs[e]
            ke = _k_elem(Le)
            idx = [2 * e, 2 * e + 1, 2 * e + 2, 2 * e + 3]
            K[np.ix_(idx, idx)] += ke
        fixed = []
        sup_nodes = []
        for j, s in enumerate(st.supports):
            n = int(np.argmin(np.abs(xs - st.x_nodes_seg[j])))
            sup_nodes.append(n)
            if s in ("pin", "fixed"):
                fixed.append(2 * n)
            if s == "fixed":
                fixed.append(2 * n + 1)
        free = np.setdiff1d(np.arange(ndof), fixed)
        Kff = K[np.ix_(free, free)]

        results = []
        for c in cases:
            F = np.zeros(ndof)
            Feq_el = []
            for e in range(nn - 1):
                Le = xs[e + 1] - xs[e]
                q = float(c.q[seg_of_el[e]])
                fe = np.array([-q * Le / 2, -q * Le ** 2 / 12, -q * Le / 2, q * Le ** 2 / 12])
                Feq_el.append(fe)
                F[2 * e:2 * e + 4] += fe
            for (iseg, a, P) in c.points:
                xp = st.x_nodes_seg[iseg] + min(max(a, 0.0), st.lengths[iseg])
                n = int(np.argmin(np.abs(xs - xp)))
                F[2 * n] += -P
            d = np.zeros(ndof)
            d[free] = np.linalg.solve(Kff, F[free])
            R = K @ d - F
            reactions = np.array([R[2 * n] for n in sup_nodes])

            X, Mv, Vv = [], [], []
            for e in range(nn - 1):
                Le = xs[e + 1] - xs[e]
                de = d[2 * e:2 * e + 4]
                fe = _k_elem(Le) @ de - Feq_el[e]
                V0 = fe[0]
                M0 = -fe[1]
                q = float(c.q[seg_of_el[e]])
                for t in (0.0, 0.5, 1.0):
                    xx = t * Le
                    X.append(xs[e] + xx)
                    Vv.append(V0 - q * xx)
                    Mv.append(M0 + V0 * xx - q * xx * xx / 2)
            w = -d[0::2]
            results.append(Result(np.array(X), np.array(Mv), np.array(Vv),
                                  np.interp(np.array(X), xs, w), reactions))
        return results


def _k_elem(L: float) -> np.ndarray:
    return np.array([
        [12, 6 * L, -12, 6 * L],
        [6 * L, 4 * L * L, -6 * L, 2 * L * L],
        [-12, -6 * L, 12, -6 * L],
        [6 * L, 2 * L * L, -6 * L, 4 * L * L],
    ]) / L ** 3
