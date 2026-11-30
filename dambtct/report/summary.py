"""Tạo nội dung thuyết minh dạng bảng (dùng chung cho giao diện, Excel, Word)."""
from __future__ import annotations

from html import escape

DISCLAIMER = ("Kết quả do phần mềm tính tự động chỉ mang tính tham khảo. Hồ sơ thiết kế phải được "
              "kỹ sư có chứng chỉ hành nghề kiểm tra, chịu trách nhiệm.")


def fmt(v, n=1):
    try:
        return f"{v:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return str(v)



def load_rows(res):
    rows = []
    for sd in res.segments:
        for it in sd.load.items:
            rows.append([sd.ten, it.ten, "Thường xuyên" if it.loai == "g" else "Tạm thời",
                         fmt(it.tc, 2), fmt(it.gamma, 2), fmt(it.tt, 2)])
        rows.append([sd.ten, "TỔNG tĩnh tải / hoạt tải (tính toán)", "",
                     f"{fmt(sd.load.g_tc,2)} / {fmt(sd.load.p_tc,2)}", "",
                     f"{fmt(sd.load.g_tt,2)} / {fmt(sd.load.p_tt,2)}"])
    return rows


LOAD_HEAD = ["Đoạn", "Tải trọng", "Loại", "Tiêu chuẩn (kN/m)", "γf", "Tính toán (kN/m)"]

FORCE_HEAD = ["Vị trí", "Chiều dài (m)", "M (kN·m)", "Q (kN)"]


def force_rows(res):
    """Nội lực tính toán do người dùng nhập (chế độ nhập trực tiếp)."""
    nl = res.inp.noi_luc
    segs = res.inp.segments()
    rows = []
    for j, mg in enumerate(nl["M_goi"]):
        if j == 0 and segs[0][0] == "cx_trai" or j == len(segs) and segs[-1][0] == "cx_phai":
            continue
        rows.append([f"Gối {j + 1}", "", fmt(-abs(mg), 1) if mg else "0", ""])
    span = 0
    for i, (kind, L, _sp) in enumerate(segs):
        if kind == "nhip":
            span += 1
            ten = f"Nhịp {span}"
            m = fmt(nl["M_nhip"][i], 1)
        else:
            ten = "Công-xôn trái" if kind == "cx_trai" else "Công-xôn phải"
            m = ""
        rows.append([ten, fmt(L, 2), m, fmt(nl["Q"][i], 1)])
    return rows


def load_or_force(res):
    """(tiêu đề mục, tiêu đề cột, các dòng) – tải trọng hoặc nội lực nhập tùy chế độ."""
    if res.inp.noi_luc:
        return "Nội lực tính toán (nhập trực tiếp)", FORCE_HEAD, force_rows(res)
    return "Tải trọng (TCVN 2737:2023)", LOAD_HEAD, load_rows(res)


def flex_rows(res):
    rows = []
    secs = [s.nhip_sec for s in res.segments if s.nhip_sec] + list(res.supports)
    secs.sort(key=lambda s: s.x)
    for s in secs:
        f = s.flex
        if f is None:
            continue
        bt = getattr(s, "bo_tri", None)
        As = getattr(s, "As_bo_tri", s.bars.area if s.bars else 0.0)
        Mu = getattr(s, "Mu_bo_tri", s.Mu)
        mu = As / (s.b_mm * f.h0) * 100 if getattr(s, "b_mm", 0) else f.mu * 100
        rows.append([s.ten, "Dưới" if s.kieu == "nhip" else "Trên", fmt(abs(s.M), 1), fmt(f.h0, 0),
                     fmt(f.alpha_m, 3), fmt(f.As_req, 0), bt or (str(s.bars) if s.bars else "—"),
                     fmt(As, 0) if As else "—", fmt(mu, 2), fmt(Mu, 1),
                     "Đạt" if s.ok else "KHÔNG ĐẠT"])
    return rows


FLEX_HEAD = ["Tiết diện", "Thép", "M (kN·m)", "h0 (mm)", "αm", "As yc (mm²)", "Chọn", "As chọn (mm²)",
             "μ (%)", "Mu (kN·m)", "Kết luận"]


def shear_rows(res):
    rows = []
    for sd in res.segments:
        for sr in (sd.shear_trai, sd.shear_phai):
            if sr is None:
                continue
            rows.append([sr.vi_tri, fmt(sr.Q, 1), fmt(sr.Q_strut, 1), fmt(sr.Qb_min, 1), fmt(sr.qsw_req, 1),
                         f"Ø{sr.d_dai}, {sr.nhanh} nhánh", f"a{sr.s_goi}", f"a{sr.s_giua}",
                         "Đạt" if sr.ok else "KHÔNG ĐẠT"])
    return rows


SHEAR_HEAD = ["Vị trí", "Q (kN)", "φb1·Rb·b·h0 (kN)", "0,5·Rbt·b·h0 (kN)", "qsw yc (N/mm)", "Cốt đai",
              "Bước vùng gối", "Bước giữa nhịp", "Kết luận"]


def sls_rows(res):
    rows = []
    secs = [s.nhip_sec for s in res.segments if s.nhip_sec] + list(res.supports)
    secs.sort(key=lambda s: s.x)
    for s in secs:
        if not s.sls:
            continue
        rows.append([s.ten, fmt(s.M_tc, 1), fmt(s.M_dh, 1), fmt(s.sls.Mcrc, 1),
                     "Có" if s.sls.nut else "Không", fmt(s.sls.acrc_long, 3), fmt(s.sls.acrc_short, 3)])
    return rows


