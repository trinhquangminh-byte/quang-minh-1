"""Tính toán tiết diện dầm BTCT theo TCVN 5574:2018.

Đơn vị nội bộ: N, mm, MPa (N/mm²). Mômen vào hàm tính bằng kN·m sẽ được đổi sang N·mm.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional

BAR_DIAMETERS = [12, 14, 16, 18, 20, 22, 25, 28, 32]
STIRRUP_DIAMETERS = [6, 8, 10, 12]


def bar_area(d: float) -> float:
    return math.pi * d * d / 4.0


@dataclass
class Mat:
    Rb: float
    Rbt: float
    Rb_ser: float
    Rbt_ser: float
    Eb: float
    phi_cr: float
    Rs: float
    Rsc: float
    Rs_ser: float
    Rsw: float
    Es: float
    eps_b2: float
    eps_red_short: float
    eps_red_long: float
    phi_b1: float
    phi_b2: float
    phi_sw: float
    mu_min: float

    @property
    def xi_R(self) -> float:
        eps_s_el = self.Rs / self.Es
        return 0.8 / (1.0 + eps_s_el / self.eps_b2)

    @property
    def alpha_R(self) -> float:
        x = self.xi_R
        return x * (1 - 0.5 * x)


def make_mat(d5574: dict, be_tong: str, thep_doc: str, thep_dai: str, gamma_b1: float) -> Mat:
    c = d5574["be_tong"][be_tong]
    s = d5574["cot_thep"][thep_doc]
    w = d5574["cot_thep"][thep_dai]
    return Mat(Rb=c["Rb"] * gamma_b1, Rbt=c["Rbt"] * gamma_b1, Rb_ser=c["Rb_ser"], Rbt_ser=c["Rbt_ser"],
               Eb=c["Eb"], phi_cr=c["phi_b_cr"], Rs=s["Rs"], Rsc=s["Rsc"], Rs_ser=s["Rs_ser"],
               Rsw=w["Rsw"], Es=d5574["Es"], eps_b2=d5574["eps_b2"],
               eps_red_short=d5574["eps_b1_red_ngan_han"], eps_red_long=d5574["eps_b1_red_dai_han"],
               phi_b1=d5574["phi_b1"], phi_b2=d5574["phi_b2"], phi_sw=d5574["phi_sw"],
               mu_min=d5574["mu_min"])


# ---------------------------------------------------------------- Bố trí thép
@dataclass
class BarSet:
    n: int
    d: int
    layers: int = 1

    @property
    def area(self) -> float:
        return self.n * bar_area(self.d)

    def __str__(self):
        s = f"{self.n}Ø{self.d}"
        return s + (" (2 lớp)" if self.layers == 2 else "")


def max_bars_one_layer(b: float, cover: float, ds: float, d: float, top: bool) -> int:
    clear_min = max(d, 30.0 if top else 25.0)
    avail = b - 2 * cover - 2 * ds
    n = int((avail + clear_min) // (d + clear_min))
    return max(n, 0)


def choose_bars(As_req: float, b: float, cover: float, ds: float, top: bool = False,
                d_min: int = 14) -> Optional[BarSet]:
    """Chọn số thanh/đường kính có diện tích ≥ As_req, ít dư nhất, ưu tiên 1 lớp."""
    best = None
    for d in BAR_DIAMETERS:
        if d < d_min:
            continue
        n1 = max_bars_one_layer(b, cover, ds, d, top)
        if n1 < 2:
            continue
        for layers in (1, 2):
            for n in range(2, n1 * layers + 1):
                if layers == 2 and n <= n1:
                    continue
                A = n * bar_area(d)
                if A + 1e-6 < As_req:
                    continue
                # tiêu chí: dư ít nhất, phạt 2 lớp và số thanh lẻ nhiều
                score = A + (0.08 * As_req + 60 if layers == 2 else 0) + 5 * n + 2 * d
                if best is None or score < best[0]:
                    best = (score, BarSet(n, d, layers))
                break
    return best[1] if best else None


def a_of(bars: Optional[BarSet], cover: float, ds: float) -> float:
    """Khoảng cách từ mép chịu kéo đến trọng tâm cốt thép (mm)."""
    if bars is None:
        return cover + ds + 10
    if bars.layers == 1:
        return cover + ds + bars.d / 2
    n1 = math.ceil(bars.n / 2)
    n2 = bars.n - n1
    y1 = cover + ds + bars.d / 2
    y2 = y1 + bars.d + 25
    return (n1 * y1 + n2 * y2) / bars.n


# ---------------------------------------------------------------- Uốn
@dataclass
class FlexureResult:
    M: float                  # kN·m (giá trị tuyệt đối)
    vi_tri: str
    b: float
    h: float
    h0: float = 0.0
    bf: float = 0.0           # bề rộng cánh chịu nén (0 = chữ nhật)
    hf: float = 0.0
    alpha_m: float = 0.0
    xi: float = 0.0
    As_req: float = 0.0
    Asc_req: float = 0.0
    bars: Optional[BarSet] = None
    Mu: float = 0.0
    mu: float = 0.0
    ok: bool = True
    can_cot_kep: bool = False
    ghi_chu: List[str] = field(default_factory=list)


def flexure(M_kNm: float, b: float, h: float, a: float, mat: Mat, bf: float = 0.0, hf: float = 0.0,
            a_c: float = 40.0) -> FlexureResult:
    M = abs(M_kNm) * 1e6
    h0 = h - a
    r = FlexureResult(M=abs(M_kNm), vi_tri="", b=b, h=h, h0=h0, bf=bf, hf=hf)
    Rb, Rs = mat.Rb, mat.Rs
    if M <= 0:
        r.As_req = mat.mu_min * b * h0
        r.ghi_chu.append("Mômen bằng 0 → đặt thép theo cấu tạo")
        return r

    b_calc = b
    M_ov = 0.0          # phần mômen do cánh nhô ra chịu
    As_ov = 0.0
    if bf > b and hf > 0:
        Mf = Rb * bf * hf * (h0 - 0.5 * hf)
        if M <= Mf:
            b_calc = bf
            r.ghi_chu.append(f"Trục trung hòa qua cánh (M ≤ Mf = {Mf/1e6:.1f} kN·m) → tính như chữ nhật bf = {bf:.0f} mm")
        else:
            M_ov = Rb * (bf - b) * hf * (h0 - 0.5 * hf)
            As_ov = Rb * (bf - b) * hf / Rs
            r.ghi_chu.append("Trục trung hòa qua sườn → tính tiết diện chữ T")

    Mr = M - M_ov
    am = Mr / (Rb * b_calc * h0 ** 2)
    r.alpha_m = am
    if am <= mat.alpha_R:
        xi = 1 - math.sqrt(1 - 2 * am)
        r.xi = xi
        r.As_req = Rb * b_calc * xi * h0 / Rs + As_ov
    else:
        r.can_cot_kep = True
        r.xi = mat.xi_R
        Asc = (Mr - mat.alpha_R * Rb * b_calc * h0 ** 2) / (mat.Rsc * (h0 - a_c))
        r.Asc_req = Asc
        r.As_req = (mat.xi_R * Rb * b_calc * h0 + mat.Rsc * Asc) / Rs + As_ov
        r.ghi_chu.append(f"αm = {am:.3f} > αR = {mat.alpha_R:.3f} → cần cốt kép hoặc tăng tiết diện")
    As_min = mat.mu_min * b * h0
    if r.As_req < As_min:
        r.ghi_chu.append(f"As tính < As,min = μmin·b·h0 = {As_min:.0f} mm² → lấy As,min")
        r.As_req = As_min
    return r


def moment_capacity(As: float, Asc: float, b: float, h0: float, a_c: float, mat: Mat,
                    bf: float = 0.0, hf: float = 0.0) -> float:
    """Khả năng chịu mômen Mu (kN·m) của tiết diện với thép thực tế."""
    Rb, Rs = mat.Rb, mat.Rs
    T = Rs * As - mat.Rsc * Asc
    if bf > b and hf > 0 and T > Rb * bf * hf:
        # chữ T, trục trung hòa qua sườn
        T2 = Rs * As - Rb * (bf - b) * hf - mat.Rsc * Asc
        x = T2 / (Rb * b)
        x = min(x, mat.xi_R * h0)
        Mu = Rb * b * x * (h0 - x / 2) + Rb * (bf - b) * hf * (h0 - hf / 2) + mat.Rsc * Asc * (h0 - a_c)
        return Mu / 1e6
    bc = bf if (bf > b and hf > 0) else b
    x = max(T, 0.0) / (Rb * bc)
    x = min(x, mat.xi_R * h0)
    Mu = Rb * bc * x * (h0 - x / 2) + mat.Rsc * Asc * (h0 - a_c)
    return Mu / 1e6


# ---------------------------------------------------------------- Cắt
@dataclass
class ShearResult:
    Q: float              # kN
    vi_tri: str
    h0: float
    Q_strut: float = 0.0  # φb1·Rb·b·h0 (kN)
    Qb_min: float = 0.0   # 0.5 Rbt b h0 (kN)
    qsw_req: float = 0.0  # N/mm
    d_dai: int = 6
    nhanh: int = 2
    s_goi: int = 150
    s_giua: int = 200
    ok: bool = True
    ghi_chu: List[str] = field(default_factory=list)

    def __str__(self):
        return f"Ø{self.d_dai}a{self.s_goi} ({self.nhanh} nhánh)"


def _round_down(v: float, step: int = 50) -> int:
    return int(v // step * step)


def shear(Q_kN: float, q1_kNm: float, b: float, h: float, h0: float, mat: Mat) -> ShearResult:
    Q = abs(Q_kN) * 1e3
    q1 = abs(q1_kNm)          # kN/m = N/mm
    r = ShearResult(Q=abs(Q_kN), vi_tri="", h0=h0)
    Rbt = mat.Rbt
    Qstrut = mat.phi_b1 * mat.Rb * b * h0
    r.Q_strut = Qstrut / 1e3
    r.Qb_min = 0.5 * Rbt * b * h0 / 1e3
    if Q > Qstrut:
        r.ok = False
        r.ghi_chu.append(f"Q = {Q/1e3:.1f} kN > φb1·Rb·b·h0 = {Qstrut/1e3:.1f} kN → không đủ khả năng chịu ứng suất nén "
                         "trên dải nghiêng, phải tăng tiết diện hoặc cấp bê tông")

    # qsw yêu cầu: max theo c ∈ [h0, 3h0]
    qsw_req = 0.0
    if Q > 0.5 * Rbt * b * h0:
        n = 60
        for i in range(n + 1):
            c = h0 + 2 * h0 * i / n
            Qb = mat.phi_b2 * Rbt * b * h0 ** 2 / c
            Qb = min(max(Qb, 0.5 * Rbt * b * h0), 2.5 * Rbt * b * h0)
            c0 = min(max(c, h0), 2 * h0)
            Qc = Q - q1 * c
            need = (Qc - Qb) / (mat.phi_sw * c0)
            qsw_req = max(qsw_req, need)
        if qsw_req > 0:
            qsw_req = max(qsw_req, 0.25 * Rbt * b)
            r.ghi_chu.append(f"Cần cốt đai chịu cắt: qsw ≥ {qsw_req:.1f} N/mm")
        else:
            r.ghi_chu.append("Bê tông đủ chịu cắt (Q ≤ Qb + q1·c) → đặt cốt đai theo cấu tạo")
    else:
        r.ghi_chu.append(f"Q ≤ 0.5·Rbt·b·h0 = {r.Qb_min:.1f} kN → đặt cốt đai theo cấu tạo")
    r.qsw_req = qsw_req

    legs = 2 if b < 400 else 4
    d_min = 8   # thực tế thi công: tối thiểu Ø8 cho dầm (TCVN 5574 cho phép Ø6 khi h ≤ 800)
    s_max_goi = min(0.5 * h0, 300.0)
    if Q > 0:
        s_max_goi = min(s_max_goi, Rbt * b * h0 ** 2 / Q)
    s_max_giua = min(0.75 * h0, 500.0)
    chosen = None
    for d in STIRRUP_DIAMETERS:
        if d < d_min:
            continue
        Asw = legs * bar_area(d)
        s_need = mat.Rsw * Asw / qsw_req if qsw_req > 0 else 1e9
        s = _round_down(min(s_need, s_max_goi), 50)
        if s >= 100:
            chosen = (d, s)
            break
    if chosen is None:
        d = STIRRUP_DIAMETERS[-1]
        Asw = legs * bar_area(d)
        s_need = mat.Rsw * Asw / qsw_req if qsw_req > 0 else 1e9
        s = max(_round_down(min(s_need, s_max_goi), 25), 50)
        chosen = (d, s)
        if s < 100:
            r.ok = False
            r.ghi_chu.append("Bước đai yêu cầu < 100 mm → nên tăng tiết diện")
    r.d_dai, r.s_goi = chosen
    r.nhanh = legs
    r.s_giua = max(_round_down(s_max_giua, 50), r.s_goi)
    return r


# ---------------------------------------------------------------- Trạng thái giới hạn II
@dataclass
class SectionSLS:
    Mcrc: float = 0.0         # kN·m
    D_short_total: float = 0.0  # kN·m²
    D_short_long: float = 0.0
    D_long_long: float = 0.0
    acrc_long: float = 0.0    # mm
    acrc_short: float = 0.0
    nut: bool = False


def _elastic_props(b, h, As, Asc, h0, a_c, alpha):
    A = b * h + alpha * (As + Asc)
    yc = (b * h * h / 2 + alpha * As * h0 + alpha * Asc * a_c) / A   # từ mép nén
    I = b * h ** 3 / 12 + b * h * (h / 2 - yc) ** 2 + alpha * As * (h0 - yc) ** 2 + alpha * Asc * (yc - a_c) ** 2
    return A, yc, I


def _cracked(b, h0, As, Asc, a_c, a_s2, a_s1):
    mu_s = As / (b * h0)
    mu_c = Asc / (b * h0)
    t = mu_s * a_s2 + mu_c * a_s1
    x = h0 * (math.sqrt(t * t + 2 * (mu_s * a_s2 + mu_c * a_s1 * a_c / h0)) - t)
    I = b * x ** 3 / 3 + a_s2 * As * (h0 - x) ** 2 + a_s1 * Asc * (x - a_c) ** 2
    return x, I


def sls_section(M_tot: float, M_long: float, b: float, h: float, h0: float, As: float, Asc: float,
                a_c: float, ds: float, mat: Mat) -> SectionSLS:
    """M_tot, M_long: mômen do tải tiêu chuẩn toàn phần / dài hạn (kN·m, giá trị tuyệt đối)."""
    r = SectionSLS()
    Es, Eb = mat.Es, mat.Eb
    _, yc, I_el = _elastic_props(b, h, As, Asc, h0, a_c, Es / Eb)
    yt = h - yc
    W = I_el / yt
    Mcrc = mat.Rbt_ser * 1.3 * W
    r.Mcrc = Mcrc / 1e6
    Mt, Ml = abs(M_tot) * 1e6, abs(M_long) * 1e6

    def D(M, long_term):
        if M <= Mcrc or As <= 0:
            Eb1 = Eb / (1 + mat.phi_cr) if long_term else 0.85 * Eb
            _, _, I = _elastic_props(b, h, As, Asc, h0, a_c, Es / Eb1)
            return Eb1 * I
        eps = mat.eps_red_long if long_term else mat.eps_red_short
        Ebred = mat.Rb_ser / eps
        psi = max(1 - 0.8 * Mcrc / M, 0.2)
        a1 = Es / Ebred
        a2 = (Es / psi) / Ebred
        _, I = _cracked(b, h0, As, Asc, a_c, a2, a1)
        return Ebred * I

    r.D_short_total = D(Mt, False) / 1e9      # N·mm² → kN·m²
    r.D_short_long = D(Ml, False) / 1e9
    r.D_long_long = D(Ml, True) / 1e9

    def acrc(M, phi1):
        if M <= Mcrc or As <= 0:
            return 0.0
        Ebred = mat.Rb_ser / mat.eps_red_short
        a1 = Es / Ebred
        x, I = _cracked(b, h0, As, Asc, a_c, a1, a1)
        sigma = M * (h0 - x) / I * a1
        sigma = min(sigma, mat.Rs_ser)
        psi = max(1 - 0.8 * Mcrc / M, 0.2)
        y_t = min(max(h - x, 2 * (h - h0)), 0.5 * h)
        Abt = b * y_t
        ls = 0.5 * Abt / As * ds
        ls = min(max(ls, 10 * ds, 100.0), 40 * ds, 400.0)
        return phi1 * 0.5 * 1.0 * psi * sigma / Es * ls

    r.nut = Mt > Mcrc
    r.acrc_long = acrc(Ml, 1.4)
    r.acrc_short = acrc(Mt, 1.0) - acrc(Ml, 1.0) + r.acrc_long
    return r


def deflection_limit(L: float, cantilever: bool, table) -> float:
    """Độ võng giới hạn (m). Với công-xôn lấy L = 2·Lcx."""
    Lc = 2 * L if cantilever else L
    pts = sorted(table)
    if Lc <= pts[0][0]:
        den = pts[0][1]
    elif Lc >= pts[-1][0]:
        den = pts[-1][1]
    else:
        den = pts[-1][1]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            if x1 <= Lc <= x2:
                den = y1 + (y2 - y1) * (Lc - x1) / (x2 - x1)
                break
    return Lc / den, den
