"""Tính cột BTCT tiết diện chữ nhật chịu nén lệch tâm (xiên) theo TCVN 5574:2018.

Nội lực nhập trực tiếp (giá trị tính toán) theo từng tầng: N (nén dương, kN), Mx, My (kN·m).
- Mx: mômen uốn quanh trục x → độ lệch tâm theo cạnh h.  My: quanh trục y → theo cạnh b.
- Uốn dọc: hệ số η = 1/(1 − N/Ncr), Ncr = π²D/l0², D = kb·Eb·I + ks·Es·Is (TCVN 5574:2018 mục 8.1.2.4).
- Nén lệch tâm xiên: quy đổi về lệch tâm phẳng tương đương M = M1 + m0·M2·h/b (phương pháp gần đúng
  thường dùng trong thực hành thiết kế tại Việt Nam); thép đặt đối xứng.
Đơn vị nội bộ: N, mm, MPa.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional

from . import design as dz
from .detailing import anchorage, round_up

COL_BARS = [14, 16, 18, 20, 22, 25, 28, 32]


@dataclass
class ColumnFloor:
    tang: str = "1"
    H: float = 3.6           # chiều cao tầng (m)
    N: float = 0.0           # kN (nén +)
    Mx: float = 0.0          # kN·m
    My: float = 0.0
    b: float = 0.0           # mm (0 = tự chọn)
    h: float = 0.0


@dataclass
class ColumnInput:
    ten: str = "C1"
    floors: List[ColumnFloor] = field(default_factory=list)   # từ tầng dưới lên
    so_luong: int = 1


@dataclass
class ColumnFloorResult:
    tang: str
    H: float
    N: float
    Mx: float
    My: float
    b: float = 0.0
    h: float = 0.0
    l0: float = 0.0
    lam: float = 0.0
    eta_x: float = 1.0
    eta_y: float = 1.0
    phuong: str = ""
    M_td: float = 0.0          # kN·m mômen quy đổi
    e0: float = 0.0            # mm
    truong_hop: str = ""
    As_1: float = 0.0          # mm² mỗi phía (theo phương tính)
    As_min: float = 0.0
    n_b: int = 2               # số thanh trên cạnh b (kể cả góc)
    n_h: int = 2               # số thanh trên cạnh h (kể cả góc)
    d: int = 16
    As_chon_1: float = 0.0     # mỗi phía chịu lực
    As_tong: float = 0.0
    mu: float = 0.0            # %
    d_dai: int = 6
    s_dai: int = 200
    s_dai_noi: int = 100
    dai_c_b: int = 0           # số đai C giữ thanh giữa cạnh b (vắt qua chiều h) mỗi lớp
    dai_c_h: int = 0           # số đai C giữ thanh giữa cạnh h (vắt qua chiều b)
    Nu_ok: bool = True
    he_so_su_dung: float = 0.0
    ok: bool = True
    ghi_chu: List[str] = field(default_factory=list)

    @property
    def bo_tri(self) -> str:
        n = 2 * (self.n_b + self.n_h) - 4
        return f"{n}Ø{self.d}"


@dataclass
class ColumnResult:
    inp: ColumnInput
    floors: List[ColumnFloorResult]
    ok: bool
    V_be_tong: float = 0.0
    S_van_khuon: float = 0.0
    steel_kg: dict = field(default_factory=dict)   # d -> kg
    marks: list = field(default_factory=list)      # dòng thống kê thép


# ------------------------------------------------------------------ thiết kế tiết diện
def _ncr(N, b, h, l0, e0, As_tot, a, mat, phiL):
    I = b * h ** 3 / 12.0
    Is = As_tot * (h / 2 - a) ** 2
    de = min(max(e0 / h, 0.15), 1.5)
    kb = 0.15 / (phiL * (0.3 + de))
    D = kb * mat.Eb * I + 0.7 * mat.Es * Is
    return math.pi ** 2 * D / (l0 ** 2)


def _symmetric_As(N, e0, b, h, a, mat):
    """Diện tích thép mỗi phía As = As' (mm²) cho nén lệch tâm phẳng. Trả (As, trường hợp)."""
    Rb, Rs, Rsc = mat.Rb, mat.Rs, mat.Rsc
    h0 = h - a
    za = h0 - a
    e = e0 + za / 2
    x = N / (Rb * b)
    xiR = mat.xi_R
    if x <= xiR * h0:
        if x >= 2 * a:
            As = (N * e - Rb * b * x * (h0 - x / 2)) / (Rsc * za)
        else:
            As = N * (e - za) / (Rs * za)
        return As, "Lệch tâm lớn"
    an = N / (Rb * b * h0)
    am1 = N * e / (Rb * b * h0 ** 2)
    dl = a / h0
    a_s = (am1 - an * (1 - an / 2)) / (1 - dl)
    xi = (an * (1 - xiR) + 2 * a_s * xiR) / (1 - xiR + 2 * a_s) if (1 - xiR + 2 * a_s) > 0 else 1.0
    xi = min(max(xi, xiR), 1.0)
    As = Rb * b * h0 / Rsc * (am1 - xi * (1 - xi / 2)) / (1 - dl)
    return As, "Lệch tâm bé"


