"""Báo cáo cho cả công trình: tổng hợp, cột, xuất Excel và Word."""
from __future__ import annotations

import io
from datetime import date
from html import escape

from matplotlib.figure import Figure
from matplotlib.patches import Circle, Rectangle

from . import slab_report as SR
from . import summary as S
from .drawing import figure_png, make_rebar_figure, schedule_rows, shape_png
from .plots import make_figure


# ================================================================ bảng tổng hợp
SUM_HEAD = ["Loại", "Tên", "SL", "Tiết diện (mm)", "Thép chính", "Đai", "Bê tông (m³)", "Ván khuôn (m²)",
            "Thép (kg)", "Kết luận"]


def summary_rows(pr):
    rows = []
    for r in pr.beams:
        secs = [s.nhip_sec for s in r.segments if s.nhip_sec]
        bot = ", ".join(str(s.bars) for s in secs if s.bars)
        top = ", ".join(getattr(s, "bo_tri", "") for s in r.supports if abs(s.M) > 1e-6)
        shear = sorted({str(sd.shear_max) for sd in r.segments if sd.shear_max})
        rows.append(["Dầm", r.inp.ten, r.inp.so_dam_giong_nhau, f"{r.b:.0f}×{r.h:.0f}",
                     f"Dưới: {bot}" + (f" | Gối: {top}" if top else ""), ", ".join(shear),
                     S.fmt(r.V_be_tong, 3), S.fmt(r.S_van_khuon, 2), S.fmt(sum(x.kg for x in r.steel), 1),
                     "Đạt" if r.ok else "KHÔNG ĐẠT"])
    for c in pr.columns:
        secs = []
        for f in c.floors:
            t = f"{f.b:.0f}×{f.h:.0f}"
            if not secs or secs[-1][1] != t:
                secs.append([f.tang, t, f.tang])
            else:
                secs[-1][2] = f.tang
        sec_txt = "; ".join(f"T{a}-{b_}: {t}" if a != b_ else f"T{a}: {t}" for a, t, b_ in secs)
        bars = "; ".join(f"T{f.tang}: {f.bo_tri}" for f in c.floors)
        dai = ", ".join(sorted({f"Ø{f.d_dai}a{f.s_dai}" for f in c.floors}))
        rows.append(["Cột", c.inp.ten, c.inp.so_luong, sec_txt, bars, dai, S.fmt(c.V_be_tong, 3),
                     S.fmt(c.S_van_khuon, 2), S.fmt(sum(c.steel_kg.values()), 1), "Đạt" if c.ok else "KHÔNG ĐẠT"])
    return rows


QTY_HEAD = ["Hạng mục", "Đơn vị", "Dầm", "Cột", "Sàn", "Tổng"]


def quantity_rows(pr, n=None):
    """Bảng tổng hợp khối lượng toàn công trình (giá trị số nếu n=None, chuỗi định dạng nếu n là số lẻ)."""
    c = pr.project.common
    gb, gc, gs = pr.steel_beam_kg(), pr.steel_col_kg(), pr.steel_slab_kg()
    raw = [["Bê tông " + c.be_tong, "m³", pr.V_dam, pr.V_cot, pr.V_san, 3],
           ["Ván khuôn", "m²", pr.S_dam, pr.S_cot, pr.S_san, 2]]
    raw += [[f"Cốt thép {k}", "kg", gb[k], gc[k], gs[k], 1] for k in gb]
    raw += [["Cốt thép tổng", "kg", sum(gb.values()), sum(gc.values()), sum(gs.values()), 1]]
    out = []
    for name, dv, a, b, e, d in raw:
        if n is None:
            out.append([name, dv, round(a, d), round(b, d), round(e, d), round(a + b + e, d)])
        else:
            out.append([name, dv, S.fmt(a, d), S.fmt(b, d), S.fmt(e, d), S.fmt(a + b + e, d)])
    return out


COL_HEAD = ["Tầng", "H (m)", "N (kN)", "Mx (kN·m)", "My (kN·m)", "b×h (mm)", "λ", "ηx / ηy", "Phương tính",
            "M quy đổi (kN·m)", "Trường hợp", "As yc 1 phía (mm²)", "Bố trí", "μ (%)", "Đai", "Hệ số sử dụng",
            "Kết luận"]


