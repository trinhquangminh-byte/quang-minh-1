"""Báo cáo phần sàn: bảng kết quả, thuyết minh HTML, hình mặt bằng bố trí thép."""
from __future__ import annotations

from html import escape

from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch, Rectangle

from . import summary as S

LOAD_HEAD = ["Tải trọng", "Tiêu chuẩn (kN/m²)", "γf", "Tính toán (kN/m²)"]
SEC_HEAD = ["Vị trí", "Hệ số", "M (kN·m/m)", "h0 (mm)", "αm", "As yc (mm²/m)", "Chọn", "As chọn (mm²/m)",
            "Mu (kN·m/m)", "Kết luận"]
MARK_HEAD = ["Thanh", "Ø", "Bước (mm)", "Dài 1 thanh (mm)", "SL/1 ô", "Số ô", "Tổng dài (m)", "KL (kg)", "Ghi chú"]
SUM_HEAD = ["Tên", "SL", "Loại", "L1×L2 (m)", "hs (mm)", "q tt (kN/m²)", "Thép dưới L1 / L2", "Thép trên (gối)",
            "Võng / [f] (mm)", "Bê tông (m³)", "Thép (kg)", "Kết luận"]


def load_rows(r):
    rows = [[x[0], S.fmt(x[1], 2), S.fmt(x[2], 2), S.fmt(x[3], 2)] for x in r.loads]
    rows.append(["TỔNG", S.fmt(r.g_tc + r.p_tc, 2), "", S.fmt(r.q_tt, 2)])
    return rows


def section_rows(r):
    return [[s.ten, f"{s.he_so:.4f}", S.fmt(s.M, 2), S.fmt(s.h0, 0), S.fmt(s.alpha_m, 3), S.fmt(s.As_req, 0),
             s.bo_tri, S.fmt(s.As, 0), S.fmt(s.Mu, 2), "Đạt" if s.ok else "KHÔNG ĐẠT"] for s in r.sections]


def mark_rows(r, numeric=False):
    n = max(int(r.inp.so_luong), 1)
    out = []
    for m in r.marks:
        tong = m.so_luong * n * m.dai_1 / 1000
        if numeric:
            out.append([m.ten, m.d, m.s, round(m.dai_1), m.so_luong, n, round(tong, 2), round(m.kg * n, 2),
                        m.ghi_chu])
        else:
            out.append([m.ten, f"Ø{m.d}", m.s, f"{m.dai_1:.0f}", m.so_luong, n, S.fmt(tong, 2), S.fmt(m.kg * n, 2),
                        m.ghi_chu])
    return out


def _bars(r, lop, ph):
    s = r.section(lop, ph)
    return s.bo_tri if s and s.d else ""


def summary_row(r):
    if r.kieu == "Công-xôn":
        bot = "Ø6a200 (cấu tạo)"
        top = _bars(r, "tren", "L1")
    else:
        bot = _bars(r, "duoi", "L1") + " / " + (_bars(r, "duoi", "L2") or "Ø6a250 (phân bố)")
        tops = [x for x in (_bars(r, "tren", "L1"), _bars(r, "tren", "L2")) if x]
        top = " / ".join(tops) if tops else "Ø8a200 (cấu tạo)"
    return [r.inp.ten, r.inp.so_luong, r.kieu, f"{r.inp.L1:g}×{r.inp.L2:g}", f"{r.hs:.0f}", S.fmt(r.q_tt, 2),
            bot, top, f"{r.f * 1000:.1f} / {r.f_lim * 1000:.1f}", S.fmt(r.V_be_tong, 3),
            S.fmt(sum(r.steel_kg.values()), 1), "Đạt" if r.ok else "KHÔNG ĐẠT"]


def check_lines(r):
    return [
        f"Lực cắt Q = {r.Q:.1f} kN/m ≤ 0,5·Rbt·b·h0 = {r.Qb:.1f} kN/m → "
        + ("bê tông đủ chịu cắt, không cần cốt đai" if r.Q <= r.Qb else "KHÔNG ĐẠT"),
        f"Bề rộng vết nứt (dải chính): dài hạn {r.acrc_long:.3f} mm, ngắn hạn {r.acrc_short:.3f} mm",
        f"Độ võng (có xét nứt, từ biến): f = {r.f * 1000:.1f} mm, giới hạn [f] = {r.f_lim * 1000:.1f} mm",
    ]


