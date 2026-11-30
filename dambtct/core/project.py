"""Dự án (công trình): thông số chung + danh sách dầm (1 dòng / dầm) + danh sách cột (theo tầng)."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import List, Optional

from . import design as dz
from .column import ColumnFloor, ColumnInput, ColumnResult, column_quantities, run_column
from .datastore import Data
from .engine import BeamResult, run
from .model import BeamInput, PointLoad, Span
from .slab import SlabInput, SlabResult, design_slab


@dataclass
class Common:
    ten_cong_trinh: str = "Công trình mới"
    be_tong: str = "B25"
    thep_doc: str = "CB400-V"
    thep_dai: str = "CB240-T"
    gamma_b1: float = 0.9
    lop_bao_ve_dam: float = 25.0
    lop_bao_ve_cot: float = 25.0
    cot_rong: float = 0.22
    hs: float = 0.10
    co_san: bool = True
    cong_nang: str = "Căn hộ: phòng ngủ, phòng khách, bếp"
    g_hoan_thien: float = 1.2
    tinh_tiet_dien_T: bool = True
    loai_gach: str = "Gạch đặc"
    tuong_day: float = 0.22
    trat_tuong: bool = True
    cho_phep_cot_kep: bool = False
    # cột
    psi_cot: float = 0.7
    phi_L: float = 1.7
    gom_tang: int = 3
    so_tang: int = 5              # số tầng công trình (dùng sinh bảng cột)
    cao_tang: float = 3.4         # chiều cao tầng điển hình (m)
    cao_tang_1: float = 3.9       # chiều cao tầng 1 (m)
    he_so_tc: float = 1.15        # M tính toán / M tiêu chuẩn (kiểm tra nứt, võng)
    ty_le_dai_han: float = 0.7    # phần mômen tiêu chuẩn do tải dài hạn
    # sàn
    g_hoan_thien_san: float = 1.2  # kN/m² tiêu chuẩn: lớp hoàn thiện, trần
    lop_bao_ve_san: float = 15.0   # mm
    b_dam_san: float = 0.22        # m – bề rộng dầm đỡ sàn (trừ ván khuôn, thép)


@dataclass
class BeamRow:
    ten: str = "D1"
    loai: str = "chinh"          # chinh | phu
    nhip: str = "6"              # chiều dài nhịp (m): một số, vd 6 (vẫn đọc được 6+6, 3x6, c1.5+6 của file cũ)
    M_nhip: str = ""             # kN·m, mômen dương lớn nhất: 1 số (áp mọi nhịp) hoặc a;b;c theo từng nhịp
    M_goi: str = ""              # kN·m, mômen âm lớn nhất tại gối (nhập số dương), 1 số hoặc a;b;c theo từng gối
    Q: str = ""                  # kN, lực cắt lớn nhất: 1 số hoặc a;b;c theo từng nhịp
    b: float = 0.0               # mm, 0 = tự động
    h: float = 0.0
    so_luong: int = 1
    ghi_chu: str = ""


@dataclass
class ColumnRow:
    ten: str = "C1"
    tang: str = "1"
    H: float = 3.6
    N: float = 1000.0
    Mx: float = 0.0
    My: float = 0.0
    b: float = 0.0
    h: float = 0.0
    so_luong: int = 1


@dataclass
class SlabRow:
    ten: str = "S1"
    L1: float = 4.0              # m (công-xôn: chiều vươn)
    L2: float = 5.0              # m (công-xôn: chiều dài mép ngàm)
    loai: str = "auto"           # auto | cx
    ngam_dai: int = 2            # số cạnh dài ngàm (liền ô sàn khác): 0, 1, 2
    ngam_ngan: int = 2           # số cạnh ngắn ngàm: 0, 1, 2
    p_tc: float = 1.5            # hoạt tải tiêu chuẩn kN/m²
    g_them: float = 0.0          # tĩnh tải thêm tiêu chuẩn kN/m²
    hs: float = 0.0              # mm, 0 = tự chọn
    so_luong: int = 1
    ghi_chu: str = ""


@dataclass
class Project:
    common: Common = field(default_factory=Common)
    beams: List[BeamRow] = field(default_factory=list)
    columns: List[ColumnRow] = field(default_factory=list)
    slabs: List[SlabRow] = field(default_factory=list)

    def to_dict(self):
        return {"loai_file": "DamBTCT_project", "phien_ban": 4, "common": asdict(self.common),
                "beams": [asdict(b) for b in self.beams], "columns": [asdict(c) for c in self.columns],
                "slabs": [asdict(x) for x in self.slabs]}

    @staticmethod
    def from_dict(d: dict) -> "Project":
        if d.get("loai_file") != "DamBTCT_project":
            # file dầm đơn của phiên bản cũ → chạy bằng mô hình tải cũ rồi lấy nội lực làm số liệu nhập
            bi = BeamInput.from_dict(d)
            c = Common(be_tong=bi.be_tong, thep_doc=bi.thep_doc, thep_dai=bi.thep_dai, gamma_b1=bi.gamma_b1,
                       lop_bao_ve_dam=bi.lop_bao_ve, cot_rong=bi.cot_rong, hs=bi.hs, co_san=bi.co_san)
            return Project(c, [_row_from_old_input(bi)], [])
        c = Common(**{k: v for k, v in d.get("common", {}).items() if k in Common.__dataclass_fields__})
        beams = []
        for bd in d.get("beams", []):
            if "B_trai" in bd or "tuong_cao" in bd or "tai_tap_trung" in bd:     # dự án v0.3: dầm khai báo tải
                if not (bd.get("M_nhip") or bd.get("M_goi") or bd.get("Q")):
                    try:
                        beams.append(_row_from_old_dict(bd, c))
                        continue
                    except Exception as e:  # noqa: BLE001
                        bd = dict(bd, ghi_chu=f"Không chuyển được dữ liệu cũ ({e}) – hãy nhập M, Q")
            beams.append(BeamRow(**{k: v for k, v in bd.items() if k in BeamRow.__dataclass_fields__}))
        cols = [ColumnRow(**{k: v for k, v in x.items() if k in ColumnRow.__dataclass_fields__})
                for x in d.get("columns", [])]
        slabs = [SlabRow(**{k: v for k, v in x.items() if k in SlabRow.__dataclass_fields__})
                 for x in d.get("slabs", [])]
        return Project(c, beams, cols, slabs)


def _fmt_list(vals):
    return ";".join(f"{v:.1f}".rstrip("0").rstrip(".") for v in vals)


def _row_from_old_input(bi: BeamInput, ten=None, so_luong=None) -> BeamRow:
    """Chạy mô hình tải cũ, lấy M nhịp, M gối, Q làm số liệu nhập mới."""
    from .engine import run as _run
    r = _run(bi)
    cl, cr = bi.cx_trai.L, bi.cx_phai.L
    parts = ([f"c{cl:g}"] if cl > 0 else []) + [f"{s.L:g}" for s in bi.spans] + ([f"c{cr:g}"] if cr > 0 else [])
    mn = [abs(sd.nhip_sec.M) if sd.nhip_sec else 0.0 for sd in r.segments if sd.kieu == "nhip"]
    sup = {round(sp_.x, 3): abs(sp_.M) for sp_ in r.supports}
    last = r.segments[-1]
    nodes = [round(sd.x0, 3) for sd in r.segments] + [round(last.x0 + last.L, 3)]
    active = nodes[(1 if cl > 0 else 0): len(nodes) - (1 if cr > 0 else 0)]
    qs = [max([sr.Q for sr in (sd.shear_trai, sd.shear_phai) if sr] or [0.0]) for sd in r.segments]
    return BeamRow(ten=ten or bi.ten, loai=bi.loai_dam, nhip="+".join(parts), M_nhip=_fmt_list(mn),
                   M_goi=_fmt_list([sup.get(x, 0.0) for x in active]), Q=_fmt_list(qs),
                   so_luong=so_luong or bi.so_dam_giong_nhau,
                   b=0 if bi.tu_dong_tiet_dien else bi.b, h=0 if bi.tu_dong_tiet_dien else bi.h)


def _row_from_old_dict(bd: dict, c: "Common") -> BeamRow:
    cl, spans, cr = parse_spans(bd.get("nhip", "6"))
    Bl, Br, tc = bd.get("B_trai", 0.0), bd.get("B_phai", 0.0), bd.get("tuong_cao", 0.0)

    def sp(L):
        return Span(L=L, B_trai=Bl, B_phai=Br, tuong_cao=tc, tuong_day=c.tuong_day,
                    g_them=bd.get("g_them", 0.0), p_them=bd.get("p_them", 0.0))
    bi = BeamInput(ten=bd.get("ten", "D"), loai_dam=bd.get("loai", "chinh"), spans=[sp(L) for L in spans],
                   cx_trai=sp(cl) if cl else Span(L=0.0), cx_phai=sp(cr) if cr else Span(L=0.0),
                   goi_trai=bd.get("goi", "khop"), goi_phai=bd.get("goi", "khop"),
                   point_loads=parse_points(bd.get("tai_tap_trung", "")), co_san=c.co_san, hs=c.hs,
                   cong_nang=c.cong_nang, g_hoan_thien=c.g_hoan_thien, be_tong=c.be_tong,
                   thep_doc=c.thep_doc, thep_dai=c.thep_dai, gamma_b1=c.gamma_b1, lop_bao_ve=c.lop_bao_ve_dam,
                   tu_dong_tiet_dien=not (bd.get("b", 0) > 0 and bd.get("h", 0) > 0),
                   b=bd.get("b", 220) or 220, h=bd.get("h", 450) or 450,
                   so_dam_giong_nhau=int(bd.get("so_luong", 1) or 1))
    row = _row_from_old_input(bi, bd.get("ten"), int(bd.get("so_luong", 1) or 1))
    row.ghi_chu = bd.get("ghi_chu", "")
    return row


# ------------------------------------------------------------------ phân tích cú pháp
def _num(t: str) -> float:
    return float(t.strip().replace(",", "."))


def parse_spans(text: str):
    """'c1.5+6+3x5.4+c2' → (cx_trai, [nhịp], cx_phai)."""
    t = (text or "").strip().lower().replace(" ", "").replace(";", "+")
    if not t:
        raise ValueError("Chưa nhập nhịp")
    toks = [x for x in t.split("+") if x]
    cl = cr = 0.0
    spans = []
    for i, tok in enumerate(toks):
        if tok.startswith("c"):
            v = _num(tok[1:])
            if i == 0 and not spans:
                cl = v
            elif i == len(toks) - 1:
                cr = v
            else:
                raise ValueError(f"Công-xôn '{tok}' chỉ được ở đầu hoặc cuối dãy nhịp")
            continue
        m = re.fullmatch(r"(\d+)[x\*](.+)", tok)
        if m:
            spans += [_num(m.group(2))] * int(m.group(1))
        else:
            spans.append(_num(tok))
    if not spans:
        raise ValueError("Cần ít nhất một nhịp (không tính công-xôn)")
    if any(v <= 0 for v in spans + [cl if cl else 1, cr if cr else 1]):
        raise ValueError("Chiều dài nhịp phải > 0")
    return cl, spans, cr


def parse_points(text: str) -> List[PointLoad]:
    """Chỉ dùng để đọc file dự án phiên bản cũ (tải tập trung 'nhịp:a:G:P; ...')."""
    out = []
    for part in re.split(r"[;\n]", text or ""):
        part = part.strip()
        if not part:
            continue
        vals = [_num(v) for v in re.split(r"[:/]", part)]
        vals += [0.0] * (4 - len(vals))
        out.append(PointLoad(nhip=int(vals[0]), a=vals[1], G=vals[2], P=vals[3]))
    return out


def parse_list(text: str, n: int, name: str, default_all: bool = True) -> List[float]:
    """'a;b;c' → danh sách n giá trị; một số duy nhất → áp cho mọi phần tử."""
    t = (text or "").strip().replace(",", ".")
    if not t:
        raise ValueError(f"Chưa nhập {name}")
    vals = [_num(x) for x in re.split(r"[;\s/]+", t) if x.strip()]
    if len(vals) == 1:
        return vals * n
    if len(vals) != n:
        raise ValueError(f"{name}: cần 1 giá trị (áp cho tất cả) hoặc đúng {n} giá trị cách nhau bằng dấu ; "
                         f"(đang có {len(vals)})")
    return vals


def beam_input(row: BeamRow, c: Common) -> BeamInput:
    cl, spans, cr = parse_spans(row.nhip)
    nsp = len(spans)
    nseg = nsp + (1 if cl else 0) + (1 if cr else 0)
    # M nhịp: theo từng nhịp (công-xôn không có M nhịp)
    mn_sp = parse_list(row.M_nhip, nsp, "M nhịp")
    # M gối: 1 số → áp cho mọi gối trung gian và gối chân công-xôn; đầu dầm tự do/khớp = 0
    nodes = nseg + 1
    free_ends = []                       # nút không nhận M (đầu tự do của công-xôn)
    if cl:
        free_ends.append(0)
    if cr:
        free_ends.append(nodes - 1)
    active = [j for j in range(nodes) if j not in free_ends]
    txt = (row.M_goi or "").strip()
    if not txt:
        raise ValueError("Chưa nhập M gối (nhập 0 nếu gối không có mômen âm)")
    vals = [abs(_num(x)) for x in re.split(r"[;\s/]+", txt.replace(",", ".")) if x.strip()]
    mg = [0.0] * nodes
    if len(vals) == 1:
        # dầm 1 nhịp: số duy nhất là mômen âm ở cả hai đầu (nhập 0 nếu gối khớp)
        inner = active if nseg == 1 else [j for j in active if 0 < j < nodes - 1]
        for j in inner:
            mg[j] = vals[0]
    elif len(vals) == len(active):
        for j, v in zip(active, vals):
            mg[j] = v
    else:
        raise ValueError(f"M gối: nhập 1 giá trị (áp cho các gối giữa) hoặc đúng {len(active)} giá trị "
                         f"(mỗi gối một giá trị, kể cả hai đầu) cách nhau bằng dấu ; – đang có {len(vals)}")
    # Q: 1 số (mọi đoạn) | n_nhịp số (công-xôn lấy bằng nhịp kề) | đủ số đoạn
    qt = (row.Q or "").strip().replace(",", ".")
    if not qt:
        raise ValueError("Chưa nhập lực cắt Q")
    qv = [abs(_num(x)) for x in re.split(r"[;\s/]+", qt) if x.strip()]
    if len(qv) == 1:
        qs = qv * nseg
    elif len(qv) == nseg:
        qs = qv
    elif len(qv) == nsp:
        qs = ([qv[0]] if cl else []) + qv + ([qv[-1]] if cr else [])
    else:
        raise ValueError(f"Q: nhập 1 giá trị hoặc {nsp} giá trị (mỗi nhịp) cách nhau bằng dấu ; – đang có {len(qv)}")
    m_seg = ([0.0] if cl else []) + [abs(v) for v in mn_sp] + ([0.0] if cr else [])
    goi_t = "ngam" if (not cl and mg[0] > 0) else "khop"
    goi_p = "ngam" if (not cr and mg[-1] > 0) else "khop"
    auto = not (row.b > 0 and row.h > 0)
    return BeamInput(
        ten=row.ten, loai_dam=row.loai, spans=[Span(L=L) for L in spans],
        cx_trai=Span(L=cl) if cl else Span(L=0.0), cx_phai=Span(L=cr) if cr else Span(L=0.0),
        goi_trai=goi_t, goi_phai=goi_p, co_san=c.co_san, hs=c.hs, tinh_tiet_dien_T=False,
        be_tong=c.be_tong, thep_doc=c.thep_doc, thep_dai=c.thep_dai, gamma_b1=c.gamma_b1,
        lop_bao_ve=c.lop_bao_ve_dam, cot_rong=c.cot_rong, tu_dong_tiet_dien=auto,
        b=row.b if not auto else 220, h=row.h if not auto else 450, cho_phep_cot_kep=c.cho_phep_cot_kep,
        so_dam_giong_nhau=max(int(row.so_luong), 1), he_so_tc=c.he_so_tc, ty_le_dai_han=c.ty_le_dai_han,
        noi_luc={"M_nhip": m_seg, "M_goi": mg, "Q": qs})


def column_inputs(rows: List[ColumnRow]) -> List[ColumnInput]:
    out = {}
    order = []
    for r in rows:
        name = (r.ten or "C").strip()
        if name not in out:
            out[name] = ColumnInput(name, [], max(int(r.so_luong), 1))
            order.append(name)
        out[name].floors.append(ColumnFloor(str(r.tang), r.H, r.N, r.Mx, r.My, r.b, r.h))
        out[name].so_luong = max(out[name].so_luong, int(r.so_luong))
    return [out[n] for n in order]


# ------------------------------------------------------------------ chạy toàn bộ
@dataclass
class MemberError:
    loai: str
    ten: str
    loi: str


@dataclass
class ProjectResult:
    project: Project
    beams: List[BeamResult]
    columns: List[ColumnResult]
    errors: List[MemberError]
    mat: Optional[dz.Mat] = None
    slabs: List[SlabResult] = field(default_factory=list)

    @property
    def V_san(self):
        return sum(r.V_be_tong for r in self.slabs)

    @property
    def S_san(self):
        return sum(r.S_van_khuon for r in self.slabs)

    def steel_slab_kg(self):
        g = {"d≤10": 0.0, "d≤18": 0.0, "d>18": 0.0}
        for r in self.slabs:
            for d, v in r.steel_kg.items():
                g["d≤10" if d <= 10 else ("d≤18" if d <= 18 else "d>18")] += v
        return g

    @property
    def V_dam(self):
        return sum(r.V_be_tong for r in self.beams)

    @property
    def V_cot(self):
        return sum(r.V_be_tong for r in self.columns)

    def steel_beam_kg(self):
        g = {"d≤10": 0.0, "d≤18": 0.0, "d>18": 0.0}
        for r in self.beams:
            for k, v in r.steel_by_group().items():
                g[k] += v
        return g

    def steel_col_kg(self):
        g = {"d≤10": 0.0, "d≤18": 0.0, "d>18": 0.0}
        for r in self.columns:
            for d, v in r.steel_kg.items():
                g["d≤10" if d <= 10 else ("d≤18" if d <= 18 else "d>18")] += v
        return g

    @property
    def S_dam(self):
        return sum(r.S_van_khuon for r in self.beams)

    @property
    def S_cot(self):
        return sum(r.S_van_khuon for r in self.columns)


def run_project(p: Project, data: Optional[Data] = None) -> ProjectResult:
    data = data or Data()
    c = p.common
    errs = []
    mat = dz.make_mat(data.tcvn5574, c.be_tong, c.thep_doc, c.thep_dai, c.gamma_b1)
    beams, cols = [], []
    for row in p.beams:
        try:
            beams.append(run(beam_input(row, c), data))
        except Exception as e:  # noqa: BLE001
            errs.append(MemberError("Dầm", row.ten, str(e)))
    for ci in column_inputs(p.columns):
        try:
            r = run_column(ci, mat, c.lop_bao_ve_cot, c.psi_cot, c.phi_L, max(int(c.gom_tang), 1))
            column_quantities(r, mat, c.lop_bao_ve_cot, c.hs if c.co_san else 0.0)
            cols.append(r)
        except Exception as e:  # noqa: BLE001
            errs.append(MemberError("Cột", ci.ten, str(e)))
    slabs = []
    for row in p.slabs:
        try:
            loai = "cx" if str(row.loai).strip().lower().startswith("c") else "auto"
            si = SlabInput(row.ten, float(row.L1), float(row.L2), loai, int(row.ngam_dai), int(row.ngam_ngan),
                           float(row.p_tc), float(row.g_them), float(row.hs), max(int(row.so_luong), 1))
            slabs.append(design_slab(si, mat, data.tcvn2737, data.tcvn5574["vong_gioi_han"], c.g_hoan_thien_san,
                                     c.lop_bao_ve_san, c.b_dam_san,
                                     (data.tcvn5574["nut_gioi_han_dai_han_mm"],
                                      data.tcvn5574["nut_gioi_han_ngan_han_mm"])))
        except Exception as e:  # noqa: BLE001
            errs.append(MemberError("Sàn", row.ten, str(e)))
    res = ProjectResult(p, beams, cols, errs, mat, slabs)
    return res


def make_column_rows(ten: str, c: Common, N=0.0, Mx=0.0, My=0.0, b=0.0, h=0.0, so_luong=1,
                     N_tang=None) -> List[ColumnRow]:
    """Sinh các dòng tầng cho một cột theo số tầng và chiều cao tầng trong Thông số chung."""
    rows = []
    n = max(int(c.so_tang), 1)
    for i in range(n):
        H = c.cao_tang_1 if (i == 0 and c.cao_tang_1 > 0) else c.cao_tang
        Ni = N_tang[i] if N_tang else N
        rows.append(ColumnRow(ten, str(i + 1), H, Ni, Mx, My, b, h, so_luong))
    return rows


def sample_project() -> Project:
    p = Project()
    p.common.ten_cong_trinh = "Nhà phố 5 tầng (ví dụ)"
    p.common.so_tang, p.common.cao_tang, p.common.cao_tang_1 = 5, 3.4, 4.2
    p.beams = [
        BeamRow("D1", "chinh", "6", "110", "0", "75", so_luong=8),
        BeamRow("D2", "chinh", "4.5", "60", "0", "50", so_luong=6),
        BeamRow("D3", "phu", "3.6", "25", "0", "30", so_luong=10),
        BeamRow("D4", "chinh", "5", "70", "90", "95", so_luong=4),
    ]
    p.slabs = [
        SlabRow("S1", 4.0, 5.0, "auto", 2, 2, 1.5, so_luong=8),
        SlabRow("S2", 3.6, 4.5, "auto", 1, 1, 1.5, so_luong=8),
        SlabRow("S3", 2.0, 4.5, "auto", 1, 0, 1.5, 1.5, so_luong=4, ghi_chu="WC, có tường ngăn"),
        SlabRow("BC", 1.2, 4.0, "cx", 0, 0, 2.0, so_luong=4, ghi_chu="ban công"),
    ]
    p.columns = []
    for name, base, sl in (("C1", 1800, 6), ("C2", 1200, 8)):
        rows = make_column_rows(name, p.common, 0, 40, 25, 0, 0, sl,
                                N_tang=[base * (5 - i) / 5 for i in range(5)])
        for i, r in enumerate(rows):
            r.Mx = 40 + 5 * i
        p.columns += rows
    return p