def _capacity_ok(N, e0, b, h, a, As1, mat):
    """Kiểm tra N·e ≤ Rb·b·x·(h0 − x/2) + Rsc·As'·(h0 − a') với x từ cân bằng lực."""
    Rb, Rs, Rsc = mat.Rb, mat.Rs, mat.Rsc
    h0 = h - a
    za = h0 - a
    e = e0 + za / 2
    xiR = mat.xi_R

    def sigma(x):
        xi = x / h0
        if xi <= xiR:
            return Rs
        return max((2 * (1 - xi) / (1 - xiR) - 1) * Rs, -Rsc)

    def f(x):
        return Rb * b * x + Rsc * As1 - sigma(x) * As1 - N

    lo, hi = 0.0, h
    if f(hi) < 0:               # vượt khả năng chịu nén
        return False, 9.99
    if f(lo) > 0:
        x = 0.0
    else:
        for _ in range(80):
            mid = (lo + hi) / 2
            if f(mid) > 0:
                hi = mid
            else:
                lo = mid
        x = (lo + hi) / 2
    x = min(x, h0)
    cap = Rb * b * x * (h0 - x / 2) + Rsc * As1 * za
    ratio = N * e / cap if cap > 0 else 9.99
    return ratio <= 1.0 + 1e-6, ratio


def _mu_min(lam):
    if lam < 17:
        return 0.001
    if lam <= 35:
        return 0.0015
    if lam <= 83:
        return 0.002
    return 0.0025


