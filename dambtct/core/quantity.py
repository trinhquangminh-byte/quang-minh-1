"""Đo bóc khối lượng: bê tông (m³), ván khuôn (m²), cốt thép (kg, theo bảng thống kê chi tiết)."""
from __future__ import annotations

from .engine import QuantityLine, SteelLine


def kg_per_m(d: float) -> float:
    return 0.00617 * d * d


def compute_quantities(res) -> None:
    inp = res.inp
    b, h = res.b / 1000.0, res.h / 1000.0
    hs = inp.hs if inp.co_san else 0.0
    hd = max(h - hs, 0.0)
    col = inp.cot_rong
    n = max(int(inp.so_dam_giong_nhau), 1)

    res.concrete.clear()
    res.formwork.clear()
    res.steel.clear()

    clear_len = []
    for sd in res.segments:
        Lc = sd.L - (col if sd.kieu == "nhip" else col / 2)
        Lc = max(Lc, 0.0)
        clear_len.append(Lc)
        dien_giai = (f"{n} × {b:.2f} × ({h:.2f} − {hs:.2f}) × {Lc:.2f}" if hs > 0
                     else f"{n} × {b:.2f} × {h:.2f} × {Lc:.2f}")
        res.concrete.append(QuantityLine(f"Bê tông {sd.ten}", dien_giai, "m3", n * b * hd * Lc))
        res.formwork.append(QuantityLine(f"Ván khuôn {sd.ten}",
                                         f"{n} × ({b:.2f} + 2×{hd:.2f}) × {Lc:.2f}", "m2",
                                         n * (b + 2 * hd) * Lc))

    det = getattr(res, "detail", None)
    if det is None:
        return
    for m in det.marks:
        dai = m.dai_1_mm / 1000.0
        tong = dai * m.so_luong * n
        res.steel.append(SteelLine(m.vi_tri, str(m.so_hieu), int(m.d), m.so_luong * n, dai, tong,
                                   tong * kg_per_m(m.d)))