SLS_HEAD = ["Tiết diện", "M tc (kN·m)", "M dài hạn (kN·m)", "Mcrc (kN·m)", "Nứt", "acrc dài hạn (mm) ≤ 0,3",
            "acrc ngắn hạn (mm) ≤ 0,4"]


def defl_rows(res):
    return [[sd.ten, fmt(sd.L, 2), fmt(sd.f * 1000, 2), f"L/{sd.f_den:.0f}", fmt(sd.f_lim * 1000, 1),
             "Đạt" if sd.f <= sd.f_lim + 1e-12 else "KHÔNG ĐẠT"] for sd in res.segments]


DEFL_HEAD = ["Đoạn", "L (m)", "f (mm)", "Giới hạn", "[f] (mm)", "Kết luận"]


def material_lines(res):
    m = res.mat
    inp = res.inp
    return [
        f"Bê tông {inp.be_tong}: Rb = {m.Rb:.2f} MPa, Rbt = {m.Rbt:.3f} MPa (đã nhân γb1 = {inp.gamma_b1}), "
        f"Rb,ser = {m.Rb_ser} MPa, Rbt,ser = {m.Rbt_ser} MPa, Eb = {m.Eb:,.0f} MPa",
        f"Thép dọc {inp.thep_doc}: Rs = {m.Rs} MPa, Rsc = {m.Rsc} MPa, Es = {m.Es:,.0f} MPa; "
        f"ξR = {m.xi_R:.3f}, αR = {m.alpha_R:.3f}",
        f"Thép đai {inp.thep_dai}: Rsw = {m.Rsw} MPa",
        f"Lớp bê tông bảo vệ: {inp.lop_bao_ve:.0f} mm",
    ]


def _table(head, rows):
    h = "".join(f"<th>{escape(x)}</th>" for x in head)
    body = ""
    for r in rows:
        tds = ""
        for c in r:
            c = str(c)
            cls = ' class="bad"' if "KHÔNG" in c else (' class="good"' if c == "Đạt" else "")
            tds += f"<td{cls}>{escape(c)}</td>"
        body += f"<tr>{tds}</tr>"
    return f"<table><tr>{h}</tr>{body}</table>"


CSS = """
<style>
body{font-family:'Segoe UI',Arial;font-size:10pt;color:#222}
h2{color:#1a5276;margin:10px 0 4px 0;font-size:12pt}
table{border-collapse:collapse;margin:4px 0 10px 0}
th{background:#d6eaf8;border:1px solid #aab7b8;padding:3px 6px}
td{border:1px solid #d5d8dc;padding:3px 6px}
td.bad{color:#c0392b;font-weight:bold}
td.good{color:#1e8449}
.box{padding:6px 10px;margin:6px 0;border-radius:4px}
.ok{background:#e9f7ef;border:1px solid #82e0aa}
.ng{background:#fdedec;border:1px solid #f1948a}
.note{color:#7b7d7d;font-size:9pt}
</style>
"""


def html_report(res) -> str:
    inp = res.inp
    s = [CSS]
    cls = "ok" if res.ok else "ng"
    head = (f"<b>{escape(inp.ten)}</b>: b×h = <b>{res.b:.0f}×{res.h:.0f} mm</b> – "
            + ("ĐẠT tất cả điều kiện kiểm tra" if res.ok else "CHƯA ĐẠT"))
    s.append(f'<div class="box {cls}">{head}</div>')
    if res.warnings:
        s.append("<ul>" + "".join(f'<li style="color:#c0392b">{escape(w)}</li>' for w in res.warnings) + "</ul>")
    s.append("<h2>1. Tiết diện sơ bộ và quá trình chọn</h2><ul>"
             + "".join(f"<li>{escape(l)}</li>" for l in res.log) + "</ul>")
    s.append("<h2>2. Vật liệu (TCVN 5574:2018)</h2><ul>"
             + "".join(f"<li>{escape(l)}</li>" for l in material_lines(res)) + "</ul>")
    _t, _h, _r = load_or_force(res)
    s.append(f"<h2>3. {_t}</h2>" + _table(_h, _r))
    s.append("<h2>4. Tính cốt thép dọc chịu uốn</h2>" + _table(FLEX_HEAD, flex_rows(res)))
    notes = []
    for sec in [x.nhip_sec for x in res.segments if x.nhip_sec] + list(res.supports):
        if sec.flex:
            for n in sec.flex.ghi_chu:
                notes.append(f"{sec.ten}: {n}")
    if notes:
        s.append('<div class="note">' + "<br>".join(escape(n) for n in notes) + "</div>")
    s.append("<h2>5. Tính cốt đai chịu cắt</h2>" + _table(SHEAR_HEAD, shear_rows(res)))
    s.append("<h2>6. Kiểm tra bề rộng vết nứt</h2>" + _table(SLS_HEAD, sls_rows(res)))
    s.append("<h2>7. Kiểm tra độ võng</h2>" + _table(DEFL_HEAD, defl_rows(res)))
    s.append("<h2>8. Khối lượng</h2>")
    g = res.steel_by_group()
    s.append(f"<ul><li>Bê tông {inp.be_tong}: <b>{fmt(res.V_be_tong, 3)} m³</b></li>"
             f"<li>Ván khuôn: {fmt(res.S_van_khuon, 2)} m²</li>"
             f"<li>Cốt thép (ước tính): d≤10: {fmt(g['d≤10'], 1)} kg; d≤18: {fmt(g['d≤18'], 1)} kg; "
             f"d>18: {fmt(g['d>18'], 1)} kg</li></ul>")
    s.append(f'<p class="note">{escape(DISCLAIMER)}</p>')
    return "".join(s)
