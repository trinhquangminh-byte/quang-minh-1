"""Bản vẽ bố trí cốt thép: mặt dọc dầm, các mặt cắt ngang và hình dạng thanh thép."""
from __future__ import annotations

import io
import math

from matplotlib.figure import Figure
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

C_CONC = "#5d6d7e"
C_BAR = "#c0392b"
C_BAR2 = "#1f618d"
C_STIR = "#27ae60"
C_COL = "#d5d8dc"
def _y_of(lop, d, h, cover, ds=8.0, extra=False):
    if lop == "duoi":
        y = cover + ds + d / 2
    elif lop == "duoi2":
        y = cover + ds + d * 1.5 + 25
    elif lop == "tren":
        y = h - cover - ds - d / 2 - (14 if extra else 0)
    elif lop == "tren2":
        y = h - cover - ds - d * 1.5 - 25
    else:
        y = h / 2
    return y


def make_rebar_figure(res, figsize=(16, 10.5), dpi=100) -> Figure:
    det = res.detail
    inp = res.inp
    b, h = res.b, res.h
    cover = inp.lop_bao_ve
    col = inp.cot_rong * 1000
    secs = det.sections
    ncs = max(len(secs), 1)
    per_row = min(ncs, 6)
    nrows = math.ceil(ncs / per_row)

    fig = Figure(figsize=(figsize[0], figsize[1] + 4.2 * (nrows - 1)), dpi=dpi)
    gs = fig.add_gridspec(1 + nrows, per_row, height_ratios=[2.0] + [1.75] * nrows, hspace=0.12, wspace=0.15,
                          left=0.03, right=0.99, top=0.95, bottom=0.03)
    ax = fig.add_subplot(gs[0, :])

    Lt = det.x_right - det.x_left
    V = (Lt / 7.0) / (h / 1000.0)            # hệ số phóng đại chiều đứng
    def Y(mm):
        return mm / 1000.0 * V

    # dầm + sàn
    ax.add_patch(Rectangle((det.x_left, 0), Lt, Y(h), fc="#fbfcfc", ec=C_CONC, lw=1.4, zorder=1))
    if inp.co_san and inp.hs > 0:
        ax.add_patch(Rectangle((det.x_left, Y(h - inp.hs * 1000)), Lt, Y(inp.hs * 1000), fc="#eaeded",
                               ec="none", zorder=0.5))
        ax.plot([det.x_left, det.x_right], [Y(h - inp.hs * 1000)] * 2, color=C_CONC, lw=0.6, ls="--")
    # cột
    xs = det.x_sup
    n = len(xs)
    for j, xj in enumerate(xs):
        if (j == 0 and inp.cx_trai.L > 0) or (j == n - 1 and inp.cx_phai.L > 0):
            continue
        for y0, hh in ((-0.55 * h, 0.55 * h), (h, 0.45 * h)):
            ax.add_patch(Rectangle((xj - col / 2000, Y(y0)), col / 1000, Y(hh), fc=C_COL, ec=C_CONC, lw=0.8,
                                   hatch="//", zorder=0.8))
        ax.plot([xj, xj], [Y(-0.62 * h), Y(1.52 * h)], color="#7f8c8d", lw=0.6, ls="-.")

    # cốt đai
    for z in det.zones:
        cnt = int(math.floor((z.x1 - z.x0) * 1000 / z.s + 1e-9))
        for i in range(cnt + 1):
            xx = z.x0 + i * z.s / 1000
            ax.plot([xx, xx], [Y(cover), Y(h - cover)], color=C_STIR, lw=0.7, zorder=2)
        ax.text((z.x0 + z.x1) / 2, Y(-0.13 * h), f"Ø{z.d}a{z.s}", ha="center", va="top", fontsize=7.5,
                color=C_STIR)
        ax.plot([z.x0, z.x0], [Y(-0.03 * h), Y(-0.16 * h)], color=C_STIR, lw=0.5)
        ax.plot([z.x1, z.x1], [Y(-0.03 * h), Y(-0.16 * h)], color=C_STIR, lw=0.5)

    # thép dọc
    top_slots, bot_slots = [], []
    first_top = True
    for m in det.marks:
        if m.loai != "doc":
            continue
        extra = m.lop == "tren" and not first_top
        if m.lop == "tren":
            first_top = False
        y = Y(_y_of(m.lop, m.d, h, cover, extra=extra))
        colr = C_BAR if m.lop.startswith("tren") else (C_BAR2 if m.lop.startswith("duoi") else "#7d3c98")
        lw = 1.2 + m.d / 14
        ax.plot([m.x0, m.x1], [y, y], color=colr, lw=lw, solid_capstyle="butt", zorder=3)
        hk = Y(min(hook_mm(m), 0.6 * h))
        for side, hd in ((m.x0, m.hook_trai), (m.x1, m.hook_phai)):
            if hd == "D":
                ax.plot([side, side], [y, y - hk], color=colr, lw=lw, zorder=3)
            elif hd == "U":
                ax.plot([side, side], [y, y + hk], color=colr, lw=lw, zorder=3)
        # nhãn
        top = m.lop.startswith("tren") or m.lop == "giua"
        slots = top_slots if top else bot_slots
        lvl = 0
        while any(not (m.x1 < a - 0.3 or m.x0 > bb + 0.3) and lv == lvl for a, bb, lv in slots):
            lvl += 1
        slots.append((m.x0, m.x1, lvl))
        xm = (m.x0 + m.x1) / 2
        if top:
            yt = Y(h * (1.12 + 0.17 * lvl)) if m.lop != "giua" else Y(h * (1.12 + 0.17 * lvl))
            va = "bottom"
        else:
            yt = Y(-h * (0.36 + 0.17 * lvl))
            va = "top"
        txt = f"{m.ky_hieu()}  L={m.dai_1_mm:.0f}"
        ax.annotate(txt, xy=(xm, y), xytext=(xm, yt), ha="left", va=va, fontsize=8, color=colr,
                    arrowprops=dict(arrowstyle="-", color=colr, lw=0.5), zorder=4)
        ax.annotate(f"{m.so_hieu}", xy=(xm, yt), xytext=(-9, 0), textcoords="offset points", ha="center",
                    va=va, fontsize=7.5, color=colr, zorder=5,
                    bbox=dict(boxstyle="circle,pad=0.18", fc="white", ec=colr, lw=0.8))

    # mặt cắt
    for cs in secs:
        for yy, va in ((Y(1.6 * h), "bottom"), (Y(-0.75 * h - 0.17 * h * 2), "top")):
            ax.text(cs.x, yy, cs.ten.split("-")[0], ha="center", va=va, fontsize=9, fontweight="bold")
        ax.plot([cs.x, cs.x], [Y(1.25 * h), Y(1.58 * h)], color="k", lw=1.2)
        ax.plot([cs.x, cs.x], [Y(-0.7 * h - 0.34 * h), Y(-0.72 * h - 0.34 * h - 0.2 * h)], color="k", lw=1.2)

    # kích thước nhịp
    ydim = Y(-1.45 * h)
    for j in range(n - 1):
        x0, x1 = xs[j], xs[j + 1]
        ax.annotate("", xy=(x0, ydim), xytext=(x1, ydim), arrowprops=dict(arrowstyle="<->", lw=0.7))
        ax.text((x0 + x1) / 2, ydim - Y(0.04 * h), f"{(x1 - x0) * 1000:.0f}", ha="center", va="top", fontsize=8)
    ax.set_xlim(det.x_left - 0.4, det.x_right + 0.4)
    ax.set_ylim(Y(-1.65 * h), Y(1.9 * h))
    ax.set_aspect("auto")
    ax.axis("off")
    ax.set_title(f"BỐ TRÍ CỐT THÉP {inp.ten.upper()}  –  b×h = {b:.0f}×{h:.0f}  (mặt dọc phóng đại chiều đứng)",
                 fontsize=11, fontweight="bold")

    # các mặt cắt
    for i, cs in enumerate(secs):
        r, c = divmod(i, per_row)
        a2 = fig.add_subplot(gs[1 + r, c])
        draw_section(a2, res, cs)
    return fig