def column_rows(c):
    rows = []
    for f in c.floors:
        rows.append([f.tang, S.fmt(f.H, 2), S.fmt(f.N, 0), S.fmt(f.Mx, 1), S.fmt(f.My, 1), f"{f.b:.0f}×{f.h:.0f}",
                     S.fmt(f.lam, 1), f"{f.eta_x:.3f} / {f.eta_y:.3f}", f.phuong, S.fmt(f.M_td, 1), f.truong_hop,
                     S.fmt(f.As_1, 0), f.bo_tri, S.fmt(f.mu, 2), f"Ø{f.d_dai}a{f.s_dai} (nối a{f.s_dai_noi})",
                     S.fmt(f.he_so_su_dung, 2), "Đạt" if f.ok else "KHÔNG ĐẠT"])
    return rows


def column_notes(c):
    out = []
    for f in c.floors:
        for n in f.ghi_chu:
            out.append(f"{c.inp.ten} tầng {f.tang}: {n}")
    return out


def column_method_lines(pc):
    return [
        f"Chiều dài tính toán l0 = ψ·H với ψ = {pc.psi_cot}; hệ số φL = {pc.phi_L}.",
        "Độ lệch tâm ngẫu nhiên ea = max(H/600; h/30; 10 mm); e0 = max(M/N; ea).",
        "Uốn dọc: η = 1/(1 − N/Ncr), Ncr = π²D/l0², D = kb·Eb·I + 0,7·Es·Is, kb = 0,15/(φL(0,3 + δe)); "
        "bỏ qua khi l0/i ≤ 14.",
        "Nén lệch tâm xiên quy đổi về lệch tâm phẳng: M = M1 + m0·M2·h/b, m0 = 1 − 0,6·x1/h0 (≥ 0,4).",
        "Thép đặt đối xứng As = As'; lệch tâm bé tính theo ξ của TCVN 5574:2018; kiểm tra lại bằng phương trình "
        "cân bằng với σs phụ thuộc ξ.",
        "Tiết diện tự chọn sơ bộ A = 1,2·N/Rb, gom " + str(pc.gom_tang) + " tầng/lần đổi tiết diện, tự tăng 50 mm "
        "đến khi đạt (μ ≤ 3%, đủ khả năng chịu lực).",
        "Cốt đai: d ≥ max(0,25d; 8 mm); bước ≤ min(15d; 500; cạnh nhỏ) (μ > 3%: ≤ min(10d; 300)); "
        "vùng nối chồng ≤ 10d.",
    ]


# ================================================================ hình mặt cắt cột
def column_figure(c, cover=25.0, dpi=100) -> Figure:
    groups = []
    for f in c.floors:
        key = (f.b, f.h, f.bo_tri, f.d_dai, f.s_dai)
        if not groups or groups[-1][0] != key:
            groups.append([key, f, f.tang, f.tang])
        else:
            groups[-1][3] = f.tang
    n = len(groups)
    fig = Figure(figsize=(max(2.6 * n, 4), 3.4), dpi=dpi)
    for i, (key, f, t0, t1) in enumerate(groups):
        ax = fig.add_subplot(1, n, i + 1)
        draw_column_section(ax, f, cover)
        ax.set_title(f"{c.inp.ten} – tầng {t0}" + (f"÷{t1}" if t1 != t0 else ""), fontsize=9, fontweight="bold")
    fig.set_layout_engine("constrained")
    return fig


def _pos(n, L0, L1):
    if n == 1:
        return [(L0 + L1) / 2]
    return [L0 + (L1 - L0) * k / (n - 1) for k in range(n)]


