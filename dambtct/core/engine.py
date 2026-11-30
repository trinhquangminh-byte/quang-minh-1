"""Bộ điều phối: tiết diện sơ bộ → tải → nội lực → thiết kế → (lặp) → khối lượng."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np

from . import design as dz
from .datastore import Data
from .loads import SegmentLoad, segment_loads
from .model import BeamInput
from .solver import BeamSolver, LoadCase, Structure

B_STD = [200, 220, 250, 300, 350, 400, 450, 500, 600, 700, 800]
H_MAX = 2000


# ===================================================================== Kết quả
@dataclass
class SectionDesign:
    ten: str
    kieu: str                       # "nhip" | "goi"
    x: float                        # vị trí (m)
    M: float                        # kN·m tính toán (có dấu)
    flex: Optional[dz.FlexureResult] = None
    bars: Optional[dz.BarSet] = None          # thép chịu kéo
    bars_nen: Optional[dz.BarSet] = None      # thép chịu nén (nếu cốt kép)
    Mu: float = 0.0
    M_tc: float = 0.0
    M_dh: float = 0.0
    sls: Optional[dz.SectionSLS] = None
    ok: bool = True


@dataclass
class SegmentDesign:
    ten: str
    kieu: str                       # nhip | cx_trai | cx_phai
    L: float
    x0: float
    load: SegmentLoad
    nhip_sec: Optional[SectionDesign] = None
    shear_trai: Optional[dz.ShearResult] = None
    shear_phai: Optional[dz.ShearResult] = None
    f: float = 0.0                  # độ võng (m)
    f_lim: float = 0.0
    f_den: float = 0.0
    ok: bool = True

    @property
    def shear_max(self) -> Optional[dz.ShearResult]:
        c = [s for s in (self.shear_trai, self.shear_phai) if s]
        return max(c, key=lambda s: s.Q) if c else None


@dataclass
class Envelope:
    x: np.ndarray
    M_max: np.ndarray
    M_min: np.ndarray
    V_max: np.ndarray
    V_min: np.ndarray
    w_tc: np.ndarray        # độ võng × EI dưới tải tiêu chuẩn (để vẽ dạng)


@dataclass
class QuantityLine:
    hang_muc: str
    dien_giai: str
    don_vi: str
    kl: float


@dataclass
class SteelLine:
    vi_tri: str
    ky_hieu: str
    d: int
    so_thanh: int
    dai_1: float      # m
    tong_dai: float   # m
    kg: float


@dataclass
class BeamResult:
    inp: BeamInput
    b: float
    h: float
    mat: dz.Mat
    segments: List[SegmentDesign]
    supports: List[SectionDesign]
    env: Envelope
    reactions_tt: np.ndarray
    log: List[str]
    warnings: List[str]
    ok: bool
    concrete: List[QuantityLine] = field(default_factory=list)
    formwork: List[QuantityLine] = field(default_factory=list)
    steel: List[SteelLine] = field(default_factory=list)
    detail: object = None

    @property
    def V_be_tong(self) -> float:
        return sum(q.kl for q in self.concrete)

    @property
    def S_van_khuon(self) -> float:
        return sum(q.kl for q in self.formwork)

    def steel_by_group(self) -> Dict[str, float]:
        g = {"d≤10": 0.0, "d≤18": 0.0, "d>18": 0.0}
        for s in self.steel:
            k = "d≤10" if s.d <= 10 else ("d≤18" if s.d <= 18 else "d>18")
            g[k] += s.kg
        return g



# ===================================================================== Tiết diện sơ bộ
def preliminary_section(inp: BeamInput) -> tuple:
    m = 10.0 if inp.loai_dam == "chinh" else 14.0
    Lmax = max(s.L for s in inp.spans)
    h = Lmax / m * 1000
    for cx in (inp.cx_trai, inp.cx_phai):
        if cx.L > 0:
            h = max(h, cx.L / 6.0 * 1000)
    h = max(math.ceil(h / 50.0) * 50, 300 if inp.loai_dam == "chinh" else 250)
    b = _b_for(h)
    return b, h


def _b_for(h: float) -> float:
    target = 0.4 * h
    for b in B_STD:
        if b >= target - 1e-6:
            return float(max(b, 200))
    return float(B_STD[-1])


def sizing_note(inp: BeamInput) -> str:
    Lmax = max(s.L for s in inp.spans)
    if inp.loai_dam == "chinh":
        return (f"Dầm chính: h = (1/8 ÷ 1/12)·L, chọn L/10 = {Lmax*100:.0f} mm; b = (0,3 ÷ 0,5)·h")
    return f"Dầm phụ: h = (1/12 ÷ 1/16)·L, chọn L/14 = {Lmax*1000/14:.0f} mm; b = (0,3 ÷ 0,5)·h"


# ===================================================================== Phân tích
def _structure(inp: BeamInput) -> Structure:
    segs = inp.segments()
    lengths = [s[1] for s in segs]
    sup = []
    n = len(segs)
    for j in range(n + 1):
        if j == 0:
            sup.append("free" if inp.cx_trai.L > 0 else ("fixed" if inp.goi_trai == "ngam" else "pin"))
        elif j == n:
            sup.append("free" if inp.cx_phai.L > 0 else ("fixed" if inp.goi_phai == "ngam" else "pin"))
        else:
            sup.append("pin")
    return Structure(lengths, sup, n_div=40)


def _seg_index_of_point(inp: BeamInput, nhip: int) -> Optional[int]:
    n = len(inp.spans)
    off = 1 if inp.cx_trai.L > 0 else 0
    if nhip == 0:
        return 0 if inp.cx_trai.L > 0 else None
    if 1 <= nhip <= n:
        return nhip - 1 + off
    if nhip == n + 1 and inp.cx_phai.L > 0:
        return n + off
    return None


def _seg_name(kind: str, idx_span: int) -> str:
    return {"cx_trai": "Công-xôn trái", "cx_phai": "Công-xôn phải"}.get(kind, f"Nhịp {idx_span}")


def analyse_direct(inp: BeamInput):
    """Dựng biểu đồ bao từ nội lực người dùng nhập (M nhịp, M gối, Q) – không tính tải."""
    nl = inp.noi_luc
    segs = inp.segments()
    n = len(segs)
    st = _structure(inp)
    base = BeamSolver(st).solve([LoadCase([0.0] * n)])[0]
    x = base.x
    Mn = [float(v) for v in nl["M_nhip"]]
    Mg = [abs(float(v)) for v in nl["M_goi"]]
    Qs = [abs(float(v)) for v in nl["Q"]]
    if len(Mn) != n or len(Mg) != n + 1 or len(Qs) != n:
        raise ValueError("Số liệu nội lực không khớp số nhịp")
    zeros = np.zeros_like(x)
    Mmax, Mmin, Vmax, Vmin = zeros.copy(), zeros.copy(), zeros.copy(), zeros.copy()
    wtc, wdh = zeros.copy(), zeros.copy()
    hs, rdh = max(inp.he_so_tc, 1.0), inp.ty_le_dai_han
    q1 = []
    eps = 1e-9
    for i, (kind, L, _sp) in enumerate(segs):
        x0, x1 = st.x_nodes_seg[i], st.x_nodes_seg[i + 1]
        m = (x >= x0 - eps) & (x <= x1 + eps)
        xi = np.clip((x - x0) / L, 0.0, 1.0)
        Ml, Mr, Q = Mg[i], Mg[i + 1], Qs[i]
        if kind == "nhip":
            Mmid = max(Mn[i], 0.0)
            M0 = Mmid + (Ml + Mr) / 2.0
            full = -Ml * (1 - xi) - Mr * xi + 4.0 * M0 * xi * (1 - xi)
            pos = np.maximum(full, 0.0)
            if pos.max() > 1e-9:
                pos = pos * (Mmid / pos.max())
            M0n = 0.6 * M0
            neg = np.minimum(-Ml * (1 - xi) - Mr * xi + 4.0 * M0n * xi * (1 - xi), 0.0)
            Mmax[m], Mmin[m] = pos[m], neg[m]
            V1 = Q - 2.0 * Q * xi
            Vmax[m], Vmin[m] = np.maximum(V1, 0.0)[m], np.minimum(V1, 0.0)[m]
            fmid = L * L * (5.0 / 48.0 * Mmid / hs - (Ml + Mr) / hs / 96.0)
            fmid = max(fmid, L * L * Mmid / hs / 24.0)
            shape = 4.0 * xi * (1 - xi)
            q1.append(0.8 * 2.0 * Q / L)
        else:
            Ms = max(Ml, Mr)
            arm = xi if kind == "cx_trai" else (1 - xi)      # 1 tại ngàm
            Mmin[m] = (-Ms * arm ** 2)[m]
            Vmin[m] = (-Q * arm)[m]
            Vmax[m] = (Q * arm)[m]
            fmid = L * L * Ms / hs / 4.0
            shape = arm ** 2
            q1.append(0.8 * 2.0 * Q / L)
        wtc[m] = (fmid * shape)[m]
        wdh[m] = (rdh * fmid * shape)[m]
    reactions = np.zeros(n + 1)
    for i in range(n):
        reactions[i] += Qs[i]
        reactions[i + 1] += Qs[i]
    for j, s_ in enumerate(st.supports):
        if s_ == "free":
            reactions[j] = 0.0
    return dict(st=st, loads=[SegmentLoad() for _ in segs], x=x, Mmax=Mmax, Mmin=Mmin, Vmax=Vmax, Vmin=Vmin,
                Mtc_max=Mmax / hs, Mtc_min=Mmin / hs, Mdh_max=rdh * Mmax / hs, Mdh_min=rdh * Mmin / hs,
                wtc=wtc, wdh=wdh, reactions=reactions, q1=q1)


def analyse(inp: BeamInput, data: Data, b: float, h: float):
    """Tính tải và nội lực cho tiết diện b×h (mm). Trả về (loads, struct, envelopes...)."""
    if inp.noi_luc:
        return analyse_direct(inp)
    d2737 = data.tcvn2737
    gf = d2737["gamma_f"]
    segs = inp.segments()
    st = _structure(inp)
    loads = [segment_loads(inp, s[2], s[1], b, h, d2737) for s in segs]
    nseg = len(segs)

    pts_G, pts_P = [], []
    for pl in inp.point_loads:
        i = _seg_index_of_point(inp, pl.nhip)
        if i is None:
            continue
        if pl.G:
            pts_G.append((i, pl.a, pl.G))
        if pl.P:
            pts_P.append((i, pl.a, pl.P))

    g_gf_pt = gf["lop_hoan_thien"]
    p_gf_pt = gf["hoat_tai_tu_2kPa"]

    def dead_case(kind):
        q = [getattr(l, "g_tt" if kind == "tt" else "g_tc") for l in loads]
        f = g_gf_pt if kind == "tt" else 1.0
        return LoadCase(q, [(i, a, G * f) for (i, a, G) in pts_G])

    def live_case(i_seg, kind):
        q = [0.0] * nseg
        attr = {"tt": "p_tt", "tc": "p_tc", "dh": "p_dh"}[kind]
        q[i_seg] = getattr(loads[i_seg], attr)
        f = {"tt": p_gf_pt, "tc": 1.0, "dh": 0.35}[kind]
        return LoadCase(q, [(i, a, P * f) for (i, a, P) in pts_P if i == i_seg])

    cases = [dead_case("tt")] + [live_case(i, "tt") for i in range(nseg)]
    cases += [dead_case("tc")] + [live_case(i, "tc") for i in range(nseg)]
    cases += [live_case(i, "dh") for i in range(nseg)]
    res = BeamSolver(st).solve(cases)
    D_tt, L_tt = res[0], res[1:1 + nseg]
    D_tc, L_tc = res[1 + nseg], res[2 + nseg:2 + 2 * nseg]
    L_dh = res[2 + 2 * nseg:]

    def env(base, lives, attr):
        arr = getattr(base, attr)
        pos = arr + sum(np.maximum(getattr(l, attr), 0) for l in lives)
        neg = arr + sum(np.minimum(getattr(l, attr), 0) for l in lives)
        return pos, neg

    Mmax, Mmin = env(D_tt, L_tt, "M")
    Vmax, Vmin = env(D_tt, L_tt, "V")
    Mtc_max, Mtc_min = env(D_tc, L_tc, "M")
    Mdh_max, Mdh_min = env(D_tc, L_dh, "M")
    wtc, _ = env(D_tc, L_tc, "w")
    wdh, _ = env(D_tc, L_dh, "w")
    x = D_tt.x
    reactions = D_tt.reactions + sum(np.maximum(l.reactions, 0) for l in L_tt)
    return dict(st=st, loads=loads, x=x, Mmax=Mmax, Mmin=Mmin, Vmax=Vmax, Vmin=Vmin,
                Mtc_max=Mtc_max, Mtc_min=Mtc_min, Mdh_max=Mdh_max, Mdh_min=Mdh_min,
                wtc=wtc, wdh=wdh, reactions=reactions)


def design_beam(inp: BeamInput, data: Data, b: float, h: float, mat: dz.Mat):
    A = analyse(inp, data, b, h)
    st, x = A["st"], A["x"]
    segs = inp.segments()
    cover = inp.lop_bao_ve
    ds = 8.0
    hs_mm = inp.hs * 1000 if inp.co_san else 0.0
    ok_all = True
    eps = 1e-6

    def in_seg(i, inner=True):
        x0, x1 = st.x_nodes_seg[i], st.x_nodes_seg[i + 1]
        if inner:
            return (x > x0 + eps) & (x < x1 - eps)
        return (x >= x0 - eps) & (x <= x1 + eps)

    def design_section(sec: SectionDesign, M_abs, top: bool, bf=0.0, hf=0.0, M_tc=0.0, M_dh=0.0):
        a = cover + ds + 10
        bars = None
        fr = None
        for _ in range(3):
            fr = dz.flexure(M_abs, b, h, a, mat, bf, hf)
            bars = dz.choose_bars(fr.As_req, b, cover, ds, top=top, d_min=14 if M_abs > 0 else 12)
            if bars is None:
                break
            a_new = dz.a_of(bars, cover, ds)
            if abs(a_new - a) < 1:
                break
            a = a_new
        sec.flex = fr
        sec.bars = bars
        sec.b_mm = b
        if fr.can_cot_kep:
            sec.bars_nen = dz.choose_bars(fr.Asc_req, b, cover, ds, top=not top, d_min=14)
        if bars is None:
            sec.ok = False
            fr.ghi_chu.append("Không bố trí được thép trong bề rộng dầm")
            return sec
        Asc = sec.bars_nen.area if sec.bars_nen else 0.0
        sec.Mu = dz.moment_capacity(bars.area, Asc, b, fr.h0, 40.0, mat, bf, hf)
        fr.Mu = sec.Mu
        fr.mu = bars.area / (b * fr.h0)
        if sec.Mu + 1e-6 < M_abs:
            sec.ok = False
            fr.ghi_chu.append(f"Mu = {sec.Mu:.1f} < M = {M_abs:.1f} kN·m")
        if fr.can_cot_kep and not inp.cho_phep_cot_kep:
            sec.ok = False
        sec.M_tc, sec.M_dh = M_tc, M_dh
        lim_l = data.tcvn5574["nut_gioi_han_dai_han_mm"]
        lim_s = data.tcvn5574["nut_gioi_han_ngan_han_mm"]
        sec.sls = dz.sls_section(M_tc, M_dh, b, h, fr.h0, bars.area, 0.0, 40.0, bars.d, mat)
        # Nếu nứt vượt giới hạn: tăng dần diện tích thép (tối đa 1,6 lần) trước khi phải tăng tiết diện
        k = 1.0
        while (sec.sls.acrc_long > lim_l or sec.sls.acrc_short > lim_s) and k < 1.6:
            k += 0.1
            nb = dz.choose_bars(max(fr.As_req, bars.area) * 1.1, b, cover, ds, top=top, d_min=14)
            if nb is None:
                break
            bars = nb
            sec.bars = bars
            sec.sls = dz.sls_section(M_tc, M_dh, b, h, h - dz.a_of(bars, cover, ds), bars.area, 0.0, 40.0,
                                     bars.d, mat)
            sec.Mu = dz.moment_capacity(bars.area, Asc, b, h - dz.a_of(bars, cover, ds), 40.0, mat, bf, hf)
            fr.Mu = sec.Mu
            if k > 1.05 and "Tăng thép để hạn chế bề rộng vết nứt" not in fr.ghi_chu:
                fr.ghi_chu.append("Tăng thép để hạn chế bề rộng vết nứt")
        fr.mu = bars.area / (b * fr.h0)
        if sec.sls.acrc_long > lim_l or sec.sls.acrc_short > lim_s:
            sec.ok = False
        return sec

    # ---- tiết diện gối
    supports = []
    for j in range(len(st.supports)):
        if st.supports[j] == "free":
            continue
        xj = st.x_nodes_seg[j]
        near = np.abs(x - xj) < 1e-6
        Mneg = float(np.min(A["Mmin"][near])) if near.any() else 0.0
        Mneg = min(Mneg, 0.0)
        ten = f"Gối {len(supports) + 1} (x = {xj:.2f} m)"
        sec = SectionDesign(ten, "goi", xj, Mneg)
        Mtc = abs(min(float(np.min(A["Mtc_min"][near])), 0.0)) if near.any() else 0.0
        Mdh = abs(min(float(np.min(A["Mdh_min"][near])), 0.0)) if near.any() else 0.0
        design_section(sec, abs(Mneg), top=True, M_tc=Mtc, M_dh=Mdh)
        supports.append(sec)
        ok_all &= sec.ok

    # ---- từng đoạn
    seg_designs = []
    span_no = 0
    q1_list = []
    for i, (kind, L, sp) in enumerate(segs):
        if kind == "nhip":
            span_no += 1
        ld = A["loads"][i]
        sd = SegmentDesign(_seg_name(kind, span_no), kind, L, float(st.x_nodes_seg[i]), ld)
        m_in = in_seg(i)
        m_all = in_seg(i, inner=False)
        # nhịp: mômen dương lớn nhất
        if kind == "nhip":
            k = int(np.argmax(np.where(m_in, A["Mmax"], -1e18)))
            Mpos = max(float(A["Mmax"][k]), 0.0)
            bf = hf = 0.0
            if inp.co_san and inp.tinh_tiet_dien_T and hs_mm > 0:
                hf = hs_mm
                Sf = min(L * 1000 / 6.0, 6 * hf)
                Bs = [B for B in (sp.B_trai, sp.B_phai) if B > 0]
                if Bs:
                    Sf = min(Sf, min(Bs) * 1000 / 2.0)
                bf = b + 2 * Sf if Bs else 0.0
                if not Bs:
                    hf = 0.0
            sec = SectionDesign(f"{sd.ten} - giữa nhịp (x = {x[k]:.2f} m)", "nhip", float(x[k]), Mpos)
            Mtc = max(float(np.max(np.where(m_in, A["Mtc_max"], 0))), 0.0)
            Mdh = max(float(np.max(np.where(m_in, A["Mdh_max"], 0))), 0.0)
            design_section(sec, Mpos, top=False, bf=bf, hf=hf, M_tc=Mtc, M_dh=Mdh)
            sd.nhip_sec = sec
            ok_all &= sec.ok
        # lực cắt hai đầu
        q1 = A["q1"][i] if "q1" in A else ld.g_tt + 0.5 * ld.p_tt
        x0, x1 = st.x_nodes_seg[i], st.x_nodes_seg[i + 1]
        h0 = h - (cover + ds + 10)
        for side, xe in (("trai", x0), ("phai", x1)):
            if (side == "trai" and kind == "cx_trai") or (side == "phai" and kind == "cx_phai"):
                continue  # đầu tự do
            near = m_all & (np.abs(x - xe) < 1e-6)
            Q = float(np.max(np.maximum(np.abs(A["Vmax"][near]), np.abs(A["Vmin"][near])))) if near.any() else 0.0
            # chỉ lấy giá trị phía trong đoạn
            idx = np.where(near)[0]
            if len(idx):
                if side == "trai":
                    j = idx.max()
                else:
                    j = idx.min()
                Q = max(abs(A["Vmax"][j]), abs(A["Vmin"][j]))
            sr = dz.shear(Q, q1, b, h, h0, mat)
            sr.vi_tri = f"{sd.ten} - đầu {'trái' if side == 'trai' else 'phải'}"
            setattr(sd, f"shear_{side}", sr)
            if not sr.ok:
                sd.ok = False
        # độ võng
        sec_ref = sd.nhip_sec
        if sec_ref is None:  # công-xôn: dùng tiết diện gối
            jsup = i + 1 if kind == "cx_trai" else i
            xs_sup = st.x_nodes_seg[jsup]
            sec_ref = min(supports, key=lambda s: abs(s.x - xs_sup)) if supports else None
        if sec_ref is not None and sec_ref.sls is not None:
            wt = np.where(m_all, A["wtc"], 0)
            wl = np.where(m_all, A["wdh"], 0)
            k = int(np.argmax(np.abs(wt)))
            sls = sec_ref.sls
            f = abs(wt[k]) / sls.D_short_total - abs(wl[k]) / sls.D_short_long + abs(wl[k]) / sls.D_long_long
            if kind != "nhip":
                # trừ chuyển vị của gối (= 0) – công-xôn đo từ gối nên giữ nguyên
                pass
            sd.f = f
            sd.f_lim, sd.f_den = dz.deflection_limit(L, kind != "nhip", data.tcvn5574["vong_gioi_han"])
            if f > sd.f_lim:
                sd.ok = False
        ok_all &= sd.ok
        seg_designs.append(sd)
        q1_list.append(q1)

    env = Envelope(x, A["Mmax"], A["Mmin"], A["Vmax"], A["Vmin"], A["wtc"])
    return seg_designs, supports, env, A["reactions"], ok_all


def failure_reasons(segs: List[SegmentDesign], sups: List[SectionDesign], inp: BeamInput, data: Data) -> List[str]:
    out = []
    lim_l = data.tcvn5574["nut_gioi_han_dai_han_mm"]
    lim_s = data.tcvn5574["nut_gioi_han_ngan_han_mm"]
    secs = [s.nhip_sec for s in segs if s.nhip_sec] + list(sups)
    for s in secs:
        if s.flex and s.flex.can_cot_kep and not inp.cho_phep_cot_kep:
            out.append(f"{s.ten}: αm > αR (cần cốt kép)")
        if s.bars is None:
            out.append(f"{s.ten}: không bố trí được thép")
        elif s.Mu + 1e-6 < abs(s.M):
            out.append(f"{s.ten}: Mu < M")
        if s.sls and (s.sls.acrc_long > lim_l or s.sls.acrc_short > lim_s):
            out.append(f"{s.ten}: bề rộng vết nứt vượt giới hạn "
                       f"({s.sls.acrc_long:.3f}/{s.sls.acrc_short:.3f} mm)")
    for sd in segs:
        for sr in (sd.shear_trai, sd.shear_phai):
            if sr and not sr.ok:
                out.append(f"{sr.vi_tri}: không đạt điều kiện chịu cắt")
        if sd.f_lim and sd.f > sd.f_lim:
            out.append(f"{sd.ten}: độ võng f = {sd.f*1000:.1f} mm > [f] = {sd.f_lim*1000:.1f} mm")
    return out


def run(inp: BeamInput, data: Optional[Data] = None) -> BeamResult:
    data = data or Data()
    mat = dz.make_mat(data.tcvn5574, inp.be_tong, inp.thep_doc, inp.thep_dai, inp.gamma_b1)
    log = []
    if inp.tu_dong_tiet_dien:
        b, h = preliminary_section(inp)
        log.append(sizing_note(inp))
        log.append(f"Tiết diện sơ bộ: b×h = {b:.0f}×{h:.0f} mm")
    else:
        b, h = float(inp.b), float(inp.h)
        log.append(f"Tiết diện do người dùng chọn: b×h = {b:.0f}×{h:.0f} mm")

    it = 0
    while True:
        it += 1
        segs, sups, env, reac, ok = design_beam(inp, data, b, h, mat)
        if ok or not inp.tu_dong_tiet_dien or h >= H_MAX or it > 40:
            break
        reasons = failure_reasons(segs, sups, inp, data)
        log.append(f"Lần {it}: {b:.0f}×{h:.0f} không đạt – " + "; ".join(reasons[:3]) + " → tăng h thêm 50 mm")
        h += 50
        b = max(b, _b_for(h))
    warnings = failure_reasons(segs, sups, inp, data)
    if ok:
        log.append(f"Tiết diện chọn: b×h = {b:.0f}×{h:.0f} mm – đạt tất cả điều kiện kiểm tra")
    else:
        log.append(f"Tiết diện b×h = {b:.0f}×{h:.0f} mm CHƯA ĐẠT")
    res = BeamResult(inp, b, h, mat, segs, sups, env, reac, log, warnings, ok)
    from .quantity import compute_quantities
    from .detailing import build_detail
    res.detail = build_detail(res)
    compute_quantities(res)
    return res
