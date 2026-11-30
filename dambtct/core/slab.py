"""Tính sàn bê tông cốt thép: bản kê 4 cạnh, bản dầm (1 phương), sàn công-xôn.

- Tải trọng theo TCVN 2737:2023: bản thân, lớp hoàn thiện, tĩnh tải thêm, hoạt tải.
- Nội lực:
    * Bản kê 4 cạnh (L2/L1 ≤ 2): giải tấm đàn hồi (lý thuyết Kirchhoff) bằng sai phân hữu hạn với
      điều kiện biên khớp/ngàm từng cạnh – cùng cơ sở với các bảng tra hệ số m91, m92, k91, k92.
    * Bản dầm (L2/L1 > 2): cắt dải rộng 1 m theo phương cạnh ngắn, tính như dầm.
    * Công-xôn: dải 1 m ngàm một đầu.
- Cốt thép, nứt, võng theo TCVN 5574:2018 (dải b = 1000 mm).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, List, Optional

import numpy as np

from . import design as dz

NU = 0.2                       # hệ số Poisson của bê tông
DIAS = [6, 8, 10, 12, 14]
SPACINGS = [200, 180, 150, 140, 120, 100]
P_DH = 0.35                    # phần dài hạn của hoạt tải (gần đúng)


# ===================================================================== tấm đàn hồi
@lru_cache(maxsize=256)
def plate_coeffs(ratio: float, fx0: bool, fx1: bool, fy0: bool, fy1: bool, n: int = 24, nu: float = NU) -> dict:
    """Hệ số nội lực tấm chữ nhật a×b (a = 1 theo phương x, b = ratio) chịu tải đều q = 1, độ cứng D = 1.

    fx0, fx1: cạnh x = 0 và x = a (song song trục y, dài b) là ngàm; fy0, fy1: cạnh y = 0 và y = b là ngàm.
    Trả về hệ số nhân với q·a² (mômen) và q·a⁴/D (độ võng).
    """
    a, b = 1.0, float(ratio)
    nx = n
    ny = max(int(round(n * b)), 4)
    hx, hy = a / nx, b / ny
    ni, nj = nx - 1, ny - 1
    N = ni * nj

    def idx(i, j):
        return (i - 1) * nj + (j - 1)

    sx0, sx1 = (1.0 if fx0 else -1.0), (1.0 if fx1 else -1.0)
    sy0, sy1 = (1.0 if fy0 else -1.0), (1.0 if fy1 else -1.0)

    def resolve(i, j):
        """Trả về (chỉ số ẩn, hệ số) hoặc None nếu nút biên (w = 0)."""
        s = 1.0
        if i == -1:
            i, s = 1, s * sx0
        elif i == nx + 1:
            i, s = nx - 1, s * sx1
        if j == -1:
            j, s = 1, s * sy0
        elif j == ny + 1:
            j, s = ny - 1, s * sy1
        if i <= 0 or i >= nx or j <= 0 or j >= ny:
            return None
        return idx(i, j), s

    A = np.zeros((N, N))
    rhs = np.ones(N)
    c4x, c4y, cxy = 1 / hx ** 4, 1 / hy ** 4, 2 / (hx * hx * hy * hy)
    for i in range(1, nx):
        for j in range(1, ny):
            r = idx(i, j)
            terms = {}

            def add(ii, jj, c):
                terms[(ii, jj)] = terms.get((ii, jj), 0.0) + c
            for k, c in ((-2, 1), (-1, -4), (0, 6), (1, -4), (2, 1)):
                add(i + k, j, c * c4x)
                add(i, j + k, c * c4y)
            for di, dj, c in ((-1, -1, 1), (0, -1, -2), (1, -1, 1), (-1, 0, -2), (0, 0, 4), (1, 0, -2),
                              (-1, 1, 1), (0, 1, -2), (1, 1, 1)):
                add(i + di, j + dj, c * cxy)
            for (ii, jj), c in terms.items():
                rs = resolve(ii, jj)
                if rs is not None:
                    A[r, rs[0]] += c * rs[1]
    w = np.linalg.solve(A, rhs)
    W = np.zeros((nx + 1, ny + 1))
    for i in range(1, nx):
        for j in range(1, ny):
            W[i, j] = w[idx(i, j)]
    # mômen tại nút trong
    wxx = (W[2:, 1:-1] - 2 * W[1:-1, 1:-1] + W[:-2, 1:-1]) / hx ** 2
    wyy = (W[1:-1, 2:] - 2 * W[1:-1, 1:-1] + W[1:-1, :-2]) / hy ** 2
    Mx = -(wxx + nu * wyy)
    My = -(wyy + nu * wxx)
    # mômen âm tại cạnh ngàm (w = 0, w' = 0 → w_xx = 2·w1/h²)
    Mx_e = 0.0
    if fx0:
        Mx_e = max(Mx_e, float(np.max(2 * W[1, :] / hx ** 2)))
    if fx1:
        Mx_e = max(Mx_e, float(np.max(2 * W[nx - 1, :] / hx ** 2)))
    My_e = 0.0
    if fy0:
        My_e = max(My_e, float(np.max(2 * W[:, 1] / hy ** 2)))
    if fy1:
        My_e = max(My_e, float(np.max(2 * W[:, ny - 1] / hy ** 2)))
    return dict(mx=float(np.max(Mx)), my=float(np.max(My)), mx_e=Mx_e, my_e=My_e, w=float(np.max(W)))


# ===================================================================== dữ liệu
@dataclass
class SlabInput:
    ten: str
    L1: float                  # m – cạnh ngắn (với công-xôn: chiều vươn)
    L2: float                  # m – cạnh dài (với công-xôn: chiều dài mép ngàm)
    loai: str = "auto"         # auto (bản kê / bản dầm theo tỷ số) | cx (công-xôn)
    ngam_dai: int = 2          # số cạnh DÀI liên kết ngàm (0..2)
    ngam_ngan: int = 2         # số cạnh NGẮN liên kết ngàm (0..2)
    p_tc: float = 1.5          # hoạt tải tiêu chuẩn kN/m²
    g_them: float = 0.0        # tĩnh tải thêm tiêu chuẩn kN/m² (tường trên sàn quy đổi, thiết bị…)
    hs: float = 0.0            # mm, 0 = tự chọn
    so_luong: int = 1


@dataclass
class SlabSection:
    ten: str                   # "Nhịp – phương L1"...
    lop: str                   # duoi | tren
    phuong: str                # L1 | L2
    M: float                   # kN·m/m (giá trị tuyệt đối)
    he_so: float               # hệ số mômen (M = hệ số·q·L1² hoặc theo dải)
    h0: float = 0.0
    alpha_m: float = 0.0
    As_req: float = 0.0
    d: int = 0
    s: int = 0
    As: float = 0.0
    Mu: float = 0.0
    ok: bool = True

    @property
    def bo_tri(self) -> str:
        return f"Ø{self.d}a{self.s}" if self.d else "—"


@dataclass
class SlabMark:
    ten: str
    d: int
    s: int
    dai_1: float               # mm
    so_luong: int              # trong 1 ô
    ghi_chu: str = ""

    @property
    def kg(self) -> float:
        return self.so_luong * self.dai_1 / 1000 * dz.bar_area(self.d) * 7850e-6


@dataclass
class SlabResult:
    inp: SlabInput
    kieu: str                  # "Bản kê 4 cạnh" | "Bản dầm" | "Công-xôn"
    hs: float                  # mm
    loads: List[list]          # [tên, tc, γf, tt] kN/m²
    g_tc: float
    p_tc: float
    q_tt: float
    sections: List[SlabSection]
    Q: float = 0.0             # kN/m
    Qb: float = 0.0
    acrc_long: float = 0.0
    acrc_short: float = 0.0
    f: float = 0.0             # m
    f_lim: float = 0.0
    ok: bool = True
    log: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    marks: List[SlabMark] = field(default_factory=list)
    V_be_tong: float = 0.0
    S_van_khuon: float = 0.0
    steel_kg: Dict[int, float] = field(default_factory=dict)
    he_so_txt: str = ""

    def section(self, lop, phuong) -> Optional[SlabSection]:
        for s in self.sections:
            if s.lop == lop and s.phuong == phuong:
                return s
        return None


# ===================================================================== tính
def _choose(As_req: float, s_max: float, d_min: int = 6):
    """Chọn Ø và bước cho dải 1 m: diện tích nhỏ nhất ≥ As_req, ưu tiên bước thưa."""
    best = None
    for d in DIAS:
        if d < d_min:
            continue
        for s in SPACINGS:
            if s > s_max:
                continue
            As = dz.bar_area(d) * 1000 / s
            if As + 1e-6 < As_req:
                continue
            key = (As * (1 + 0.002 * (200 - s)), -s)   # ưu tiên ít thanh (bước thưa) khi diện tích gần bằng
            if best is None or key < best[0]:
                best = (key, d, s, As)
    if best is None:
        return None
    return best[1], best[2], best[3]


def _thickness(inp: SlabInput, kieu: str) -> float:
    L1 = inp.L1 * 1000
    if kieu == "Công-xôn":
        h = L1 / 10
    elif kieu == "Bản dầm":
        h = L1 / 30
    else:
        h = L1 / 40
    return float(max(math.ceil(h / 10) * 10, 80))


def _loads(inp: SlabInput, hs: float, g_ht: float, gf: dict):
    rows = []
    g_bt = 25.0 * hs / 1000
    rows.append([f"Bản BTCT dày {hs:.0f} mm", g_bt, gf["be_tong_cot_thep"]])
    if g_ht > 0:
        rows.append(["Lớp hoàn thiện, trần", g_ht, gf["lop_hoan_thien"]])
    if inp.g_them > 0:
        rows.append(["Tĩnh tải thêm (tường, thiết bị…)", inp.g_them, gf["tuong_xay"]])
    gp = gf["hoat_tai_duoi_2kPa"] if inp.p_tc < 2.0 else gf["hoat_tai_tu_2kPa"]
    g_tc = sum(r[1] for r in rows)
    g_tt = sum(r[1] * r[2] for r in rows)
    rows = [[r[0], r[1], r[2], r[1] * r[2]] for r in rows]
    if inp.p_tc > 0:
        rows.append(["Hoạt tải", inp.p_tc, gp, inp.p_tc * gp])
    return rows, g_tc, g_tt, inp.p_tc, inp.p_tc * gp


def _forces(inp: SlabInput, kieu: str):
    """Hệ số mômen (nhân q·L1²) và độ võng (nhân q·L1⁴/D) theo từng vị trí."""
    L1, L2 = inp.L1, inp.L2
    nd, nn = min(max(int(inp.ngam_dai), 0), 2), min(max(int(inp.ngam_ngan), 0), 2)
    if kieu == "Công-xôn":
        return dict(m1=0.0, m2=0.0, k1=0.5, k2=0.0, w=1 / 8), "Dải 1 m ngàm một đầu: M = q·L²/2"
    if kieu == "Bản dầm":
        m, k, w = {0: (1 / 8, 0.0, 5 / 384), 1: (9 / 128, 1 / 8, 1 / 185), 2: (1 / 24, 1 / 12, 1 / 384)}[nd]
        txt = {0: "Dải 1 m hai đầu khớp: M nhịp = q·L1²/8",
               1: "Dải 1 m một đầu ngàm, một đầu khớp: M nhịp = 9q·L1²/128, M gối = q·L1²/8",
               2: "Dải 1 m hai đầu ngàm: M nhịp = q·L1²/24, M gối = q·L1²/12"}[nd]
        return dict(m1=m, m2=0.0, k1=k, k2=0.0, w=w), txt
    c = plate_coeffs(round(L2 / L1, 3), nd >= 1, nd >= 2, nn >= 1, nn >= 2)
    txt = (f"Tấm đàn hồi L2/L1 = {L2 / L1:.2f}, {nd} cạnh dài và {nn} cạnh ngắn ngàm (ν = {NU}); "
           f"M1 = {c['mx']:.4f}·q·L1², M2 = {c['my']:.4f}·q·L1²"
           + (f", MI = {c['mx_e']:.4f}·q·L1²" if nd else "") + (f", MII = {c['my_e']:.4f}·q·L1²" if nn else ""))
    return dict(m1=c["mx"], m2=c["my"], k1=c["mx_e"], k2=c["my_e"], w=c["w"]), txt


def design_slab(inp: SlabInput, mat: dz.Mat, d2737: dict, vong_table, g_ht: float = 1.2, cover: float = 15.0,
                b_dam: float = 0.22, crack_lim=(0.3, 0.4)) -> SlabResult:
    if inp.L1 <= 0 or inp.L2 <= 0:
        raise ValueError("Kích thước ô sàn phải > 0")
    if inp.loai != "cx" and inp.L2 < inp.L1:
        inp.L1, inp.L2 = inp.L2, inp.L1
    if inp.loai == "cx":
        kieu = "Công-xôn"
    elif inp.L2 / inp.L1 > 2.0:
        kieu = "Bản dầm"
    else:
        kieu = "Bản kê 4 cạnh"
    auto = inp.hs <= 0
    hs = _thickness(inp, kieu) if auto else float(inp.hs)
    log = [f"Loại ô sàn: {kieu} (L1 = {inp.L1:g} m, L2 = {inp.L2:g} m, L2/L1 = {inp.L2 / inp.L1:.2f})"]
    if auto:
        log.append(f"Chiều dày sơ bộ: hs = L1/{ {'Công-xôn': 10, 'Bản dầm': 30}.get(kieu, 40)} ≥ 80 mm → "
                   f"{hs:.0f} mm")
    coef, txt = _forces(inp, kieu)
    gf = d2737["gamma_f"]
    for it in range(30):
        res = _design_once(inp, kieu, hs, coef, mat, gf, g_ht, cover, vong_table, crack_lim)
        if res.ok or not auto or hs >= 300:
            break
        log.append(f"hs = {hs:.0f} mm chưa đạt ({'; '.join(res.warnings[:2])}) → tăng 10 mm")
        hs += 10
    res.log = log + res.log
    res.he_so_txt = txt
    _detail(res, mat, cover, b_dam)
    return res


def _design_once(inp, kieu, hs, coef, mat, gf, g_ht, cover, vong_table, crack_lim) -> SlabResult:
    loads, g_tc, g_tt, p_tc, p_tt = _loads(inp, hs, g_ht, gf)
    q = g_tt + p_tt
    q_tc = g_tc + p_tc
    q_dh = g_tc + P_DH * p_tc
    L1 = inp.L1
    s_max = 200.0 if hs <= 150 else min(1.5 * hs, 400.0)
    res = SlabResult(inp, kieu, hs, loads, g_tc, p_tc, q, [])
    secs = []
    if kieu != "Công-xôn":
        secs.append(("Giữa nhịp – phương L1 (lớp dưới, ngoài)", "duoi", "L1", coef["m1"]))
        if kieu == "Bản kê 4 cạnh":
            secs.append(("Giữa nhịp – phương L2 (lớp dưới, trong)", "duoi", "L2", coef["m2"]))
    if coef["k1"] > 0:
        secs.append(("Gối cạnh dài – phương L1 (lớp trên)" if kieu != "Công-xôn" else "Ngàm công-xôn (lớp trên)",
                     "tren", "L1", coef["k1"]))
    if coef["k2"] > 0:
        secs.append(("Gối cạnh ngắn – phương L2 (lớp trên)", "tren", "L2", coef["k2"]))
    d_out = 8
    for ten, lop, ph, k in secs:
        M = k * q * L1 ** 2
        for _ in range(3):
            if lop == "duoi" and ph == "L2":
                a = cover + d_out + 4
            else:
                a = cover + d_out / 2
            fr = dz.flexure(M, 1000.0, hs, a, mat)
            ch = _choose(fr.As_req, s_max, 8 if lop == "tren" else 6)
            if ch is None:
                break
            if lop == "duoi" and ph == "L1":
                d_out = ch[0]
            if abs((cover + ch[0] / 2) - a) < 0.6 or ph == "L2":
                break
        sec = SlabSection(ten, lop, ph, M, k, fr.h0, fr.alpha_m, fr.As_req)
        if ch is None or fr.can_cot_kep:
            sec.ok = False
            res.warnings.append(f"{ten}: không bố trí được thép (αm = {fr.alpha_m:.3f})")
        else:
            sec.d, sec.s, sec.As = ch
            sec.Mu = dz.moment_capacity(sec.As, 0.0, 1000.0, fr.h0, 20.0, mat)
            if sec.Mu + 1e-6 < M:
                sec.ok = False
                res.warnings.append(f"{ten}: Mu < M")
        res.sections.append(sec)
    # lực cắt (dải 1 m)
    if kieu == "Công-xôn":
        Q = q * L1
    elif kieu == "Bản dầm":
        Q = q * L1 * (0.625 if int(inp.ngam_dai) == 1 else 0.5)
    else:
        Q = q * L1 / 2 * (1.0 if int(inp.ngam_dai) < 2 else 0.6)
    h0 = hs - cover - 4
    res.Q, res.Qb = Q, 0.5 * mat.Rbt * 1000 * h0 / 1000
    if Q > res.Qb:
        res.warnings.append(f"Q = {Q:.1f} kN/m > 0,5·Rbt·b·h0 = {res.Qb:.1f} kN/m (sàn không đặt cốt đai)")
    # nứt và võng – dải chính theo phương L1
    main = res.section("tren", "L1") if kieu == "Công-xôn" else res.section("duoi", "L1")
    if main and main.d:
        Mtc = main.M * q_tc / q
        Mdh = main.M * q_dh / q
        sls = dz.sls_section(Mtc, Mdh, 1000.0, hs, main.h0, main.As, 0.0, 20.0, main.d, mat)
        res.acrc_long, res.acrc_short = sls.acrc_long, sls.acrc_short
        wt = coef["w"] * q_tc * L1 ** 4
        wl = coef["w"] * q_dh * L1 ** 4
        res.f = wt / sls.D_short_total - wl / sls.D_short_long + wl / sls.D_long_long
        res.f_lim, _den = dz.deflection_limit(L1, kieu == "Công-xôn", vong_table)
        if sls.acrc_long > crack_lim[0] or sls.acrc_short > crack_lim[1]:
            res.warnings.append(f"Bề rộng vết nứt {sls.acrc_long:.3f}/{sls.acrc_short:.3f} mm vượt giới hạn")
        if res.f > res.f_lim:
            res.warnings.append(f"Độ võng f = {res.f * 1000:.1f} mm > [f] = {res.f_lim * 1000:.1f} mm")
    res.ok = not res.warnings and all(s.ok for s in res.sections)
    return res


def _detail(res: SlabResult, mat: dz.Mat, cover: float, b_dam: float):
    """Thống kê thép, khối lượng bê tông, ván khuôn cho một ô sàn (nhân số lượng ô)."""
    inp = res.inp
    n = max(int(inp.so_luong), 1)
    L1, L2, hs = inp.L1 * 1000, inp.L2 * 1000, res.hs
    bd = b_dam * 1000
    hook = max(hs - 2 * cover, 50)
    marks = []

    def count(length, s):
        return int(max(length, 0) // s) + 1

    if res.kieu == "Công-xôn":
        t = res.section("tren", "L1")
        back = max(L1, 600.0)
        marks.append(SlabMark("Thép chịu lực trên (ngàm)", t.d, t.s, L1 + back + hook + 100, count(L2, t.s),
                              f"neo vào ô sàn bên trong {back:.0f} mm"))
        marks.append(SlabMark("Thép phân bố trên", 6, 250, L2, count(L1 + back, 250)))
        marks.append(SlabMark("Thép cấu tạo dưới (2 phương)", 6, 200, L1, count(L2, 200)))
        marks.append(SlabMark("Thép cấu tạo dưới phương dọc", 6, 200, L2, count(L1, 200)))
        res.V_be_tong = n * L1 * L2 * hs / 1e9
        res.S_van_khuon = n * (L1 * L2 + (L2 + 2 * L1) * hs) / 1e6
    else:
        b1 = res.section("duoi", "L1")
        marks.append(SlabMark("Thép dưới phương L1", b1.d, b1.s, L1, count(L2 - bd, b1.s), "chạy tới tim dầm"))
        if res.kieu == "Bản kê 4 cạnh":
            b2 = res.section("duoi", "L2")
            marks.append(SlabMark("Thép dưới phương L2", b2.d, b2.s, L2, count(L1 - bd, b2.s), "chạy tới tim dầm"))
        else:
            marks.append(SlabMark("Thép phân bố dưới phương L2", 6, 250, L2, count(L1 - bd, 250)))
        nd = min(max(int(inp.ngam_dai), 0), 2)
        nn = min(max(int(inp.ngam_ngan), 0), 2) if res.kieu == "Bản kê 4 cạnh" else 0
        t1, t2 = res.section("tren", "L1"), res.section("tren", "L2")
        ext1 = 0.25 * L1
        # cạnh dài (thép trên phương L1)
        for k in range(2):
            if k < nd and t1:
                marks.append(SlabMark(f"Thép mũ cạnh dài {k + 1}", t1.d, t1.s, ext1 + bd / 2 + hook,
                                      count(L2 - bd, t1.s), "vươn L1/4 vào ô, phần còn lại thuộc ô kề"))
            else:
                marks.append(SlabMark(f"Thép mũ cấu tạo cạnh dài {k + 1} (gối khớp)", 8, 200,
                                      L1 / 6 + bd + hook, count(L2 - bd, 200), "cấu tạo"))
            marks.append(SlabMark(f"Thép phân bố dưới mũ cạnh dài {k + 1}", 6, 250, L2,
                                  count(ext1 if k < nd else L1 / 6, 250)))
        # cạnh ngắn (thép trên phương L2)
        for k in range(2):
            if k < nn and t2:
                marks.append(SlabMark(f"Thép mũ cạnh ngắn {k + 1}", t2.d, t2.s, ext1 + bd / 2 + hook,
                                      count(L1 - bd, t2.s), "vươn L1/4 vào ô"))
            else:
                marks.append(SlabMark(f"Thép mũ cấu tạo cạnh ngắn {k + 1}", 8, 200, L1 / 6 + bd + hook,
                                      count(L1 - bd, 200), "cấu tạo"))
            marks.append(SlabMark(f"Thép phân bố dưới mũ cạnh ngắn {k + 1}", 6, 250, L1,
                                  count(ext1 if k < nn else L1 / 6, 250)))
        res.V_be_tong = n * L1 * L2 * hs / 1e9
        res.S_van_khuon = n * max(L1 - bd, 0) * max(L2 - bd, 0) / 1e6
    res.marks = marks
    kg = {}
    for m in marks:
        kg[m.d] = kg.get(m.d, 0.0) + m.kg * n
    res.steel_kg = kg
