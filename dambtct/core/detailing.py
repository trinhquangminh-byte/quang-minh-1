"""Bố trí cốt thép chi tiết và thống kê thép theo từng số hiệu thanh.

Quy ước tọa độ: x (m) dọc trục dầm, gốc tại đầu trái của sơ đồ tính; cao độ y (mm) từ mặt dưới dầm.
Chiều dài neo, nối theo TCVN 5574:2018 mục 10.3.5:
    L0,an = Rs·As / (Rbond·us) = Rs·d / (4·Rbond),  Rbond = η1·η2·Rbt (η1 = 2,5 thép có gân, η2 = 1 khi d ≤ 32)
    Lan  = α·L0,an ≥ max(15d; 200 mm)     (α = 1,0 thép chịu kéo)
    Ll   = α·L0,an ≥ max(20d; 250 mm)     (α = 1,2 nối chồng thép chịu kéo)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import numpy as np

from . import design as dz

BAR_STOCK = 11.7          # chiều dài cây thép thương phẩm (m)
ETA1, ETA2 = 2.5, 1.0


def round_up(v_mm: float, step: int = 10) -> int:
    return int(math.ceil(v_mm / step - 1e-9) * step)


def hook_len(d: float) -> int:
    """Đoạn bẻ móc vuông góc ở đầu thanh (mm)."""
    return round_up(max(10 * d, 100), 10)


@dataclass
class BarMark:
    so_hieu: int
    vi_tri: str
    d: int
    segments: List[Tuple[str, float]]      # [(hướng R/U/D, chiều dài mm)] – hình dạng thanh
    so_luong: int                          # số thanh trong 1 cấu kiện
    loai: str = "doc"                      # doc | dai | dai_c (đai móc giá)
    # hình học để vẽ mặt dọc
    x0: float = 0.0
    x1: float = 0.0
    lop: str = "duoi"                      # duoi | tren | tren2 | giua
    hook_trai: str = ""                    # "U" | "D" | ""
    hook_phai: str = ""
    ghi_chu: str = ""
    noi_chong: int = 0                     # số mối nối chồng
    lap_mm: float = 0.0
    dai_w: float = 0.0                     # kích thước đai (mm)
    dai_h: float = 0.0

    @property
    def dai_1_mm(self) -> float:
        return sum(s[1] for s in self.segments) + self.noi_chong * self.lap_mm

    @property
    def kg_per_m(self) -> float:
        return 0.00617 * self.d * self.d

    def ky_hieu(self) -> str:
        return f"{self.so_luong}Ø{self.d}"


@dataclass
class StirrupZone:
    x0: float
    x1: float
    d: int
    s: int            # mm
    nhanh: int


@dataclass
class CrossSection:
    ten: str
    x: float
    tren: List[Tuple[int, int, int]] = field(default_factory=list)    # [(n, d, lớp 1|2)]
    duoi: List[Tuple[int, int, int]] = field(default_factory=list)
    dai: Optional[StirrupZone] = None
    giua: int = 0         # số cặp cốt giá
    d_giua: int = 12
    ghi_chu: str = ""


@dataclass
class Detail:
    marks: List[BarMark] = field(default_factory=list)
    zones: List[StirrupZone] = field(default_factory=list)
    sections: List[CrossSection] = field(default_factory=list)
    x_sup: List[float] = field(default_factory=list)     # tọa độ tim gối (kể cả đầu công-xôn)
    x_left: float = 0.0                                  # mép ngoài cùng của dầm
    x_right: float = 0.0
    lan: dict = field(default_factory=dict)              # d -> (Lan, Ll) mm
    notes: List[str] = field(default_factory=list)


def anchorage(d: float, mat: dz.Mat) -> Tuple[int, int, float]:
    Rbond = ETA1 * ETA2 * mat.Rbt
    L0 = mat.Rs * d / (4 * Rbond)
    lan = round_up(max(1.0 * L0, 15 * d, 200), 10)
    ll = round_up(max(1.2 * L0, 20 * d, 250), 10)
    return lan, ll, L0


def _splice(length_mm: float, lap_mm: float) -> int:
    """Số mối nối khi thanh dài hơn cây thép thương phẩm."""
    stock = BAR_STOCK * 1000
    if length_mm <= stock:
        return 0
    n = 0
    while length_mm + n * lap_mm > (n + 1) * stock:
        n += 1
    return n


def _choose_extra(As_need: float, b: float, cover: float, ds: float, d_through: int) -> Optional[dz.BarSet]:
    """Chọn thép mũ bổ sung bên cạnh 2 thanh chạy suốt (tối đa 2 lớp)."""
    if As_need <= 1e-6:
        return None
    best = None
    for d in dz.BAR_DIAMETERS:
        dm = max(d, d_through)
        n1 = dz.max_bars_one_layer(b, cover, ds, dm, top=True)
        slots1 = max(n1 - 2, 0)
        for n in range(2, slots1 + n1 + 1):
            A = n * dz.bar_area(d)
            if A + 1e-6 < As_need:
                continue
            layers = 1 if n <= slots1 else 2
            score = A + (0.08 * As_need + 60 if layers == 2 else 0) + 5 * n + 2 * d
            if best is None or score < best[0]:
                best = (score, dz.BarSet(n, d, layers))
            break
    return best[1] if best else None


def build_detail(res) -> Detail:
    inp = res.inp
    mat = res.mat
    b, h = res.b, res.h
    cover = inp.lop_bao_ve
    col = inp.cot_rong * 1000.0           # mm
    env = res.env
    det = Detail()
    segs = res.segments
    nseg = len(segs)

    xs = [0.0]
    for sd in segs:
        xs.append(xs[-1] + sd.L)
    det.x_sup = xs
    has_cl = inp.cx_trai.L > 0
    has_cr = inp.cx_phai.L > 0
    half = col / 2000.0
    det.x_left = 0.0 if has_cl else -half
    det.x_right = xs[-1] if has_cr else xs[-1] + half

    mark_no = [0]

    def new_mark(**kw) -> BarMark:
        mark_no[0] += 1
        m = BarMark(so_hieu=mark_no[0], **kw)
        det.marks.append(m)
        return m

    def LA(d):
        if d not in det.lan:
            lan, ll, _ = anchorage(d, mat)
            det.lan[d] = (lan, ll)
        return det.lan[d]

    sup_by_x = {round(s.x, 6): s for s in res.supports}

    # ------------------------------------------------------------ 1. Thép trên chạy suốt
    sup_d = [s.bars.d for s in res.supports if s.bars and abs(s.M) > 1e-6]
    d_t = min(sup_d) if sup_d else 12
    d_t = max(d_t, 12)
    lan_t, ll_t = LA(d_t)
    xa = det.x_left + cover / 1000.0
    xb = det.x_right - cover / 1000.0
    straight = (xb - xa) * 1000
    hk = hook_len(d_t)
    seg = [("D", hk), ("R", straight), ("D", hk)]
    total = hk * 2 + straight
    nn = _splice(total, ll_t)
    m = new_mark(vi_tri="Thép trên chạy suốt (cấu tạo / chịu mômen âm)", d=d_t, segments=seg, so_luong=2,
                 x0=xa, x1=xb, lop="tren", hook_trai="D", hook_phai="D", noi_chong=nn, lap_mm=ll_t)
    if nn:
        m.ghi_chu = f"Nối chồng {nn} chỗ, Ll = {ll_t} mm, nối tại vùng giữa nhịp"
    As_t = 2 * dz.bar_area(d_t)

    # ------------------------------------------------------------ 2. Thép mũ tại gối
    for j, xj in enumerate(xs):
        sec = sup_by_x.get(round(xj, 6))
        if sec is None:
            continue
        sec.bo_tri, sec.As_bo_tri = f"2Ø{d_t}", As_t
        sec.Mu_bo_tri = dz.moment_capacity(As_t, 0.0, b, h - cover - 8 - d_t / 2, 40.0, mat)
        if not sec.bars or abs(sec.M) <= 1e-6:
            continue
        need = max(sec.bars.area, sec.flex.As_req if sec.flex else 0) - As_t
        ex = _choose_extra(need, b, cover, 8.0, d_t)
        if ex is None:
            continue
        a_eff = (As_t * (cover + 8 + d_t / 2) + ex.area * dz.a_of(ex, cover, 8.0)) / (As_t + ex.area)
        sec.bo_tri = f"2Ø{d_t} + {ex}"
        sec.As_bo_tri = As_t + ex.area
        sec.Mu_bo_tri = dz.moment_capacity(As_t + ex.area, 0.0, b, h - a_eff, 40.0, mat)
        if sec.Mu_bo_tri + 1e-6 < abs(sec.M):
            det.notes.append(f"{sec.ten}: Mu theo bố trí = {sec.Mu_bo_tri:.1f} < M = {abs(sec.M):.1f} kN·m – "
                             "cần kiểm tra lại")
        lan, _ = LA(ex.d)
        h0 = h - dz.a_of(ex, cover, 8.0)
        Mu_t = dz.moment_capacity(As_t, 0.0, b, h - cover - 8 - d_t / 2, 40.0, mat)
        ends = []
        for side in (-1, +1):
            k = j - 1 if side < 0 else j          # chỉ số đoạn phía đó
            if k < 0 or k >= nseg:
                # phía ngoài dầm (gối biên): neo vào cột
                ends.append(("cot", (det.x_left if side < 0 else det.x_right) - side * cover / 1000.0))
                continue
            sd = segs[k]
            if sd.kieu != "nhip":
                # phía công-xôn: chạy tới đầu công-xôn
                ends.append(("cx", (det.x_left if side < 0 else det.x_right) - side * cover / 1000.0))
                continue
            # điểm cắt lý thuyết: |M-| ≤ Mu của thép chạy suốt
            x0s, x1s = xs[k], xs[k + 1]
            mask = (env.x >= x0s - 1e-9) & (env.x <= x1s + 1e-9)
            xx = env.x[mask]
            mm = -env.M_min[mask]
            # đi từ tim gối ra phía nhịp, dừng tại điểm đầu tiên |M-| ≤ Mu (vùng liên tục quanh gối)
            order = np.argsort(np.abs(xx - xj), kind="stable")
            dist = 0.0
            for i in order:
                if mm[i] > Mu_t:
                    dist = abs(xx[i] - xj)
                elif abs(xx[i] - xj) > 1e-6:
                    break
            w = max(20 * ex.d, h0) / 1000.0
            cut = dist + w
            cut = max(cut, col / 2000.0 + lan / 1000.0, sd.L / 4.0)
            cut = math.ceil(cut * 20) / 20.0      # làm tròn 50 mm
            if cut >= sd.L * 0.8:
                cut = sd.L                         # chạy suốt nhịp
            ends.append(("cat", xj + side * cut))
        x_from, x_to = ends[0][1], ends[1][1]
        hk_l = hook_len(ex.d) if ends[0][0] in ("cot", "cx") else 0
        hk_r = hook_len(ex.d) if ends[1][0] in ("cot", "cx") else 0
        seg = []
        if hk_l:
            seg.append(("D", hk_l))
        seg.append(("R", (x_to - x_from) * 1000))
        if hk_r:
            seg.append(("D", hk_r))
        slots1 = max(dz.max_bars_one_layer(b, cover, 8.0, max(ex.d, d_t), top=True) - 2, 0)
        n_l1 = min(ex.n, slots1)
        n_l2 = ex.n - n_l1
        ten_goi = sec.ten.split(" (")[0]
        gc = f"Cắt cách tim gối {abs(xj - x_from):.2f} / {abs(x_to - xj):.2f} m"
        for nn_, lop, suffix in ((n_l1, "tren", ""), (n_l2, "tren2", " – lớp 2")):
            if nn_ <= 0:
                continue
            new_mark(vi_tri=f"Thép mũ {ten_goi}{suffix}", d=ex.d, segments=seg, so_luong=nn_, x0=x_from,
                     x1=x_to, lop=lop, hook_trai="D" if hk_l else "", hook_phai="D" if hk_r else "", ghi_chu=gc)

    # ------------------------------------------------------------ 3. Thép dưới từng nhịp
    for k, sd in enumerate(segs):
        x0s, x1s = xs[k], xs[k + 1]
        if sd.kieu == "nhip" and sd.nhip_sec and sd.nhip_sec.bars:
            bs = sd.nhip_sec.bars
            lan, ll = LA(bs.d)
            ext_int = max(15 * bs.d, 200) / 1000.0
            # đầu trái
            if k == 0 and not has_cl:
                xa_, hl = det.x_left + cover / 1000.0, "U"
            else:
                xa_, hl = x0s - half - ext_int, ""
            if k == nseg - 1 and not has_cr:
                xb_, hr = det.x_right - cover / 1000.0, "U"
            else:
                xb_, hr = x1s + half + ext_int, ""
            seg = []
            if hl:
                seg.append(("U", hook_len(bs.d)))
            seg.append(("R", (xb_ - xa_) * 1000))
            if hr:
                seg.append(("U", hook_len(bs.d)))
            # tách lớp: lớp 1 tối đa n1 thanh
            n1 = dz.max_bars_one_layer(b, cover, 8.0, bs.d, top=False)
            nl1 = min(bs.n, n1) if bs.layers == 2 else bs.n
            if bs.layers == 2:
                nl1 = math.ceil(bs.n / 2)
            nn = _splice(sum(v for _, v in seg), ll)
            gc = "Neo vào gối giữa ≥ 15d" if not (hl and hr) else ""
            if nn:
                gc = (gc + "; " if gc else "") + f"nối chồng {nn} chỗ, Ll = {ll} mm, tránh vùng giữa nhịp"
            new_mark(vi_tri=f"Thép dưới {sd.ten}", d=bs.d, segments=seg, so_luong=nl1, x0=xa_, x1=xb_,
                     lop="duoi", hook_trai=hl, hook_phai=hr, ghi_chu=gc, noi_chong=nn, lap_mm=ll)
            if bs.layers == 2 and bs.n - nl1 > 0:
                new_mark(vi_tri=f"Thép dưới lớp 2 {sd.ten}", d=bs.d, segments=seg, so_luong=bs.n - nl1,
                         x0=xa_, x1=xb_, lop="duoi2", hook_trai=hl, hook_phai=hr, noi_chong=nn, lap_mm=ll)
            if sd.nhip_sec.bars_nen:
                bn = sd.nhip_sec.bars_nen
                new_mark(vi_tri=f"Thép chịu nén {sd.ten}", d=bn.d, segments=[("R", (x1s - x0s) * 1000)],
                         so_luong=bn.n, x0=x0s, x1=x1s, lop="tren2")
        else:
            # công-xôn: thép dưới cấu tạo 2Ø12
            d = 12
            lan, _ = LA(d)
            if sd.kieu == "cx_trai":
                xa_, xb_ = det.x_left + cover / 1000.0, x1s + half + lan / 1000.0
            else:
                xa_, xb_ = x0s - half - lan / 1000.0, det.x_right - cover / 1000.0
            new_mark(vi_tri=f"Thép dưới cấu tạo {sd.ten}", d=d, segments=[("R", (xb_ - xa_) * 1000)], so_luong=2,
                     x0=xa_, x1=xb_, lop="duoi")

    # ------------------------------------------------------------ 4. Cốt giá (h ≥ 700)
    n_gia = 0
    if h >= 700:
        n_gia = max(math.ceil((h - 2 * cover) / 400.0) - 1, 1)
        xa = det.x_left + cover / 1000.0
        xb = det.x_right - cover / 1000.0
        L = (xb - xa) * 1000
        nn = _splice(L, LA(12)[1])
        new_mark(vi_tri="Cốt giá (thép cấu tạo mặt bên, h ≥ 700)", d=12, segments=[("R", L)], so_luong=2 * n_gia,
                 x0=xa, x1=xb, lop="giua", noi_chong=nn, lap_mm=LA(12)[1])

    # ------------------------------------------------------------ 5. Cốt đai theo vùng
    bi = b - 2 * cover
    hi = h - 2 * cover
    for k, sd in enumerate(segs):
        sr = sd.shear_max
        if sr is None:
            continue
        x0s, x1s = xs[k], xs[k + 1]
        if sd.kieu == "nhip":
            fa = x0s + half + 0.05
            fb = x1s - half - 0.05
            Lc = fb - fa
            z = Lc / 4.0
            det.zones += [StirrupZone(fa, fa + z, sr.d_dai, sr.s_goi, sr.nhanh),
                          StirrupZone(fa + z, fb - z, sr.d_dai, sr.s_giua, sr.nhanh),
                          StirrupZone(fb - z, fb, sr.d_dai, sr.s_goi, sr.nhanh)]
        else:
            if sd.kieu == "cx_trai":
                fa, fb = det.x_left + cover / 1000.0, x1s - half - 0.05
            else:
                fa, fb = x0s + half + 0.05, det.x_right - cover / 1000.0
            det.zones.append(StirrupZone(fa, fb, sr.d_dai, sr.s_goi, sr.nhanh))

    # gom đai thành số hiệu theo (d, nhánh)
    groups = {}
    for z in det.zones:
        n = int(math.floor((z.x1 - z.x0) * 1000 / z.s + 1e-9)) + 1
        groups.setdefault((z.d, z.nhanh), 0)
        groups[(z.d, z.nhanh)] += n
    for (d, nh), n in groups.items():
        hk = max(6 * d, 75)
        m = new_mark(vi_tri=f"Cốt đai Ø{d} {'2 nhánh' if nh == 2 else '4 nhánh (đai ngoài)'}", d=d,
                     segments=[("R", 2 * (bi + hi) + 2 * hk)], so_luong=n, loai="dai", dai_w=bi, dai_h=hi)
        m.ghi_chu = f"Móc 135°, đoạn thẳng {hk} mm"
        if nh == 4:
            bi2 = round_up(bi / 3 + d, 10)
            new_mark(vi_tri=f"Cốt đai Ø{d} trong (4 nhánh)", d=d, segments=[("R", 2 * (bi2 + hi) + 2 * hk)],
                     so_luong=n, loai="dai", dai_w=bi2, dai_h=hi, ghi_chu=f"Móc 135°, đoạn thẳng {hk} mm")
    if n_gia:
        dz_min = min((z.s for z in det.zones), default=200)
        n_c = 0
        for z in det.zones:
            n_c += int(math.floor((z.x1 - z.x0) * 1000 / (2 * max(z.s, dz_min)))) + 1
        hk = 75
        new_mark(vi_tri="Đai móc giữ cốt giá Ø6", d=6, segments=[("R", bi + 2 * hk)], so_luong=n_c * n_gia,
                 loai="dai_c", dai_w=bi, ghi_chu="Bước = 2 lần bước đai")

    # ------------------------------------------------------------ 6. Mặt cắt
    def zone_at(x):
        for z in det.zones:
            if z.x0 - 1e-6 <= x <= z.x1 + 1e-6:
                return z
        return det.zones[0] if det.zones else None

    def bars_at(x, lop):
        out = []
        layer = 2 if lop.endswith("2") else 1
        for m in det.marks:
            if m.loai != "doc" or m.lop != lop:
                continue
            if m.x0 - 1e-6 <= x <= m.x1 + 1e-6:
                out.append((m.so_luong, m.d, layer))
        return out

    cut_no = 0
    for k, sd in enumerate(segs):
        x0s, x1s = xs[k], xs[k + 1]
        cands = []
        if sd.kieu == "nhip":
            # gối trái (nếu có mômen âm), giữa nhịp
            sj = sup_by_x.get(round(x0s, 6))
            if sj and abs(sj.M) > 1e-6:
                cands.append(("gối", x0s + half + 0.1))
            cands.append(("nhịp", sd.nhip_sec.x if sd.nhip_sec else (x0s + x1s) / 2))
            if k == nseg - 1 or segs[k + 1].kieu != "nhip":
                sj = sup_by_x.get(round(x1s, 6))
                if sj and abs(sj.M) > 1e-6:
                    cands.append(("gối", x1s - half - 0.1))
        else:
            cands.append(("công-xôn", x1s - half - 0.1 if sd.kieu == "cx_trai" else x0s + half + 0.1))
        for kind, xc in cands:
            cut_no += 1
            cs = CrossSection(f"{cut_no}-{cut_no}", xc)
            cs.tren = bars_at(xc, "tren") + bars_at(xc, "tren2")
            cs.duoi = bars_at(xc, "duoi") + bars_at(xc, "duoi2")
            cs.dai = zone_at(xc)
            cs.giua = n_gia
            cs.ghi_chu = f"{sd.ten} – {kind}"
            det.sections.append(cs)

    det.notes.append("Chiều dài neo/nối: " + "; ".join(
        f"Ø{d}: Lan = {v[0]} mm, Ll = {v[1]} mm" for d, v in sorted(det.lan.items())))
    det.notes.append(f"Cây thép thương phẩm dài {BAR_STOCK} m; thanh dài hơn được nối chồng (đã cộng chiều dài nối).")
    det.notes.append("Thép mũ cắt tại điểm mômen âm còn lại do thép chạy suốt chịu được, cộng đoạn kéo dài "
                     "w = max(20d; h0); không ngắn hơn L/4 và Lan tính từ mép gối.")
    return det


def summary_by_diameter(det: Detail, n_beam: int = 1):
    out = {}
    for m in det.marks:
        L = m.dai_1_mm / 1000.0 * m.so_luong * n_beam
        kg = L * m.kg_per_m
        a = out.setdefault(m.d, [0.0, 0.0])
        a[0] += L
        a[1] += kg
    return dict(sorted(out.items()))