def hook_mm(m) -> float:
    for dirn, L in m.segments:
        if dirn in ("U", "D"):
            return L
    return 0.0


def _layer_positions(groups, b, cover, ds):
    """groups: [(n, d)] cùng một lớp → danh sách (x, d), thanh lớn đặt ở góc."""
    bars = []
    for nn, d in groups:
        bars += [d] * nn
    if not bars:
        return []
    bars.sort(reverse=True)
    n = len(bars)
    order = [bars[0], bars[1]] + bars[2:] if n >= 2 else bars
    corners = order[:2]
    rest = order[2:]
    seq = [corners[0]] + rest + ([corners[1]] if n >= 2 else [])
    x0 = cover + ds + seq[0] / 2
    x1 = b - cover - ds - seq[-1] / 2
    if n == 1:
        return [(b / 2, seq[0])]
    return [(x0 + (x1 - x0) * k / (n - 1), d) for k, d in enumerate(seq)]


def draw_section(ax, res, cs):
    inp = res.inp
    b, h = res.b, res.h
    cover = inp.lop_bao_ve
    ds = cs.dai.d if cs.dai else 8
    ax.set_aspect("equal")
    ax.axis("off")
    ext = 0.35 * b
    if inp.co_san and inp.hs > 0:
        hs = inp.hs * 1000
        ax.add_patch(Rectangle((-ext, h - hs), b + 2 * ext, hs, fc="#eaeded", ec=C_CONC, lw=0.8, ls="--"))
    ax.add_patch(Rectangle((0, 0), b, h, fc="#fbfcfc", ec=C_CONC, lw=1.4))
    ax.add_patch(FancyBboxPatch((cover + ds / 2, cover + ds / 2), b - 2 * cover - ds, h - 2 * cover - ds,
                                boxstyle=f"round,pad=0,rounding_size={2.5 * ds}", fc="none", ec=C_STIR, lw=1.3))
    if cs.dai and cs.dai.nhanh == 4:
        bi2 = (b - 2 * cover) / 3 + ds
        xm = b / 2 - bi2 / 2
        ax.add_patch(Rectangle((xm, cover + ds / 2), bi2, h - 2 * cover - ds, fc="none", ec=C_STIR, lw=1.0))

    def layer(groups, y_of):
        for lay in (1, 2):
            gg = [(n_, d_) for (n_, d_, l_) in groups if l_ == lay]
            for x, d in _layer_positions(gg, b, cover, ds):
                ax.add_patch(Circle((x, y_of(lay, d)), d / 2, fc=C_BAR, ec="k", lw=0.4))

    layer(cs.tren, lambda lay, d: h - cover - ds - d / 2 - (0 if lay == 1 else d + 25))
    layer(cs.duoi, lambda lay, d: cover + ds + d / 2 + (0 if lay == 1 else d + 25))
    if cs.giua:
        for k in range(1, cs.giua + 1):
            y = cover + (h - 2 * cover) * k / (cs.giua + 1)
            for x in (cover + ds + 6, b - cover - ds - 6):
                ax.add_patch(Circle((x, y), 6, fc="#7d3c98", ec="k", lw=0.4))
            ax.plot([cover + ds / 2, b - cover - ds / 2], [y, y], color=C_STIR, lw=0.7)

    def txt(groups):
        return " + ".join(f"{n_}Ø{d_}" for n_, d_, _ in groups) or "—"

    ax.text(b / 2, h + 0.12 * h + (inp.hs * 1000 if inp.co_san else 0) * 0.2, f"MẶT CẮT {cs.ten}",
            ha="center", va="bottom", fontsize=9, fontweight="bold")
    lines = [cs.ghi_chu, f"Trên: {txt(cs.tren)}", f"Dưới: {txt(cs.duoi)}"]
    if cs.dai:
        lines.append(f"Đai: Ø{cs.dai.d}a{cs.dai.s} ({cs.dai.nhanh} nhánh)")
    if cs.giua:
        lines.append(f"Cốt giá: {2 * cs.giua}Ø12")
    ax.text(b / 2, -0.06 * h, "\n".join(lines), ha="center", va="top", fontsize=7.5)
    ax.text(b / 2, h * 0.5, f"{h:.0f}", ha="center", va="center", fontsize=6.5, color="#aab7b8", rotation=90)
    ax.set_xlim(-ext - 10, b + ext + 10)
    ax.set_ylim(-0.62 * h, h * 1.22)


