"""Kiểm thử lõi tính toán bằng các ví dụ tính tay. Chạy: python -m pytest tests  (hoặc python tests/test_core.py)"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dambtct.core import design as dz
from dambtct.core.datastore import Data
from dambtct.core.engine import run
from dambtct.core.loads import equivalent_slab_factor
from dambtct.core.model import BeamInput, PointLoad, Span
from dambtct.core.solver import BeamSolver, LoadCase, Structure


def close(a, b, tol=0.01):
    assert abs(a - b) <= tol * max(abs(b), 1e-9), f"{a} != {b}"


def test_simple_beam():
    r = BeamSolver(Structure([6], ["pin", "pin"])).solve([LoadCase([10])])[0]
    close(r.M.max(), 10 * 36 / 8)
    close(r.V.max(), 30)
    close(r.w.max(), 5 * 10 * 6 ** 4 / 384)


def test_two_span():
    r = BeamSolver(Structure([6, 6], ["pin"] * 3)).solve([LoadCase([10, 10])])[0]
    close(r.M.min(), -45)
    close(r.reactions[1], 75)


def test_fixed_and_cantilever():
    r = BeamSolver(Structure([6], ["fixed", "fixed"])).solve([LoadCase([10])])[0]
    close(r.M.min(), -30)
    close(r.M.max(), 15)
    r = BeamSolver(Structure([2, 6], ["free", "pin", "pin"])).solve([LoadCase([10, 0], [(0, 0.0, 5)])])[0]
    close(r.M.min(), -(10 * 4 / 2 + 5 * 2))


def test_slab_factor():
    close(equivalent_slab_factor(6, 3.6), (1 - 2 * 0.3 ** 2 + 0.3 ** 3) * 1.8)
    close(equivalent_slab_factor(3, 6), 5 / 8 * 1.5)


def test_flexure_hand_calc():
    d = Data()
    mat = dz.make_mat(d.tcvn5574, "B25", "CB400-V", "CB240-T", 1.0)
    close(mat.xi_R, 0.8 / 1.5)
    f = dz.flexure(150, 250, 500, 40, mat)
    am = 150e6 / (14.5 * 250 * 460 ** 2)
    xi = 1 - math.sqrt(1 - 2 * am)
    close(f.alpha_m, am)
    close(f.As_req, 14.5 * 250 * xi * 460 / 350)


def test_engine_runs():
    inp = BeamInput(spans=[Span(L=6, B_trai=3.6, B_phai=3.6, tuong_cao=3), Span(L=6, B_trai=3.6, B_phai=3.6)],
                    cx_phai=Span(L=1.5, B_trai=1.2), point_loads=[PointLoad(nhip=1, a=3, G=10, P=5)])
    r = run(inp)
    assert r.ok
    assert r.V_be_tong > 0 and r.S_van_khuon > 0 and r.steel
    for s in r.supports + [x.nhip_sec for x in r.segments if x.nhip_sec]:
        assert s.Mu >= abs(s.M) - 1e-6




def test_anchorage():
    from dambtct.core.detailing import anchorage
    d = Data()
    mat = dz.make_mat(d.tcvn5574, "B25", "CB400-V", "CB240-T", 1.0)
    lan, ll, L0 = anchorage(20, mat)
    close(L0, 350 * 20 / (4 * 2.5 * 1.05))
    assert lan >= L0 and ll >= 1.2 * L0 - 1


def test_detailing_many_cases():
    import itertools
    from dambtct.report.drawing import make_rebar_figure, shape_png
    cases = []
    for spans, cl, cr, gl, gr in itertools.product(
            [[4.0], [6.0, 7.5], [5.0, 5.0, 5.0, 9.0]], [0, 1.5], [0, 2.0], ["khop", "ngam"], ["khop", "ngam"]):
        cases.append(BeamInput(spans=[Span(L=L, B_trai=3.5, B_phai=3.0, tuong_cao=3.2) for L in spans],
                               cx_trai=Span(L=cl, B_trai=1.2), cx_phai=Span(L=cr, B_trai=1.2), goi_trai=gl,
                               goi_phai=gr))
    cases.append(BeamInput(tu_dong_tiet_dien=False, b=450, h=900, spans=[Span(L=12, B_trai=6, B_phai=6,
                                                                                  p_them=20)]))
    for inp in cases:
        r = run(inp)
        det = r.detail
        assert det.marks and all(m.dai_1_mm > 0 and m.so_luong > 0 for m in det.marks)
        # tổng thép trên tại gối ≥ As yêu cầu
        for s in r.supports:
            if abs(s.M) > 1e-6:
                top = sum(m.so_luong * dz.bar_area(m.d) for m in det.marks
                          if m.loai == "doc" and m.lop.startswith("tren") and m.x0 - 1e-6 <= s.x <= m.x1 + 1e-6)
                assert top + 1 >= s.flex.As_req, (s.ten, top, s.flex.As_req)
        assert sum(x.kg for x in r.steel) > 0
    make_rebar_figure(r)
    for m in det.marks:
        shape_png(m)


def test_column_hand_calc():
    from dambtct.core.column import _capacity_ok, _symmetric_As
    d = Data()
    mat = dz.make_mat(d.tcvn5574, "B25", "CB400-V", "CB240-T", 1.0)
    # lệch tâm lớn: b=300, h=500, a=40, N=500 kN, e0=200 mm
    As, th = _symmetric_As(500e3, 200, 300, 500, 40, mat)
    x = 500e3 / (14.5 * 300)
    e = 200 + (460 - 40) / 2
    close(As, (500e3 * e - 14.5 * 300 * x * (460 - x / 2)) / (350 * 420))
    assert th == "Lệch tâm lớn"
    # lệch tâm bé: thép tính theo công thức phải xấp xỉ đủ theo phương trình cân bằng
    As, th = _symmetric_As(2500e3, 60, 400, 400, 40, mat)
    assert th == "Lệch tâm bé" and As > 0
    ok, ratio = _capacity_ok(2500e3, 60, 400, 400, 40, As, mat)
    assert 0.9 < ratio < 1.1, ratio


def test_direct_forces_beam():
    from dambtct.core.project import BeamRow, Common, beam_input
    c = Common()
    r = run(beam_input(BeamRow("T", "chinh", "6+6", "90", "150", "130"), c))
    assert r.ok
    sup = [s for s in r.supports if abs(s.M) > 1]
    assert len(sup) == 1 and abs(abs(sup[0].M) - 150) < 1e-6 and sup[0].Mu >= 150
    assert all(abs(sd.nhip_sec.M - 90) < 1e-6 for sd in r.segments)
    assert all(abs(sd.shear_max.Q - 130) < 1e-6 for sd in r.segments)
    # dầm 1 nhịp, chỉ nhập số: M gối áp cho hai đầu
    r = run(beam_input(BeamRow("T1", "chinh", "6", "70", "90", "95"), c))
    assert r.ok and len([s for s in r.supports if abs(s.M) > 1]) == 2
    r = run(beam_input(BeamRow("T0", "chinh", "6", "110", "0", "75"), c))
    assert r.ok and all(abs(s.M) < 1e-6 for s in r.supports)
    # công-xôn + nhập riêng từng nhịp
    r = run(beam_input(BeamRow("T2", "chinh", "4.5+6+c1.2", "50;85", "0;120;40", "75;110"), c))
    assert r.ok and len(r.segments) == 3
    # nhập sai số lượng phải báo lỗi rõ ràng
    try:
        beam_input(BeamRow("T3", "chinh", "6+6", "90;80;70", "150", "130"), c)
        assert False
    except ValueError as e:
        assert "M nhịp" in str(e)


def test_columns_by_storey():
    from dambtct.core.project import Common, make_column_rows
    c = Common(so_tang=4, cao_tang=3.3, cao_tang_1=4.0)
    rows = make_column_rows("C1", c, 500, 20, 10)
    assert [r.tang for r in rows] == ["1", "2", "3", "4"] and rows[0].H == 4.0 and rows[3].H == 3.3


def test_plate_vs_timoshenko():
    from dambtct.core.slab import plate_coeffs
    # Timoshenko & Woinowsky-Krieger, ν = 0,3
    c = plate_coeffs(1.0, False, False, False, False, nu=0.3)
    close(c["w"], 0.00406, 0.02)
    close(c["mx"], 0.0479, 0.02)
    c = plate_coeffs(1.0, True, True, True, True, nu=0.3)
    close(c["w"], 0.00126, 0.03)
    close(c["mx"], 0.0231, 0.02)
    close(c["mx_e"], 0.0513, 0.02)
    c = plate_coeffs(2.0, False, False, False, False, nu=0.3)
    close(c["mx"], 0.1017, 0.02)
    close(c["my"], 0.0464, 0.02)


def test_slabs():
    from dambtct.core.slab import SlabInput, design_slab
    d = Data()
    mat = dz.make_mat(d.tcvn5574, "B25", "CB400-V", "CB240-T", 1.0)
    for inp, kieu in ((SlabInput("S1", 4.0, 5.0), "Bản kê 4 cạnh"), (SlabInput("S3", 2.0, 6.0), "Bản dầm"),
                      (SlabInput("BC", 1.2, 4.0, loai="cx", p_tc=2.0), "Công-xôn"),
                      (SlabInput("S4", 7.5, 8.0, p_tc=3.0, g_them=2.0), "Bản kê 4 cạnh")):
        r = design_slab(inp, mat, d.tcvn2737, d.tcvn5574["vong_gioi_han"])
        assert r.kieu == kieu and r.ok, (inp.ten, r.warnings)
        assert all(s.As >= s.As_req - 1 and s.Mu >= s.M - 1e-6 for s in r.sections)
        assert r.f <= r.f_lim and r.V_be_tong > 0 and sum(r.steel_kg.values()) > 0
    # bản dầm 2 đầu khớp: M = qL²/8
    r = design_slab(SlabInput("X", 2.0, 6.0, ngam_dai=0, ngam_ngan=0, hs=100), mat, d.tcvn2737,
                    d.tcvn5574["vong_gioi_han"])
    close(r.sections[0].M, r.q_tt * 4 / 8)


def test_project_runs():
    from dambtct.core.project import Project, parse_spans, run_project, sample_project
    assert parse_spans("c1.5+3x6+c2") == (1.5, [6.0, 6.0, 6.0], 2.0)
    p = sample_project()
    r = run_project(p)
    assert not r.errors and r.beams and r.columns and r.slabs and all(x.ok for x in r.slabs)
    assert all(c.ok for c in r.columns)
    assert r.V_dam > 0 and r.V_cot > 0 and r.S_dam > 0
    p2 = Project.from_dict(p.to_dict())
    assert len(p2.beams) == len(p.beams) and len(p2.columns) == len(p.columns)


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v()
            print("OK", k)
