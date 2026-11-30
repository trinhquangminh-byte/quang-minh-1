"""Mô hình dữ liệu đầu vào của một dầm."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import List, Optional


@dataclass
class Span:
    L: float = 6.0                 # chiều dài nhịp tính toán (m), tim - tim gối
    # --- Tải từ sàn (cách B: tự quy đổi) ---
    B_trai: float = 0.0            # bề rộng ô sàn bên trái dầm, đo vuông góc dầm (m); 0 = không có
    B_phai: float = 0.0            # bề rộng ô sàn bên phải dầm (m)
    # --- Tường xây trên dầm ---
    tuong_cao: float = 0.0         # chiều cao tường (m)
    tuong_day: float = 0.22        # chiều dày tường (m)
    he_so_lo_cua: float = 1.0      # 1.0 = tường đặc; 0.7 = trừ 30% lỗ cửa...
    # --- Tải phân bố nhập trực tiếp (cách A), giá trị TIÊU CHUẨN ---
    g_them: float = 0.0            # tĩnh tải tiêu chuẩn thêm (kN/m)
    p_them: float = 0.0            # hoạt tải tiêu chuẩn thêm (kN/m)


@dataclass
class PointLoad:
    nhip: int = 1                  # số thứ tự nhịp (1..n); 0 = công-xôn trái; n+1 = công-xôn phải
    a: float = 3.0                 # khoảng cách từ đầu trái nhịp (m)
    G: float = 0.0                 # tĩnh tải tập trung tiêu chuẩn (kN)
    P: float = 0.0                 # hoạt tải tập trung tiêu chuẩn (kN)


@dataclass
class BeamInput:
    ten: str = "Dầm D1"
    loai_dam: str = "chinh"        # chinh | phu
    spans: List[Span] = field(default_factory=lambda: [Span()])
    # Công-xôn: dùng chung cấu trúc Span (L = 0 nghĩa là không có)
    cx_trai: Span = field(default_factory=lambda: Span(L=0.0, B_trai=0.0, B_phai=0.0))
    cx_phai: Span = field(default_factory=lambda: Span(L=0.0, B_trai=0.0, B_phai=0.0))
    goi_trai: str = "khop"         # khop | ngam (bỏ qua nếu có công-xôn)
    goi_phai: str = "khop"
    point_loads: List[PointLoad] = field(default_factory=list)

    # Sàn
    co_san: bool = True
    hs: float = 0.10               # chiều dày sàn (m)
    cong_nang: str = "Căn hộ: phòng ngủ, phòng khách, bếp"
    g_hoan_thien: float = 1.2      # tĩnh tải lớp hoàn thiện sàn tiêu chuẩn (kPa)
    tinh_tiet_dien_T: bool = True

    # Tường
    loai_gach: str = "Gạch đặc"
    trat_tuong: bool = True

    # Vật liệu
    be_tong: str = "B25"
    thep_doc: str = "CB400-V"
    thep_dai: str = "CB240-T"
    gamma_b1: float = 0.9
    lop_bao_ve: float = 25.0       # mm
    cot_rong: float = 0.22         # bề rộng cột / gối theo phương dầm (m), dùng tính chiều dài thông thủy

    # Tiết diện
    tu_dong_tiet_dien: bool = True
    b: float = 220.0               # mm
    h: float = 450.0               # mm
    cho_phep_cot_kep: bool = False

    # Số lượng dầm giống nhau
    so_dam_giong_nhau: int = 1

    # Chế độ nhập nội lực trực tiếp (không tính tải): {"M_nhip": [...], "M_goi": [...], "Q": [...]}
    #   M_nhip: mômen dương lớn nhất từng đoạn (đoạn công-xôn = 0), kN·m
    #   M_goi : độ lớn mômen âm tại từng nút gối (len = số đoạn + 1), kN·m
    #   Q     : lực cắt lớn nhất từng đoạn, kN
    noi_luc: Optional[dict] = None
    he_so_tc: float = 1.15         # M tính toán / M tiêu chuẩn (dùng cho nứt, võng)
    ty_le_dai_han: float = 0.7     # phần mômen tiêu chuẩn do tải dài hạn

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "BeamInput":
        d = dict(d)
        spans = [Span(**s) for s in d.pop("spans", [])] or [Span()]
        pls = [PointLoad(**p) for p in d.pop("point_loads", [])]
        for k in ("cx_trai", "cx_phai"):
            v = d.get(k)
            if isinstance(v, dict):
                d[k] = Span(**v)
            elif isinstance(v, (int, float)):
                d[k] = Span(L=float(v))
        known = {k: v for k, v in d.items() if k in BeamInput.__dataclass_fields__}
        return BeamInput(spans=spans, point_loads=pls, **known)

    # ---- tiện ích ----
    def segments(self):
        """Danh sách đoạn theo thứ tự trái → phải: (kiểu, chiều dài, Span)."""
        seg = []
        if self.cx_trai.L > 0:
            seg.append(("cx_trai", self.cx_trai.L, self.cx_trai))
        for s in self.spans:
            seg.append(("nhip", s.L, s))
        if self.cx_phai.L > 0:
            seg.append(("cx_phai", self.cx_phai.L, self.cx_phai))
        return seg