# ---------------------------------------------------------------- hình dạng thanh
def shape_figure(m, w=2.6, hgt=0.75, dpi=110) -> Figure:
    fig = Figure(figsize=(w, hgt), dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    colr = "#922b21"
    if m.loai == "dai":
        x0, y0, ww, hh = 0.32, 0.12, 0.36 * min(m.dai_w / max(m.dai_h, 1), 1.6), 0.72
        ax.add_patch(Rectangle((x0, y0), ww, hh, fc="none", ec=colr, lw=1.6))
        k = 0.55 * ww
        ax.plot([x0, x0 + k], [y0 + hh, y0 + hh - k * 2.2], color=colr, lw=1.3)
        ax.plot([x0, x0 + k * 1.1], [y0 + hh, y0 + hh - k * 1.2], color=colr, lw=1.3)
        ax.text(x0 + ww / 2, y0 - 0.02, f"{m.dai_w:.0f}", ha="center", va="top", fontsize=7)
        ax.text(x0 - 0.03, y0 + hh / 2, f"{m.dai_h:.0f}", ha="right", va="center", fontsize=7)
    elif m.loai == "dai_c":
        ax.plot([0.15, 0.85], [0.45, 0.45], color=colr, lw=1.6)
        for xx, s in ((0.15, 1), (0.85, -1)):
            ax.plot([xx, xx + s * 0.08], [0.45, 0.7], color=colr, lw=1.4)
        ax.text(0.5, 0.4, f"{m.dai_w:.0f}", ha="center", va="top", fontsize=7)
    else:
        hk = 0.38
        y = 0.55
        segs = m.segments
        xa, xb = 0.08, 0.92
        ax.plot([xa, xb], [y, y], color=colr, lw=1.8)
        Lr = next((L for dirn, L in segs if dirn == "R"), 0)
        ax.text(0.5, y + 0.05, f"{Lr:.0f}", ha="center", va="bottom", fontsize=7.5)
        if segs and segs[0][0] in ("U", "D"):
            s = 1 if segs[0][0] == "U" else -1
            ax.plot([xa, xa], [y, y + s * hk], color=colr, lw=1.8)
            ax.text(xa + 0.02, y + s * hk / 2, f"{segs[0][1]:.0f}", ha="left", va="center", fontsize=7)
        if len(segs) > 1 and segs[-1][0] in ("U", "D"):
            s = 1 if segs[-1][0] == "U" else -1
            ax.plot([xb, xb], [y, y + s * hk], color=colr, lw=1.8)
            ax.text(xb - 0.02, y + s * hk / 2, f"{segs[-1][1]:.0f}", ha="right", va="center", fontsize=7)
        if m.noi_chong:
            ax.text(0.5, 0.08, f"nối {m.noi_chong} chỗ, Ll={m.lap_mm:.0f}", ha="center", va="bottom",
                    fontsize=6.5, color="#7b7d7d")
    return fig


def shape_png(m, dpi=110) -> bytes:
    fig = shape_figure(m, dpi=dpi)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi)
    return buf.getvalue()


def figure_png(fig, dpi=150) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi)
    return buf.getvalue()


def schedule_rows(res):
    """Bảng thống kê thép: một dòng cho mỗi số hiệu."""
    n_beam = max(int(res.inp.so_dam_giong_nhau), 1)
    rows = []
    for m in res.detail.marks:
        L = m.dai_1_mm
        tong_sl = m.so_luong * n_beam
        tong_dai = L / 1000 * tong_sl
        rows.append(dict(mark=m, so_hieu=m.so_hieu, vi_tri=m.vi_tri, d=m.d, dai_1=L, sl_ck=m.so_luong,
                         tong_sl=tong_sl, tong_dai=tong_dai, kg=tong_dai * m.kg_per_m, ghi_chu=m.ghi_chu))
    return rows