def method_lines(c):
    return [
        "Bản kê 4 cạnh (L2/L1 ≤ 2): giải tấm đàn hồi (Kirchhoff, ν = 0,2) bằng sai phân hữu hạn với điều kiện "
        "biên khớp/ngàm từng cạnh; cạnh liền ô sàn khác coi là ngàm, cạnh tựa dầm biên coi là khớp.",
        "Bản dầm (L2/L1 > 2): dải rộng 1 m theo phương cạnh ngắn, tính như dầm; phương cạnh dài đặt thép phân bố.",
        "Sàn công-xôn: dải 1 m ngàm một đầu, M = q·L²/2; thép chịu lực đặt lớp trên, neo vào ô sàn bên trong.",
        "Chiều dày sơ bộ: bản kê L1/40, bản dầm L1/30, công-xôn L/10, tối thiểu 80 mm; tự tăng 10 mm đến khi đạt.",
        f"Tải: bản thân 25 kN/m³ (γf 1,1); hoàn thiện, trần {c.g_hoan_thien_san:g} kN/m² (γf 1,3); "
        "hoạt tải γf 1,3 (< 2 kPa) hoặc 1,2; phần dài hạn của hoạt tải lấy 35%.",
        "Thép dải b = 1000 mm; bước ≤ 200 mm khi hs ≤ 150 mm; thép mũ vươn L1/4 vào ô; gối khớp đặt thép mũ cấu tạo "
        "Ø8a200 vươn L1/6.",
    ]


def html_slab(r, c) -> str:
    s = [S.CSS, f"<h2>Sàn {escape(r.inp.ten)} – {r.kieu}, hs = {r.hs:.0f} mm (số ô: {r.inp.so_luong})</h2>"]
    s.append(f'<div class="box {"ok" if r.ok else "ng"}">' + ("ĐẠT" if r.ok else "CHƯA ĐẠT") + "</div>")
    if r.warnings:
        s.append("<ul>" + "".join(f'<li style="color:#c0392b">{escape(w)}</li>' for w in r.warnings) + "</ul>")
    s.append("<ul>" + "".join(f"<li>{escape(x)}</li>" for x in r.log) + "</ul>")
    s.append("<h2>Tải trọng</h2>" + S._table(LOAD_HEAD, load_rows(r)))
    s.append(f"<h2>Nội lực và cốt thép</h2><p>{escape(r.he_so_txt)}</p>" + S._table(SEC_HEAD, section_rows(r)))
    s.append("<h2>Kiểm tra</h2><ul>" + "".join(f"<li>{escape(x)}</li>" for x in check_lines(r)) + "</ul>")
    s.append("<h2>Thống kê thép</h2>" + S._table(MARK_HEAD, mark_rows(r)))
    s.append(f"<p>Bê tông: <b>{S.fmt(r.V_be_tong, 3)} m³</b>; ván khuôn {S.fmt(r.S_van_khuon, 2)} m²; "
             f"thép {S.fmt(sum(r.steel_kg.values()), 1)} kg</p>")
    s.append("<h2>Phương pháp</h2><ul>" + "".join(f"<li>{escape(x)}</li>" for x in method_lines(c)) + "</ul>")
    return "".join(s)