def draw_column_section(ax, f, cover=25.0):
    b, h = f.b, f.h
    ds = f.d_dai
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), b, h, fc="#fbfcfc", ec="#5d6d7e", lw=1.4))
    ax.add_patch(Rectangle((cover + ds / 2, cover + ds / 2), b - 2 * cover - ds, h - 2 * cover - ds, fc="none",
                           ec="#27ae60", lw=1.3))
    c0 = cover + ds + f.d / 2
    xs = _pos(f.n_b, c0, b - c0)
    ys = _pos(f.n_h, c0, h - c0)
    pts = set()
    for x in xs:
        pts.add((round(x, 3), round(c0, 3)))
        pts.add((round(x, 3), round(h - c0, 3)))
    for y in ys:
        pts.add((round(c0, 3), round(y, 3)))
        pts.add((round(b - c0, 3), round(y, 3)))
    for x, y in pts:
        ax.add_patch(Circle((x, y), f.d / 2, fc="#c0392b", ec="k", lw=0.4))
    # đai C
    for k, x in enumerate(xs[1:-1]):
        if k % 2 == 0:
            ax.plot([x, x], [cover + ds / 2, h - cover - ds / 2], color="#27ae60", lw=0.9)
    for k, y in enumerate(ys[1:-1]):
        if k % 2 == 0:
            ax.plot([cover + ds / 2, b - cover - ds / 2], [y, y], color="#27ae60", lw=0.9)
    ax.text(b / 2, -0.08 * h, f"{b:.0f}", ha="center", va="top", fontsize=8)
    ax.text(-0.06 * b, h / 2, f"{h:.0f}", ha="right", va="center", fontsize=8, rotation=90)
    ax.text(b / 2, -0.22 * h, f"{f.bo_tri}   μ = {f.mu:.2f}%\nĐai Ø{f.d_dai}a{f.s_dai}, nối a{f.s_dai_noi}",
            ha="center", va="top", fontsize=8)
    ax.set_xlim(-0.25 * b, 1.15 * b)
    ax.set_ylim(-0.55 * h, 1.08 * h)


# ================================================================ HTML
def html_summary(pr) -> str:
    c = pr.project.common
    s = [S.CSS, f"<h2>{escape(c.ten_cong_trinh)} – tổng hợp kết quả</h2>"]
    n_bad = sum(1 for r in pr.beams if not r.ok) + sum(1 for x in pr.columns if not x.ok) + \
        sum(1 for x in pr.slabs if not x.ok)
    if pr.errors:
        s.append('<div class="box ng">Lỗi dữ liệu: ' + "<br>".join(
            f"{escape(e.loai)} {escape(e.ten)}: {escape(e.loi)}" for e in pr.errors) + "</div>")
    s.append(f'<div class="box {"ok" if n_bad == 0 else "ng"}">{len(pr.beams)} dầm, {len(pr.columns)} cột, {len(pr.slabs)} ô sàn – '
             + ("tất cả ĐẠT" if n_bad == 0 else f"{n_bad} cấu kiện CHƯA ĐẠT") + "</div>")
    s.append(S._table(SUM_HEAD, summary_rows(pr)))
    if pr.slabs:
        s.append("<h2>Sàn</h2>" + S._table(SR.SUM_HEAD, [SR.summary_row(x) for x in pr.slabs]))
    s.append("<h2>Khối lượng toàn công trình</h2>")
    s.append(S._table(QTY_HEAD, quantity_rows(pr, 1)))
    s.append(f'<p class="note">{escape(S.DISCLAIMER)}</p>')
    return "".join(s)


def html_column(c, pc) -> str:
    s = [S.CSS, f"<h2>Cột {escape(c.inp.ten)} (số lượng {c.inp.so_luong})</h2>"]
    s.append(f'<div class="box {"ok" if c.ok else "ng"}">' + ("ĐẠT" if c.ok else "CHƯA ĐẠT") + "</div>")
    s.append(S._table(COL_HEAD, column_rows(c)))
    notes = column_notes(c)
    if notes:
        s.append('<ul>' + "".join(f'<li style="color:#c0392b">{escape(n)}</li>' for n in notes) + "</ul>")
    s.append("<h2>Phương pháp</h2><ul>" + "".join(f"<li>{escape(x)}</li>" for x in column_method_lines(pc))
             + "</ul>")
    s.append("<h2>Thống kê thép</h2>")
    s.append(S._table(["Tầng", "Thanh", "Ø", "Dài 1 thanh (mm)", "Số thanh", "Tổng dài (m)", "kg", "Ghi chú"],
                      [[m["tang"], m["ten"], m["d"], f"{m['dai_1']:.0f}", m["so_luong"], S.fmt(m["tong_dai"], 2),
                        S.fmt(m["kg"], 1), m["ghi_chu"]] for m in c.marks]))
    s.append(f"<p>Bê tông: <b>{S.fmt(c.V_be_tong, 3)} m³</b>; ván khuôn {S.fmt(c.S_van_khuon, 2)} m²; "
             f"thép {S.fmt(sum(c.steel_kg.values()), 1)} kg</p>")
    return "".join(s)


