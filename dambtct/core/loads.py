"""Tải trọng tác dụng lên dầm theo TCVN 2737:2023.

Mọi tải phân bố trả về theo kN/m, tải tập trung kN.
Mỗi thành phần có giá trị tiêu chuẩn (tc), tính toán (tt) và phần dài hạn (dh, tiêu chuẩn).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from .model import BeamInput, Span


@dataclass
class LoadItem:
    ten: str
    loai: str          # "g" (thường xuyên) | "p" (tạm thời)
    tc: float          # kN/m tiêu chuẩn
    gamma: float
    dh: float = 0.0    # phần dài hạn (tiêu chuẩn), với tĩnh tải = tc

    @property
    def tt(self) -> float:
        return self.tc * self.gamma


@dataclass
class SegmentLoad:
    items: List[LoadItem] = field(default_factory=list)

    def _sum(self, loai, attr):
        return sum(getattr(i, attr) for i in self.items if i.loai == loai)

    @property
    def g_tc(self): return self._sum("g", "tc")
    @property
    def g_tt(self): return self._sum("g", "tt")
    @property
    def p_tc(self): return self._sum("p", "tc")
    @property
    def p_tt(self): return self._sum("p", "tt")
    @property
    def p_dh(self): return self._sum("p", "dh")


def equivalent_slab_factor(L: float, B: float) -> float:
    """Hệ số quy đổi tải sàn (kN/m2) thành tải phân bố đều trên dầm (kN/m) cho một bên.

    Dầm dài L đỡ ô sàn có cạnh vuông góc B.
    - L >= B: tải hình thang, q_td = (1 - 2β² + β³)·q·B/2 với β = B/(2L)
    - L <  B: tải tam giác,  q_td = 5/8·q·L/2
    """
    if B <= 0 or L <= 0:
        return 0.0
    if L >= B:
        beta = B / (2.0 * L)
        return (1 - 2 * beta ** 2 + beta ** 3) * B / 2.0
    return 5.0 / 8.0 * L / 2.0


def live_gamma(p_kpa: float, d2737: dict) -> float:
    gf = d2737["gamma_f"]
    return gf["hoat_tai_duoi_2kPa"] if p_kpa < 2.0 else gf["hoat_tai_tu_2kPa"]


def segment_loads(inp: BeamInput, seg_span: Span, L: float, b_mm: float, h_mm: float,
                  d2737: dict) -> SegmentLoad:
    gamma = d2737["trong_luong_rieng"]
    gf = d2737["gamma_f"]
    sl = SegmentLoad()
    b, h = b_mm / 1000.0, h_mm / 1000.0
    hs = inp.hs if inp.co_san else 0.0

    # 1. Trọng lượng bản thân dầm (phần dưới sàn nếu có sàn)
    sl.items.append(LoadItem("Trọng lượng bản thân dầm", "g",
                             gamma["be_tong_cot_thep"] * b * max(h - hs, 0.0), gf["be_tong_cot_thep"]))
    # Vữa trát dầm 15 mm
    sl.items.append(LoadItem("Vữa trát dầm 15 mm", "g",
                             gamma["vua_xi_mang"] * 0.015 * (b + 2 * max(h - hs, 0.0)), gf["lop_hoan_thien"]))

    # 2. Tải từ sàn
    if inp.co_san and (seg_span.B_trai > 0 or seg_span.B_phai > 0):
        k = equivalent_slab_factor(L, seg_span.B_trai) + equivalent_slab_factor(L, seg_span.B_phai)
        g_bt = gamma["be_tong_cot_thep"] * inp.hs
        sl.items.append(LoadItem(f"Bản sàn BTCT dày {inp.hs*1000:.0f} mm (hệ số quy đổi {k:.3f} m)", "g",
                                 g_bt * k, gf["be_tong_cot_thep"]))
        if inp.g_hoan_thien > 0:
            sl.items.append(LoadItem(f"Lớp hoàn thiện sàn {inp.g_hoan_thien:.2f} kPa", "g",
                                     inp.g_hoan_thien * k, gf["lop_hoan_thien"]))
        ht = d2737["hoat_tai"].get(inp.cong_nang)
        if ht:
            sl.items.append(LoadItem(f"Hoạt tải sàn: {inp.cong_nang} ({ht['tc']} kPa)", "p",
                                     ht["tc"] * k, live_gamma(ht["tc"], d2737), ht["dai_han"] * k))

    # 3. Tường xây
    if seg_span.tuong_cao > 0 and seg_span.tuong_day > 0:
        key = d2737["loai_gach"].get(inp.loai_gach, "gach_dac")
        gt = gamma[key] * seg_span.tuong_day * seg_span.tuong_cao * seg_span.he_so_lo_cua
        sl.items.append(LoadItem(f"Tường {inp.loai_gach} dày {seg_span.tuong_day*1000:.0f}, "
                                 f"cao {seg_span.tuong_cao:.2f} m", "g", gt, gf["tuong_xay"]))
        if inp.trat_tuong:
            sl.items.append(LoadItem("Vữa trát tường 2 mặt 15 mm", "g",
                                     gamma["vua_xi_mang"] * 0.03 * seg_span.tuong_cao * seg_span.he_so_lo_cua,
                                     gf["lop_hoan_thien"]))

    # 4. Tải nhập trực tiếp
    if seg_span.g_them:
        sl.items.append(LoadItem("Tĩnh tải nhập thêm", "g", seg_span.g_them, gf["lop_hoan_thien"]))
    if seg_span.p_them:
        sl.items.append(LoadItem("Hoạt tải nhập thêm", "p", seg_span.p_them, gf["hoat_tai_tu_2kPa"],
                                 0.35 * seg_span.p_them))
    for it in sl.items:
        if it.loai == "g":
            it.dh = it.tc
    return sl