# ================================================================ hình mặt bằng
def slab_figure(r, dpi=100) -> Figure:
    """Mặt bằng ô sàn: L2 nằm ngang, L1 thẳng đứng; cạnh ngàm vẽ nét đậm gạch chéo."""
    inp = r.inp
    L1, L2 = inp.L1, inp.L2
    W, H = (L2, L1)
    fig = Figure(figsize=(7.5, 7.5 * min(max(H / W, 0.35), 1.1) + 0.8), dpi=dpi)
    ax = fig.add_subplot(111)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), W, H, fc="#fbfcfc", ec="#5d6d7e", lw=1.2))
    red, blue, green = "#c0392b", "#1f618d", "#27ae60"

    def edge(x0, y0, x1, y1, fixed, label):
        ax.plot([x0, x1], [y0, y1], color="#2c3e50", lw=4 if fixed else 1.5, ls="-" if fixed else "--")
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        dx, dy = (0, -0.06 * H) if y0 == y1 and y0 == 0 else (0, 0.04 * H) if y0 == y1 else \
            ((-0.05 * W, 0) if x0 == 0 else (0.05 * W, 0))
        ax.text(mx + dx, my + dy, label, ha="center", va="center", fontsize=7, color="#555",
                rotation=0 if y0 == y1 else 90)

    if r.kieu == "Công-xôn":
        edge(0, 0, W, 0, True, "ngàm (mép dầm / ô sàn trong)")
        edge(0, H, W, H, False, "mép tự do")
        edge(0, 0, 0, H, False, "")
        edge(W, 0, W, H, False, "")
        t = r.section("tren", "L1")
        ax.add_patch(FancyArrowPatch((W * 0.5, 0), (W * 0.5, H * 0.92), arrowstyle="-", color=red, lw=2))
        ax.text(W * 0.52, H * 0.5, f"{t.bo_tri} (lớp trên)", color=red, fontsize=9, rotation=90, va="center")
        fig.suptitle(f"SÀN {inp.ten} – CÔNG-XÔN {L1:g} m × {L2:g} m, hs = {r.hs:.0f} mm", fontsize=10,
                     fontweight="bold")
    else:
        nd = min(max(int(inp.ngam_dai), 0), 2)
        nn = min(max(int(inp.ngam_ngan), 0), 2) if r.kieu == "Bản kê 4 cạnh" else 0
        edge(0, 0, W, 0, nd >= 1, "cạnh dài 1 – " + ("ngàm" if nd >= 1 else "khớp"))
        edge(0, H, W, H, nd >= 2, "cạnh dài 2 – " + ("ngàm" if nd >= 2 else "khớp"))
        edge(0, 0, 0, H, nn >= 1, "cạnh ngắn 1 – " + ("ngàm" if nn >= 1 else "khớp"))
        edge(W, 0, W, H, nn >= 2, "cạnh ngắn 2 – " + ("ngàm" if nn >= 2 else "khớp"))
        # thép dưới
        ax.add_patch(FancyArrowPatch((W * 0.42, H * 0.04), (W * 0.42, H * 0.96), arrowstyle="-", color=blue, lw=2))
        ax.text(W * 0.43, H * 0.5, f"{_bars(r, 'duoi', 'L1')} (dưới)", color=blue, fontsize=9, rotation=90,
                va="center")
        b2 = _bars(r, "duoi", "L2") or "Ø6a250 (phân bố)"
        ax.add_patch(FancyArrowPatch((W * 0.03, H * 0.58), (W * 0.97, H * 0.58), arrowstyle="-", color=blue, lw=2))
        ax.text(W * 0.6, H * 0.6, f"{b2} (dưới)", color=blue, fontsize=9, va="bottom")
        # thép mũ
        t1 = _bars(r, "tren", "L1") or "Ø8a200"
        t2 = _bars(r, "tren", "L2") or "Ø8a200"
        for y0, fixed in ((0, nd >= 1), (H, nd >= 2)):
            ext = (0.25 if fixed else 1 / 6) * L1
            y1 = y0 + ext if y0 == 0 else y0 - ext
            ax.add_patch(FancyArrowPatch((W * 0.75, y0), (W * 0.75, y1), arrowstyle="-", color=red, lw=2))
            ax.text(W * 0.76, (y0 + y1) / 2, (t1 if fixed else "Ø8a200 ct") + " (trên)", color=red, fontsize=8,
                    rotation=90, va="center")
        if r.kieu == "Bản kê 4 cạnh":
            for x0, fixed in ((0, nn >= 1), (W, nn >= 2)):
                ext = (0.25 if fixed else 1 / 6) * L1
                x1 = x0 + ext if x0 == 0 else x0 - ext
                ax.add_patch(FancyArrowPatch((x0, H * 0.25), (x1, H * 0.25), arrowstyle="-", color=red, lw=2))
                ax.text((x0 + x1) / 2, H * 0.27, (t2 if fixed else "Ø8a200 ct") + " (trên)", color=red,
                        fontsize=8, ha="center", va="bottom")
        fig.suptitle(f"SÀN {inp.ten} – {r.kieu.upper()} {L1:g} × {L2:g} m, hs = {r.hs:.0f} mm", fontsize=10,
                     fontweight="bold")
    ax.annotate("", xy=(W, -0.14 * H), xytext=(0, -0.14 * H), arrowprops=dict(arrowstyle="<->", lw=0.8))
    ax.text(W / 2, -0.17 * H, f"L2 = {L2 * 1000:.0f}" if r.kieu != "Công-xôn" else f"{L2 * 1000:.0f}",
            ha="center", va="top", fontsize=8)
    ax.annotate("", xy=(-0.1 * W if W < 3 * H else -0.04 * W, H), xytext=(-0.1 * W if W < 3 * H else -0.04 * W, 0),
                arrowprops=dict(arrowstyle="<->", lw=0.8))
    ax.text((-0.12 if W < 3 * H else -0.05) * W, H / 2, f"L1 = {L1 * 1000:.0f}", ha="right", va="center",
            fontsize=8, rotation=90)
    ax.text(0, -0.26 * H, "Nét đậm: cạnh ngàm (liền ô sàn khác / ngàm công-xôn); nét đứt: cạnh khớp hoặc tự do. "
            "Xanh: thép lớp dưới; đỏ: thép lớp trên.", fontsize=7, color="#555", va="top")
    ax.set_xlim(-0.2 * W, 1.05 * W)
    ax.set_ylim(-0.35 * H, 1.1 * H)
    fig.set_layout_engine("constrained")
    return fig