# ================================================================ Excel
def export_project_excel(pr, path: str) -> None:
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    c = pr.project.common
    wb = Workbook()
    thin = Side(style="thin", color="999999")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    fill = PatternFill("solid", fgColor="D6EAF8")
    bold = Font(bold=True)

    def table(ws, r0, head, rows, num_cols=()):
        for j, h in enumerate(head, 1):
            x = ws.cell(r0, j, h)
            x.font, x.fill, x.border = bold, fill, border
            x.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        for i, row in enumerate(rows, 1):
            for j, v in enumerate(row, 1):
                x = ws.cell(r0 + i, j, v)
                x.border = border
                x.alignment = Alignment(wrap_text=True, vertical="top")
                if isinstance(v, str) and "KHÔNG" in v:
                    x.font = Font(bold=True, color="C0392B")
                if j in num_cols:
                    x.number_format = "#,##0"
        return r0 + len(rows) + 2

    def widths(ws, ws_w):
        for j, w in enumerate(ws_w, 1):
            ws.column_dimensions[get_column_letter(j)].width = w

    # Tổng hợp
    ws = wb.active
    ws.title = "Tong hop"
    ws["A1"] = f"TỔNG HỢP KẾT QUẢ – {c.ten_cong_trinh}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = (f"Bê tông {c.be_tong}, thép {c.thep_doc}/{c.thep_dai}. TCVN 5574:2018, TCVN 2737:2023. "
                f"Ngày lập {date.today():%d/%m/%Y}")
    r = table(ws, 4, SUM_HEAD, summary_rows(pr))
    if pr.slabs:
        ws.cell(r, 1, "SÀN").font = bold
        r = table(ws, r + 1, SR.SUM_HEAD, [SR.summary_row(x) for x in pr.slabs])
    ws.cell(r, 1, "KHỐI LƯỢNG TOÀN CÔNG TRÌNH").font = bold
    r = table(ws, r + 1, QTY_HEAD, quantity_rows(pr))
    if pr.errors:
        ws.cell(r, 1, "LỖI DỮ LIỆU").font = Font(bold=True, color="C0392B")
        for e in pr.errors:
            r += 1
            ws.cell(r, 1, f"{e.loai} {e.ten}: {e.loi}")
    widths(ws, [16, 12, 10, 22, 50, 20, 13, 12, 16, 12])

    # Dầm
    ws = wb.create_sheet("Dam")
    ws["A1"] = "KẾT QUẢ TÍNH DẦM"
    ws["A1"].font = Font(bold=True, size=14)
    r = 3
    for b in pr.beams:
        ws.cell(r, 1, f"{b.inp.ten}: b×h = {b.b:.0f}×{b.h:.0f} mm – nhịp {b.inp.so_dam_giong_nhau} dầm – "
                      + ("ĐẠT" if b.ok else "CHƯA ĐẠT")).font = Font(bold=True, size=12)
        r = table(ws, r + 1, S.FLEX_HEAD, S.flex_rows(b))
        r = table(ws, r - 1, S.SHEAR_HEAD, S.shear_rows(b))
        r = table(ws, r - 1, S.DEFL_HEAD, S.defl_rows(b))
    widths(ws, [32, 22, 14, 14, 12, 14, 18, 14, 10, 12, 12])

    # Cột
    ws = wb.create_sheet("Cot")
    ws["A1"] = "KẾT QUẢ TÍNH CỘT"
    ws["A1"].font = Font(bold=True, size=14)
    r = 3
    for col in pr.columns:
        ws.cell(r, 1, f"Cột {col.inp.ten} (SL {col.inp.so_luong}) – " + ("ĐẠT" if col.ok else "CHƯA ĐẠT")).font = \
            Font(bold=True, size=12)
        r = table(ws, r + 1, COL_HEAD, column_rows(col))
        for n in column_notes(col):
            ws.cell(r - 1, 1, n).font = Font(color="C0392B")
            r += 1
    for line in column_method_lines(c):
        ws.cell(r, 1, line).font = Font(italic=True, color="555555")
        r += 1
    widths(ws, [7, 7, 9, 10, 10, 11, 7, 12, 20, 12, 13, 12, 10, 8, 20, 10, 11])

    # Sàn
    if pr.slabs:
        ws = wb.create_sheet("San")
        ws["A1"] = "KẾT QUẢ TÍNH SÀN"
        ws["A1"].font = Font(bold=True, size=14)
        r = 3
        for x in pr.slabs:
            ws.cell(r, 1, f"Sàn {x.inp.ten}: {x.kieu} {x.inp.L1:g}×{x.inp.L2:g} m, hs = {x.hs:.0f} mm – "
                          f"{x.inp.so_luong} ô – " + ("ĐẠT" if x.ok else "CHƯA ĐẠT")).font = Font(bold=True, size=12)
            ws.cell(r + 1, 1, x.he_so_txt).font = Font(italic=True, color="555555")
            r = table(ws, r + 2, SR.LOAD_HEAD, SR.load_rows(x))
            r = table(ws, r - 1, SR.SEC_HEAD, SR.section_rows(x))
            for line in SR.check_lines(x) + x.warnings:
                ws.cell(r - 1, 1, line)
                r += 1
            r += 1
        for line in SR.method_lines(c):
            ws.cell(r, 1, line).font = Font(italic=True, color="555555")
            r += 1
        widths(ws, [40, 14, 12, 10, 10, 14, 12, 14, 12, 12])

    # Thống kê thép
    ws = wb.create_sheet("Thong ke thep")
    ws["A1"] = "BẢNG THỐNG KÊ CỐT THÉP TOÀN CÔNG TRÌNH"
    ws["A1"].font = Font(bold=True, size=14)
    head = ["Cấu kiện", "SH", "Hình dạng – kích thước (mm)", "Ø", "Dài 1 thanh (mm)", "SL/1 CK", "Số CK",
            "Tổng SL", "Tổng dài (m)", "KL (kg)", "Ghi chú"]
    r = 3
    for j, hd in enumerate(head, 1):
        x = ws.cell(r, j, hd)
        x.font, x.fill, x.border = bold, fill, border
    r += 1
    for b in pr.beams:
        if b.detail is None:
            continue
        for x in schedule_rows(b):
            vals = [b.inp.ten, x["so_hieu"], x["vi_tri"], x["d"], round(x["dai_1"]), x["sl_ck"],
                    b.inp.so_dam_giong_nhau, x["tong_sl"], round(x["tong_dai"], 2), round(x["kg"], 2), x["ghi_chu"]]
            for j, v in enumerate(vals, 1):
                cc = ws.cell(r, j, v)
                cc.border = border
                cc.alignment = Alignment(wrap_text=True, vertical="bottom")
            img = XLImage(io.BytesIO(shape_png(x["mark"], dpi=80)))
            img.width, img.height = 190, 55
            ws.add_image(img, f"C{r}")
            ws.row_dimensions[r].height = 58
            r += 1
    for col in pr.columns:
        for m in col.marks:
            vals = [f"Cột {col.inp.ten}", "", m["ten"], m["d"], round(m["dai_1"]),
                    m["so_luong"] // max(col.inp.so_luong, 1), col.inp.so_luong, m["so_luong"],
                    round(m["tong_dai"], 2), round(m["kg"], 2), m["ghi_chu"]]
            for j, v in enumerate(vals, 1):
                cc = ws.cell(r, j, v)
                cc.border = border
            r += 1
    for x in pr.slabs:
        n = max(int(x.inp.so_luong), 1)
        for m in x.marks:
            tong = m.so_luong * n * m.dai_1 / 1000
            vals = [f"Sàn {x.inp.ten}", "", f"{m.ten} – Ø{m.d}a{m.s}", m.d, round(m.dai_1), m.so_luong, n,
                    m.so_luong * n, round(tong, 2), round(m.kg * n, 2), m.ghi_chu]
            for j, v in enumerate(vals, 1):
                cc = ws.cell(r, j, v)
                cc.border = border
            r += 1
    widths(ws, [12, 6, 30, 6, 12, 9, 7, 9, 12, 12, 40])

    # Khối lượng toàn công trình
    ws = wb.create_sheet("Khoi luong")
    ws["A1"] = "TỔNG HỢP KHỐI LƯỢNG – TOÀN CÔNG TRÌNH"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = c.ten_cong_trinh
    table(ws, 4, QTY_HEAD, quantity_rows(pr))
    widths(ws, [28, 9, 14, 14, 14, 14])
    wb.save(path)


