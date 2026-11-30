"""Vẽ sơ đồ dầm, biểu đồ bao mômen, lực cắt và dạng võng (matplotlib, không dùng pyplot)."""
from __future__ import annotations

import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Polygon, Rectangle

C_M = "#c0392b"
C_V = "#2471a3"
C_W = "#7d3c98"
C_BEAM = "#555555"


def _supports(ax, res, y=0.0, size=0.25):
    st_x = [0.0]
    for sd in res.segments:
        st_x.append(st_x[-1] + sd.L)
    inp = res.inp
    n = len(st_x)
    for j, xj in enumerate(st_x):
        if j == 0 and inp.cx_trai.L > 0:
            continue
        if j == n - 1 and inp.cx_phai.L > 0:
            continue
        fixed = (j == 0 and inp.goi_trai == "ngam") or (j == n - 1 and inp.goi_phai == "ngam")
        if fixed:
            ax.add_patch(Rectangle((xj - (0.08 if j == 0 else 0), y - size), 0.08, 2 * size,
                                   color=C_BEAM, hatch="///", fill=False))
        else:
            ax.add_patch(Polygon([[xj, y], [xj - size * 0.6, y - size], [xj + size * 0.6, y - size]],
                                 closed=True, fc="white", ec=C_BEAM, lw=1.2))
    return st_x


def make_figure(res, figsize=(10, 9), dpi=100) -> Figure:
    fig = Figure(figsize=figsize, dpi=dpi)
    fig.set_layout_engine("constrained")
    axs = fig.subplots(4, 1, sharex=True, gridspec_kw={"height_ratios": [1.1, 2, 1.6, 1.2]})
    env = res.env
    x = env.x
    L = x[-1]

    # --- sơ đồ + tải
    ax = axs[0]
    ax.plot([0, L], [0, 0], color=C_BEAM, lw=4, solid_capstyle="butt")
    st_x = _supports(ax, res)
    qmax = max((sd.load.g_tt + sd.load.p_tt) for sd in res.segments) or 1
    direct = bool(res.inp.noi_luc)
    for sd, x0 in zip(res.segments, st_x):
        q = sd.load.g_tt + sd.load.p_tt
        if not direct:
            hq = 0.25 + 0.55 * q / qmax
            ax.add_patch(Rectangle((x0, 0.08), sd.L, hq, fc="#f5cba7", ec="#ca6f1e", lw=0.8, alpha=0.8))
            ax.text(x0 + sd.L * 0.25, 0.08 + hq / 2, f"q = {q:.1f} kN/m", ha="center", va="center", fontsize=8)
        ax.text(x0 + sd.L / 2, -0.32, f"{sd.ten}\nL = {sd.L:.2f} m", ha="center", va="top", fontsize=8)
    for pl in res.inp.point_loads:
        from ..core.engine import _seg_index_of_point
        i = _seg_index_of_point(res.inp, pl.nhip)
        if i is None:
            continue
        xp = st_x[i] + pl.a
        ax.annotate("", xy=(xp, 0.1), xytext=(xp, 1.05),
                    arrowprops=dict(arrowstyle="-|>", color="#922b21", lw=1.4))
        ax.text(xp + 0.05, 1.0, f" P = {pl.G + pl.P:.1f} kN (tc)", ha="left", va="top", fontsize=7,
                color="#922b21")
    ax.set_ylim(-0.9, 1.4)
    ax.set_yticks([])
    ax.set_title(f"{res.inp.ten}  –  tiết diện b×h = {res.b:.0f}×{res.h:.0f} mm, bê tông {res.inp.be_tong}, "
                 f"thép {res.inp.thep_doc}", fontsize=10)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)

    # --- mômen (dương vẽ phía dưới theo quy ước kết cấu VN)
    ax = axs[1]
    ax.fill_between(x, 0, env.M_max, color=C_M, alpha=0.18, lw=0)
    ax.fill_between(x, 0, env.M_min, color=C_M, alpha=0.18, lw=0)
    ax.plot(x, env.M_max, color=C_M, lw=1.4)
    ax.plot(x, env.M_min, color=C_M, lw=1.4, ls="--")
    ax.axhline(0, color="k", lw=0.8)
    ax.invert_yaxis()
    ax.set_ylabel("M (kN·m)")
    ax.set_title("Biểu đồ bao mômen (tính toán)", fontsize=9, loc="left")
    _label_extremes(ax, x, env.M_max, env.M_min, "{:.1f}")

    # --- lực cắt
    ax = axs[2]
    ax.fill_between(x, 0, env.V_max, color=C_V, alpha=0.15, lw=0)
    ax.fill_between(x, 0, env.V_min, color=C_V, alpha=0.15, lw=0)
    ax.plot(x, env.V_max, color=C_V, lw=1.3)
    ax.plot(x, env.V_min, color=C_V, lw=1.3, ls="--")
    ax.axhline(0, color="k", lw=0.8)
    ax.set_ylabel("Q (kN)")
    ax.set_title("Biểu đồ bao lực cắt (tính toán)", fontsize=9, loc="left")
    _label_extremes(ax, x, env.V_max, env.V_min, "{:.1f}")

    # --- độ võng
    ax = axs[3]
    seg_f = []
    for sd, x0 in zip(res.segments, st_x):
        seg_f.append((x0, sd))
    w = env.w_tc
    wmax = np.max(np.abs(w)) or 1
    fmax = max((sd.f for sd in res.segments), default=0) or 1
    ax.plot(x, -w / wmax * fmax * 1000, color=C_W, lw=1.4)
    ax.axhline(0, color="k", lw=0.8)
    for x0, sd in seg_f:
        ax.text(x0 + sd.L / 2, 0.02 * fmax * 1000, f"f = {sd.f*1000:.1f} / [{sd.f_lim*1000:.1f}] mm",
                ha="center", va="bottom", fontsize=8, color=C_W)
    ax.set_ylabel("Dạng võng")
    ax.set_yticks([])
    ax.set_xlabel("x (m)")
    ax.set_title("Dạng võng minh họa – f tính / [f] giới hạn (tải tiêu chuẩn, có xét nứt và từ biến)", fontsize=9, loc="left")
    for a in axs[1:]:
        a.grid(alpha=0.25)
        for xs in st_x:
            a.axvline(xs, color="#999", lw=0.6, ls=":")
    return fig


def _label_extremes(ax, x, ymax, ymin, fmt):
    for arr, va in ((ymax, "top"), (ymin, "bottom")):
        k = int(np.argmax(np.abs(arr)))
        if abs(arr[k]) > 1e-6:
            ax.annotate(fmt.format(arr[k]), (x[k], arr[k]), fontsize=8, ha="center",
                        xytext=(0, 4 if va == "bottom" else -10), textcoords="offset points")
    # đánh dấu cực trị cục bộ từng đoạn
    return ax