def _arrange(As1, b_face, h_side, cover, ds):
    """Chọn d và số thanh trên mặt chịu lực (cạnh b_face) sao cho n·A ≥ As1, khoảng hở ≥ max(d, 50)
    và khoảng cách thanh ≤ 400 mm; số thanh mặt bên theo cấu tạo (≤ 400 mm)."""
    best = None
    for d in COL_BARS:
        A = dz.bar_area(d)
        avail = b_face - 2 * cover - 2 * ds - d
        n_max = int(avail // max(d + 50, 2 * d)) + 1
        n_req = max(2, math.ceil(As1 / A - 1e-9))
        n_space = max(2, math.ceil(avail / 400.0) + 1)
        n = max(n_req, n_space)
        if n > n_max:
            continue
        side_avail = h_side - 2 * cover - 2 * ds - d
        n_side = max(2, math.ceil(side_avail / 400.0) + 1)
        tot = 2 * n + 2 * (n_side - 2)
        score = n * A * 2 + (n_side - 2) * 2 * A + 3 * tot
        if best is None or score < best[0]:
            best = (score, d, n, n_side)
    if best is None:
        return None
    return best[1], best[2], best[3]


def design_floor(fl: ColumnFloor, b: float, h: float, mat: dz.Mat, cover: float, psi: float,
                 phiL: float) -> ColumnFloorResult:
    r = ColumnFloorResult(fl.tang, fl.H, fl.N, fl.Mx, fl.My, b, h)
    N = abs(fl.N) * 1e3
    ds = 8.0
    a = cover + ds + 10
    H = fl.H * 1000
    l0 = psi * H
    r.l0 = l0
    i_min = 0.289 * min(b, h)
    r.lam = l0 / i_min
    if r.lam > 120:
        r.ok = False
        r.ghi_chu.append(f"Độ mảnh λ = {r.lam:.0f} > 120")
    if N <= 0:
        r.ghi_chu.append("N ≤ 0: không tính như cấu kiện chịu nén")
        r.ok = False
        return r
    # độ lệch tâm ngẫu nhiên
    ea_x = max(H / 600, h / 30, 10.0)
    ea_y = max(H / 600, b / 30, 10.0)
    e0x = max(abs(fl.Mx) * 1e6 / N, ea_x)     # theo cạnh h
    e0y = max(abs(fl.My) * 1e6 / N, ea_y)     # theo cạnh b

    As_tot_guess = 0.01 * b * h
    for _it in range(4):
        def eta(dim, e0):
            if l0 / (0.289 * dim) <= 14:
                return 1.0
            Ncr = _ncr(N, b if dim == h else h, dim, l0, e0, As_tot_guess / 2, a, mat, phiL)
            if N >= 0.95 * Ncr:
                return None
            return 1.0 / (1.0 - N / Ncr)
        ex = eta(h, e0x)
        ey = eta(b, e0y)
        if ex is None or ey is None:
            r.ok = False
            r.ghi_chu.append("N ≥ Ncr (mất ổn định) → phải tăng tiết diện")
            return r
        r.eta_x, r.eta_y = ex, ey
        Mx1 = N * ex * e0x
        My1 = N * ey * e0y
        # quy đổi lệch tâm xiên về phẳng
        if Mx1 / h >= My1 / b:
            M1, M2, hh, bb, r.phuong = Mx1, My1, h, b, "theo cạnh h (Mx chính)"
        else:
            M1, M2, hh, bb, r.phuong = My1, Mx1, b, h, "theo cạnh b (My chính)"
        h0 = hh - a
        x1 = N / (mat.Rb * bb)
        m0 = 1 - 0.6 * x1 / h0 if x1 <= h0 else 0.4
        M = M1 + m0 * M2 * hh / bb
        e0 = M / N
        r.M_td = M / 1e6
        r.e0 = e0
        As1, r.truong_hop = _symmetric_As(N, e0, bb, hh, a, mat)
        r.As_min = _mu_min(r.lam) * bb * h0
        As1 = max(As1, r.As_min)
        r.As_1 = As1
        arr = _arrange(As1, bb, hh, cover, ds)
        if arr is None:
            r.ok = False
            r.ghi_chu.append("Không bố trí được thép trên cạnh cột → tăng tiết diện")
            return r
        d, n_face, n_side = arr
        if hh == h:
            r.n_b, r.n_h = n_face, n_side
        else:
            r.n_h, r.n_b = n_face, n_side
        r.d = d
        r.As_chon_1 = n_face * dz.bar_area(d)
        r.As_tong = (2 * (r.n_b + r.n_h) - 4) * dz.bar_area(d)
        a_new = cover + ds + d / 2
        if abs(As_tot_guess - r.As_tong) < 1 and abs(a_new - a) < 1:
            break
        As_tot_guess = r.As_tong
        a = a_new
    # kiểm tra lại khả năng chịu lực với thép đã chọn; nếu thiếu (do công thức gần đúng) thì tăng thép
    for _k in range(8):
        ok, ratio = _capacity_ok(N, r.e0, bb, hh, a, r.As_chon_1, mat)
        if ok:
            break
        arr = _arrange(r.As_chon_1 * 1.06, bb, hh, cover, ds)
        if arr is None:
            break
        d, n_face, n_side = arr
        if hh == h:
            r.n_b, r.n_h = n_face, n_side
        else:
            r.n_h, r.n_b = n_face, n_side
        r.d = d
        r.As_chon_1 = n_face * dz.bar_area(d)
        r.As_tong = (2 * (r.n_b + r.n_h) - 4) * dz.bar_area(d)
        a = cover + ds + d / 2
    r.mu = r.As_tong / (b * h) * 100
    r.Nu_ok = ok
    r.he_so_su_dung = ratio
    if not ok:
        r.ok = False
        r.ghi_chu.append(f"Không đủ khả năng chịu lực (N·e / khả năng = {ratio:.2f})")
    if r.mu > 3.0:
        r.ok = False
        r.ghi_chu.append(f"Hàm lượng thép μ = {r.mu:.2f}% > 3% → nên tăng tiết diện")
    # cốt đai (TCVN 5574:2018 mục 10.3.3): d_đai ≥ max(0,25·d; 6) – thực tế dùng tối thiểu Ø8
    d_need = max(0.25 * r.d, 8)
    r.d_dai = next(x for x in (8, 10, 12) if x >= d_need - 1e-9)
    s_lim = min(10 * r.d, 300) if r.mu > 3.0 else min(15 * r.d, 500, min(b, h))
    r.s_dai = max(int(s_lim // 50 * 50), 100)
    r.s_dai_noi = max(int(min(10 * r.d, r.s_dai) // 50 * 50), 50)
    r.dai_c_b = math.ceil(max(r.n_b - 2, 0) / 2)
    r.dai_c_h = math.ceil(max(r.n_h - 2, 0) / 2)
    return r


def preliminary(N_kN: float, mat: dz.Mat, k: float = 1.2) -> float:
    A = k * abs(N_kN) * 1e3 / mat.Rb
    s = max(math.ceil(math.sqrt(A) / 50.0) * 50, 220)
    return float(s)


def run_column(inp: ColumnInput, mat: dz.Mat, cover: float = 25.0, psi: float = 0.7, phiL: float = 1.7,
               group: int = 3) -> ColumnResult:
    floors = inp.floors
    results: List[Optional[ColumnFloorResult]] = [None] * len(floors)
    # gom tầng: mỗi nhóm `group` tầng dùng chung tiết diện, tiết diện tầng trên không lớn hơn tầng dưới
    groups = [list(range(i, min(i + group, len(floors)))) for i in range(0, len(floors), max(group, 1))]
    prev = None
    for g in groups:
        user = [(floors[i].b, floors[i].h) for i in g if floors[i].b > 0 and floors[i].h > 0]
        if user:
            sizes = None
        else:
            Nmax = max(abs(floors[i].N) for i in g)
            s0 = preliminary(Nmax, mat)
            if prev is not None:
                s0 = min(s0, prev)
            sizes = s0
        for _attempt in range(40):
            ok_all = True
            tmp = []
            for i in g:
                fl = floors[i]
                if fl.b > 0 and fl.h > 0:
                    b, h = fl.b, fl.h
                else:
                    b = h = sizes
                rr = design_floor(fl, b, h, mat, cover, psi, phiL)
                tmp.append(rr)
                ok_all &= rr.ok
            if ok_all or sizes is None or sizes >= 1500:
                break
            sizes += 50
        for i, rr in zip(g, tmp):
            results[i] = rr
        if sizes is not None:
            prev = sizes
    # tầng trên không được lớn hơn tầng dưới: nếu lớn hơn thì báo
    return ColumnResult(inp, results, all(r.ok for r in results))


# ------------------------------------------------------------------ khối lượng
def column_quantities(res: ColumnResult, mat: dz.Mat, cover: float, hs: float, n_mult: int = 1):
    """Bê tông, ván khuôn, thép từng tầng. hs: chiều dày sàn (m) để trừ ván khuôn."""
    n = max(res.inp.so_luong, 1) * n_mult
    V = S = 0.0
    kg = {}
    marks = []
    for k, r in enumerate(res.floors):
        b, h = r.b / 1000, r.h / 1000
        V += n * b * h * r.H
        S += n * 2 * (b + h) * max(r.H - hs, 0)
        if r.As_tong <= 0:
            continue
        lan, ll, _ = anchorage(r.d, mat)
        nbar = 2 * (r.n_b + r.n_h) - 4
        L1 = r.H * 1000 + ll                 # mỗi tầng + đoạn nối chồng lên tầng trên
        marks.append(dict(cot=res.inp.ten, tang=r.tang, ten=f"Thép dọc tầng {r.tang}", d=r.d, so_luong=nbar * n,
                          dai_1=L1, ghi_chu=f"nối chồng Ll = {ll} mm"))
        # đai: vùng nối chồng bước s_noi, còn lại s
        Hmm = r.H * 1000
        n_noi = math.ceil(ll / r.s_dai_noi)
        n_th = math.ceil(max(Hmm - ll, 0) / r.s_dai) + 1
        n_set = n_noi + n_th
        bi, hi = r.b - 2 * cover, r.h - 2 * cover
        hk = max(6 * r.d_dai, 75)
        L_dai = 2 * (bi + hi) + 2 * hk
        marks.append(dict(cot=res.inp.ten, tang=r.tang, ten=f"Đai bao Ø{r.d_dai} tầng {r.tang}", d=r.d_dai,
                          so_luong=n_set * n, dai_1=L_dai, ghi_chu=f"a{r.s_dai}, vùng nối a{r.s_dai_noi}",
                          dai_w=bi, dai_h=hi))
        for cnt, span, lab in ((r.dai_c_b, hi, "vắt qua cạnh h"), (r.dai_c_h, bi, "vắt qua cạnh b")):
            if cnt:
                marks.append(dict(cot=res.inp.ten, tang=r.tang, ten=f"Đai C Ø{r.d_dai} tầng {r.tang} ({lab})",
                                  d=r.d_dai, so_luong=n_set * cnt * n, dai_1=span + 2 * hk,
                                  ghi_chu="giữ thanh giữa cạnh, cách 1 thanh 1 đai", dai_w=span))
    for m in marks:
        w = m["so_luong"] * m["dai_1"] / 1000 * 0.00617 * m["d"] ** 2
        m["tong_dai"] = m["so_luong"] * m["dai_1"] / 1000
        m["kg"] = w
        kg[m["d"]] = kg.get(m["d"], 0.0) + w
    res.V_be_tong, res.S_van_khuon, res.steel_kg, res.marks = V, S, dict(sorted(kg.items())), marks
    return res


def round_mm(v):
    return round_up(v, 10)