# ================================================================ Word
def export_project_word(pr, path: str) -> None:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    c = pr.project.common
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(12)
    for sec in doc.sections:
        sec.left_margin, sec.right_margin = Cm(2.5), Cm(1.5)
        sec.top_margin, sec.bottom_margin = Cm(2), Cm(2)
    portrait = (doc.sections[0].page_width, doc.sections[0].page_height)

    def table(head, rows, font=8):
        tb = doc.add_table(rows=1, cols=len(head))
        tb.style = "Table Grid"
        for j, h in enumerate(head):
            cell = tb.rows[0].cells[j]
            cell.text = h
            for r_ in cell.paragraphs[0].runs:
                r_.font.bold = True
                r_.font.size = Pt(font)
        for row in rows:
            cells = tb.add_row().cells
            for j, v in enumerate(row):
                cells[j].text = str(v)
                for r_ in cells[j].paragraphs[0].runs:
                    r_.font.size = Pt(font)
                    if "KHÔNG" in str(v):
                        r_.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B)
                        r_.font.bold = True
        doc.add_paragraph()

    def orient(land):
        s = doc.add_section()
        s.orientation = WD_ORIENT.LANDSCAPE if land else WD_ORIENT.PORTRAIT
        w, h = portrait
        s.page_width, s.page_height = (h, w) if land else (w, h)

    t = doc.add_heading("THUYẾT MINH TÍNH TOÁN KẾT CẤU DẦM, CỘT, SÀN BÊ TÔNG CỐT THÉP", level=0)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph(f"Công trình: {c.ten_cong_trinh}    –    Ngày lập: {date.today():%d/%m/%Y}")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph("Tiêu chuẩn: TCVN 5574:2018; TCVN 2737:2023.")
    doc.add_heading("1. Vật liệu và số liệu chung", level=1)
    m = pr.mat
    for line in [f"Bê tông {c.be_tong}: Rb = {m.Rb:.2f} MPa, Rbt = {m.Rbt:.3f} MPa (đã nhân γb1 = {c.gamma_b1}), "
                 f"Eb = {m.Eb:,.0f} MPa",
                 f"Thép dọc {c.thep_doc}: Rs = Rsc = {m.Rs} MPa; thép đai {c.thep_dai}: Rsw = {m.Rsw} MPa",
                 f"Nội lực dầm, cột do người thiết kế nhập trực tiếp (giá trị tính toán); số tầng {c.so_tang}, "
                 f"chiều cao tầng {c.cao_tang:g} m (tầng 1: {c.cao_tang_1:g} m); sàn dày {c.hs * 1000:.0f} mm "
                 "(chỉ để trừ khối lượng bê tông dầm)",
                 f"Lớp bảo vệ: dầm {c.lop_bao_ve_dam:.0f} mm, cột {c.lop_bao_ve_cot:.0f} mm, sàn {c.lop_bao_ve_san:.0f} mm"]:
        doc.add_paragraph(line, style="List Bullet")
    orient(True)
    doc.add_heading("2. Tổng hợp kết quả", level=1)
    table(SUM_HEAD, summary_rows(pr), font=7)
    if pr.slabs:
        doc.add_paragraph("Sàn:")
        table(SR.SUM_HEAD, [SR.summary_row(x) for x in pr.slabs], font=7)

    sec_no = 3
    for b in pr.beams:
        orient(False)
        doc.add_heading(f"{sec_no}. Dầm {b.inp.ten} – b×h = {b.b:.0f}×{b.h:.0f} mm "
                        f"({'đạt' if b.ok else 'CHƯA ĐẠT'})", level=1)
        sec_no += 1
        for l in b.log:
            doc.add_paragraph(l, style="List Bullet")
        _t, _h, _r = S.load_or_force(b)
        doc.add_paragraph(_t + ":")
        table(_h, _r, font=7)
        doc.add_picture(io.BytesIO(figure_png(make_figure(b, figsize=(9, 8.5), dpi=130), dpi=130)), width=Cm(16))
        doc.add_paragraph("Cốt thép dọc:")
        table(S.FLEX_HEAD, S.flex_rows(b), font=7)
        doc.add_paragraph("Cốt đai:")
        table(S.SHEAR_HEAD, S.shear_rows(b), font=7)
        doc.add_paragraph("Vết nứt và độ võng:")
        table(S.SLS_HEAD, S.sls_rows(b), font=7)
        table(S.DEFL_HEAD, S.defl_rows(b), font=7)
        if b.detail is not None:
            orient(True)
            doc.add_picture(io.BytesIO(figure_png(make_rebar_figure(b), dpi=140)), width=Cm(25))

    if pr.columns:
        orient(True)
        doc.add_heading(f"{sec_no}. Cột", level=1)
        for line in column_method_lines(c):
            doc.add_paragraph(line, style="List Bullet")
        for col in pr.columns:
            doc.add_heading(f"Cột {col.inp.ten} (SL {col.inp.so_luong}) – {'đạt' if col.ok else 'CHƯA ĐẠT'}",
                            level=2)
            table(COL_HEAD, column_rows(col), font=6)
            for n in column_notes(col):
                doc.add_paragraph(n)
            fig = column_figure(col, c.lop_bao_ve_cot)
            w = min(fig.get_figwidth() * 2.54 * 0.9, 24)
            doc.add_picture(io.BytesIO(figure_png(fig, dpi=140)), width=Cm(w))
        sec_no += 1

    if pr.slabs:
        orient(False)
        doc.add_heading(f"{sec_no}. Sàn", level=1)
        for line in SR.method_lines(c):
            doc.add_paragraph(line, style="List Bullet")
        for x in pr.slabs:
            doc.add_heading(f"Sàn {x.inp.ten} – {x.kieu} {x.inp.L1:g}×{x.inp.L2:g} m, hs = {x.hs:.0f} mm "
                            f"({x.inp.so_luong} ô) – {'đạt' if x.ok else 'CHƯA ĐẠT'}", level=2)
            for line in x.log:
                doc.add_paragraph(line, style="List Bullet")
            table(SR.LOAD_HEAD, SR.load_rows(x), font=8)
            doc.add_paragraph(x.he_so_txt)
            table(SR.SEC_HEAD, SR.section_rows(x), font=7)
            for line in SR.check_lines(x) + x.warnings:
                doc.add_paragraph(line, style="List Bullet")
            doc.add_picture(io.BytesIO(figure_png(SR.slab_figure(x), dpi=130)), width=Cm(15))
            table(SR.MARK_HEAD, SR.mark_rows(x), font=7)
        sec_no += 1

    orient(False)
    doc.add_heading(f"{sec_no}. Tổng hợp khối lượng", level=1)
    table(QTY_HEAD, quantity_rows(pr, 1), font=9)
    p = doc.add_paragraph(S.DISCLAIMER)
    for r_ in p.runs:
        r_.font.italic = True
        r_.font.size = Pt(9)
    doc.save(path)
