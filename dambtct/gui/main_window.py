"""Giao diện chính – PySide6. Quản lý cả công trình: thông số chung, danh sách dầm, danh sách cột."""
from __future__ import annotations

import json
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QAction, QFont, QIcon, QImage, QKeySequence, QTextDocument
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QScrollArea, QSpinBox, QSplitter,
    QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QToolBar, QVBoxLayout, QWidget,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT

from ..core import datastore as ds
from ..core.project import (BeamRow, ColumnRow, Common, SlabRow, Project, make_column_rows, run_project,
                            sample_project)
from ..report import project_report as PR
from ..report import slab_report as SR
from ..report import summary as S
from ..report.drawing import make_rebar_figure, schedule_rows, shape_png
from ..report.plots import make_figure

# (thuộc tính, tiêu đề, kiểu)
BEAM_COLS = [("ten", "Tên dầm", "s"), ("loai", "Loại\n(chính/phụ)", "loai"),
             ("nhip", "Chiều dài nhịp L\n(m)", "s"),
             ("M_nhip", "M nhịp max\n(kN·m)", "s"), ("M_goi", "M gối max\n(kN·m, 0 nếu khớp)", "s"),
             ("Q", "Q max\n(kN)", "s"), ("b", "b (mm)\n0 = tự chọn", "f"), ("h", "h (mm)\n0 = tự chọn", "f"),
             ("so_luong", "Số\nlượng", "i"), ("ghi_chu", "Ghi chú", "s")]
SLAB_COLS = [("ten", "Tên ô sàn", "s"), ("L1", "L1 (m)\ncạnh ngắn", "f"), ("L2", "L2 (m)\ncạnh dài", "f"),
             ("loai", "Loại\n(thường/công-xôn)", "san"), ("ngam_dai", "Số cạnh dài\nngàm (0-2)", "i"),
             ("ngam_ngan", "Số cạnh ngắn\nngàm (0-2)", "i"), ("p_tc", "Hoạt tải tc\n(kN/m²)", "f"),
             ("g_them", "Tĩnh tải thêm\ntc (kN/m²)", "f"), ("hs", "hs (mm)\n0 = tự chọn", "f"),
             ("so_luong", "Số ô\ngiống nhau", "i"), ("ghi_chu", "Ghi chú", "s")]
COL_COLS = [("ten", "Tên cột", "s"), ("tang", "Tầng", "s"), ("H", "H tầng\n(m)", "f"), ("N", "N\n(kN)", "f"),
            ("Mx", "Mx\n(kN·m)", "f"), ("My", "My\n(kN·m)", "f"), ("b", "b (mm)\n0 = tự chọn", "f"),
            ("h", "h (mm)\n0 = tự chọn", "f"), ("so_luong", "Số\nlượng", "i")]


def dspin(val, lo, hi, step=0.05, dec=2, suffix=""):
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    w.setSingleStep(step)
    w.setValue(val)
    if suffix:
        w.setSuffix(" " + suffix)
    return w


def _fmt_cell(v, kind):
    if kind == "loai":
        return "phụ" if v == "phu" else "chính"
    if kind == "goi":
        return "ngàm" if v == "ngam" else "khớp"
    if kind == "san":
        return "công-xôn" if v == "cx" else "thường"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def _parse_cell(text, kind, where):
    t = (text or "").strip()
    if kind == "s":
        return t
    if kind == "loai":
        return "phu" if "ph" in t.lower() else "chinh"
    if kind == "goi":
        return "ngam" if "ng" in t.lower() else "khop"
    if kind == "san":
        return "cx" if t.lower().startswith("c") else "auto"
    t = t.replace(",", ".").replace(" ", "")
    if t == "":
        return 0 if kind == "i" else 0.0
    try:
        return int(round(float(t))) if kind == "i" else float(t)
    except ValueError:
        raise ValueError(f"{where}: giá trị '{text}' không phải số")


class PasteTable(QTableWidget):
    """Bảng hỗ trợ Ctrl+C / Ctrl+V từ Excel và phím Delete."""

    def __init__(self, cols, parent=None):
        super().__init__(0, len(cols), parent)
        self.cols = cols
        self.setHorizontalHeaderLabels([c[1] for c in cols])
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.horizontalHeader().setMinimumSectionSize(50)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setDefaultSectionSize(24)

    def keyPressEvent(self, ev):
        if ev.matches(QKeySequence.StandardKey.Paste):
            self.paste()
            return
        if ev.matches(QKeySequence.StandardKey.Copy):
            self.copy()
            return
        if ev.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and len(self.selectedIndexes()) > 1:
            for ix in self.selectedIndexes():
                self.setItem(ix.row(), ix.column(), QTableWidgetItem(""))
            return
        super().keyPressEvent(ev)

    def copy(self):
        idx = self.selectedIndexes()
        if not idx:
            return
        rows = sorted({i.row() for i in idx})
        cols = sorted({i.column() for i in idx})
        lines = []
        for r in rows:
            vals = []
            for c in cols:
                it = self.item(r, c)
                vals.append(it.text() if it else "")
            lines.append("\t".join(vals))
        QApplication.clipboard().setText("\n".join(lines))

    def paste(self):
        text = QApplication.clipboard().text()
        if not text:
            return
        lines = text.rstrip("\r\n").split("\n")
        r0 = max(self.currentRow(), 0)
        c0 = max(self.currentColumn(), 0)
        for i, line in enumerate(lines):
            r = r0 + i
            if r >= self.rowCount():
                self.insertRow(r)
            for j, val in enumerate(line.rstrip("\r").split("\t")):
                c = c0 + j
                if c < self.columnCount():
                    self.setItem(r, c, QTableWidgetItem(val.strip()))

    def set_rows(self, objs):
        self.setRowCount(0)
        for o in objs:
            r = self.rowCount()
            self.insertRow(r)
            for c, (k, _h, kind) in enumerate(self.cols):
                self.setItem(r, c, QTableWidgetItem(_fmt_cell(getattr(o, k), kind)))

    def get_rows(self, cls, label):
        out = []
        for r in range(self.rowCount()):
            texts = [(self.item(r, c).text() if self.item(r, c) else "") for c in range(self.columnCount())]
            if not any(t.strip() for t in texts):
                continue
            kw = {}
            for c, (k, h, kind) in enumerate(self.cols):
                kw[k] = _parse_cell(texts[c], kind, f"{label} dòng {r + 1}, cột “{h.splitlines()[0]}”")
            out.append(cls(**kw))
        return out


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.data = ds.Data()
        self.result = None
        self.project_path = None
        self.setWindowTitle(f"{ds.APP_NAME} {ds.APP_VERSION} – Tính dầm, cột, sàn BTCT theo TCVN 5574:2018 & TCVN 2737:2023")
        icon = Path(ds.resource_dir()).parent.parent / "assets" / "app.ico"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.resize(1500, 900)
        self._build_ui()
        self.load_project(sample_project())

    # ================================================================ UI
    def _build_ui(self):
        tb = QToolBar("Công cụ")
        tb.setMovable(False)
        self.addToolBar(tb)

        def act(text, slot, shortcut=None):
            a = QAction(text, self)
            a.triggered.connect(slot)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            tb.addAction(a)
            return a

        act("Mới", self.on_new, "Ctrl+N")
        act("Mở…", self.on_open, "Ctrl+O")
        act("Lưu", self.on_save, "Ctrl+S")
        act("Lưu thành…", self.on_save_as)
        tb.addSeparator()
        a = act("▶  TÍNH TOÀN BỘ (F5)", self.on_calc, "F5")
        f = QFont()
        f.setBold(True)
        a.setFont(f)
        tb.addSeparator()
        act("Xuất Excel", self.on_export_excel)
        act("Xuất Word", self.on_export_word)
        tb.addSeparator()
        act("Hướng dẫn nhập", self.on_help)
        act("Giới thiệu", self.on_about)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.setCentralWidget(split)

        self.in_tabs = QTabWidget()
        self.in_tabs.addTab(self._scroll(self._tab_common()), "1. Thông số chung")
        self.in_tabs.addTab(self._tab_beams(), "2. Danh sách dầm")
        self.in_tabs.addTab(self._tab_columns(), "3. Danh sách cột")
        self.in_tabs.addTab(self._tab_slabs(), "4. Danh sách sàn")
        split.addWidget(self.in_tabs)

        self.out_tabs = QTabWidget()
        self.sum_view = QTextBrowser()
        self.out_tabs.addTab(self.sum_view, "Tổng hợp")
        self.out_tabs.addTab(self._tab_detail(), "Chi tiết cấu kiện")
        split.addWidget(self.out_tabs)
        split.setSizes([700, 800])
        self.sum_view.setHtml(S.CSS + "<h2>Nhấn ▶ TÍNH TOÀN BỘ (F5) để tính tất cả dầm và cột.</h2>")
        self.statusBar().showMessage("Sẵn sàng")

    def _scroll(self, w):
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setWidget(w)
        return sa

    def _note(self, text):
        lb = QLabel(text)
        lb.setWordWrap(True)
        lb.setStyleSheet("color:#555")
        return lb

    # ---------------- thông số chung
    def _tab_common(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        g = QGroupBox("Công trình")
        f = QFormLayout(g)
        self.e_ten_ct = QLineEdit()
        f.addRow("Tên công trình:", self.e_ten_ct)
        self.s_so_tang = QSpinBox()
        self.s_so_tang.setRange(1, 80)
        self.s_cao_tang = dspin(3.4, 2.0, 8.0, 0.1, 2, "m")
        self.s_cao_tang_1 = dspin(3.9, 2.0, 10.0, 0.1, 2, "m")
        f.addRow("Số tầng:", self.s_so_tang)
        f.addRow("Chiều cao tầng điển hình:", self.s_cao_tang)
        f.addRow("Chiều cao tầng 1:", self.s_cao_tang_1)
        lay.addWidget(g)

        g = QGroupBox("Vật liệu (TCVN 5574:2018) – dùng chung cho dầm và cột")
        f = QFormLayout(g)
        self.c_bt = QComboBox()
        self.c_bt.addItems(list(self.data.tcvn5574["be_tong"].keys()))
        self.c_thep = QComboBox()
        self.c_thep.addItems(list(self.data.tcvn5574["cot_thep"].keys()))
        self.c_dai = QComboBox()
        self.c_dai.addItems(list(self.data.tcvn5574["cot_thep"].keys()))
        self.s_gb1 = dspin(0.9, 0.8, 1.0, 0.05, 2)
        self.s_cover_d = dspin(25, 15, 60, 5, 0, "mm")
        self.s_cover_c = dspin(25, 15, 60, 5, 0, "mm")
        f.addRow("Cấp độ bền bê tông:", self.c_bt)
        f.addRow("Thép dọc:", self.c_thep)
        f.addRow("Thép đai:", self.c_dai)
        f.addRow("Hệ số γb1:", self.s_gb1)
        f.addRow("Lớp bảo vệ dầm:", self.s_cover_d)
        f.addRow("Lớp bảo vệ cột:", self.s_cover_c)
        lay.addWidget(g)

        g = QGroupBox("Dầm")
        f = QFormLayout(g)
        self.k_co_san = QCheckBox("Dầm đổ liền khối với sàn (trừ chiều dày sàn khỏi khối lượng bê tông dầm)")
        self.s_hs = dspin(0.10, 0.0, 0.40, 0.01, 3, "m")
        self.s_cot = dspin(0.22, 0, 1.5, 0.01, 2, "m")
        self.k_kep = QCheckBox("Cho phép cốt kép (không tăng tiết diện khi αm > αR)")
        self.s_hstc = dspin(1.15, 1.0, 1.6, 0.01, 2)
        self.s_dh = dspin(0.7, 0.0, 1.0, 0.05, 2)
        f.addRow(self.k_co_san)
        f.addRow("Chiều dày sàn hs:", self.s_hs)
        f.addRow("Bề rộng cột/gối theo phương dầm:", self.s_cot)
        f.addRow("Hệ số quy M tính toán → tiêu chuẩn (nứt, võng):", self.s_hstc)
        f.addRow("Tỷ lệ mômen do tải dài hạn (nứt, võng):", self.s_dh)
        f.addRow(self.k_kep)
        lay.addWidget(g)

        g = QGroupBox("Sàn")
        f = QFormLayout(g)
        self.s_ght_san = dspin(1.2, 0, 10, 0.1, 2, "kN/m²")
        self.s_cover_s = dspin(15, 10, 40, 5, 0, "mm")
        self.s_bdam_san = dspin(0.22, 0.1, 1.0, 0.01, 2, "m")
        f.addRow("Lớp hoàn thiện, trần (tiêu chuẩn):", self.s_ght_san)
        f.addRow("Lớp bảo vệ sàn:", self.s_cover_s)
        f.addRow("Bề rộng dầm đỡ sàn:", self.s_bdam_san)
        lay.addWidget(g)

        g = QGroupBox("Cột")
        f = QFormLayout(g)
        self.s_psi = dspin(0.7, 0.5, 2.5, 0.05, 2)
        self.s_phiL = dspin(1.7, 1.0, 2.0, 0.05, 2)
        self.s_gom = QSpinBox()
        self.s_gom.setRange(1, 20)
        f.addRow("Hệ số chiều dài tính toán ψ (l0 = ψ·H):", self.s_psi)
        f.addRow("Hệ số φL (ảnh hưởng tải dài hạn, 1–2):", self.s_phiL)
        f.addRow("Đổi tiết diện cột mỗi … tầng:", self.s_gom)
        lay.addWidget(g)

        lay.addStretch()
        return w

    def _table_tab(self, table, help_text, label, extra=()):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(self._note(help_text))
        lay.addWidget(table, 1)
        hb = QHBoxLayout()
        for text, slot in tuple(extra) + (("+ Thêm dòng", lambda: self._add_row(table)),
                           ("⧉ Nhân bản dòng chọn", lambda: self._dup_rows(table)),
                           ("− Xóa dòng chọn", lambda: self._del_rows(table)),
                           ("Dán từ Excel (Ctrl+V)", table.paste)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            hb.addWidget(b)
        hb.addStretch()
        lay.addLayout(hb)
        return w

    def _tab_beams(self):
        self.t_beams = PasteTable(BEAM_COLS)
        for c, wd in enumerate([70, 70, 150, 110, 150, 90, 80, 80, 55, 140]):
            self.t_beams.setColumnWidth(c, wd)
        return self._table_tab(self.t_beams,
                               "Mỗi dòng là một dầm (hoặc một nhóm dầm giống nhau – nhập số lượng). "
                               "<b>Chiều dài nhịp</b>: nhập một số, ví dụ 6 (m). "
                               "<b>M nhịp, M gối, Q</b> là nội lực <b>tính toán lớn nhất</b> (lấy từ ETABS/SAP, đã gồm "
                               "trọng lượng bản thân), nhập số dương. M gối là mômen âm ở hai đầu dầm: nhập 0 nếu "
                               "gối khớp. b, h = 0 thì phần mềm tự chọn tiết diện. "
                               "Có thể copy cả bảng từ Excel và dán vào (Ctrl+V).",
                               "Dầm")

    def _tab_columns(self):
        self.t_cols = PasteTable(COL_COLS)
        for c, wd in enumerate([70, 60, 70, 80, 80, 80, 80, 80, 60]):
            self.t_cols.setColumnWidth(c, wd)
        w = self._table_tab(self.t_cols,
                            "Nhập <b>số tầng</b> và <b>chiều cao tầng</b> ở tab “1. Thông số chung”, rồi bấm "
                            "<b>+ Thêm cột (đủ các tầng)</b> – phần mềm tự tạo sẵn các dòng tầng cho cột đó; bạn chỉ "
                            "việc điền N, Mx, My của từng tầng (nội lực tính toán lấy từ ETABS, SAP…; N nén mang dấu "
                            "dương; Mx uốn theo cạnh h, My uốn theo cạnh b). Các dòng cùng tên được gom thành một "
                            "cột. Để b, h = 0 thì phần mềm tự chọn tiết diện.", "Cột",
                            extra=[("+ Thêm cột (đủ các tầng)", self._add_column),
                                   ("Cập nhật H tầng theo Thông số chung", self._update_heights)])
        return w

    def _tab_slabs(self):
        self.t_slabs = PasteTable(SLAB_COLS)
        for c, wd in enumerate([70, 70, 70, 100, 85, 85, 80, 90, 80, 70, 140]):
            self.t_slabs.setColumnWidth(c, wd)
        return self._table_tab(self.t_slabs,
                               "Mỗi dòng là một ô sàn (hoặc nhóm ô giống nhau – nhập số ô). <b>L1, L2</b>: kích thước "
                               "ô sàn tính tới tim dầm. <b>Số cạnh ngàm</b>: cạnh liền với ô sàn khác coi là ngàm, cạnh "
                               "tựa dầm biên coi là khớp (ô giữa nhà: 2 và 2; ô góc: 1 và 1). Phần mềm tự xác định "
                               "bản kê 4 cạnh (L2/L1 ≤ 2) hay bản dầm (L2/L1 > 2). <b>Công-xôn</b> (ban công, sê-nô): "
                               "L1 = chiều vươn, L2 = chiều dài mép ngàm. <b>Hoạt tải</b>: nhà ở 1,5; văn phòng 2,0; "
                               "ban công, hành lang 2,0–3,0 kN/m². <b>Tĩnh tải thêm</b>: tường xây trên sàn quy đổi, "
                               "thiết bị… (tiêu chuẩn).", "Sàn")

    def _add_column(self):
        name, ok = QInputDialog.getText(self, "Thêm cột", "Tên cột (vd C1):")
        if not ok or not name.strip():
            return
        c = self._collect_common()
        for r in make_column_rows(name.strip(), c):
            row = self.t_cols.rowCount()
            self.t_cols.insertRow(row)
            for j, (k, _h, kind) in enumerate(COL_COLS):
                self.t_cols.setItem(row, j, QTableWidgetItem(_fmt_cell(getattr(r, k), kind)))
        self.t_cols.setCurrentCell(self.t_cols.rowCount() - 1, 3)

    def _update_heights(self):
        c = self._collect_common()
        for r in range(self.t_cols.rowCount()):
            it = self.t_cols.item(r, 1)
            try:
                n = int((it.text() if it else "").strip())
            except ValueError:
                continue
            H = c.cao_tang_1 if (n == 1 and c.cao_tang_1 > 0) else c.cao_tang
            self.t_cols.setItem(r, 2, QTableWidgetItem(f"{H:g}"))

    def _add_row(self, t):
        r = t.rowCount()
        t.insertRow(r)
        if r > 0:
            for c in range(t.columnCount()):
                it = t.item(r - 1, c)
                t.setItem(r, c, QTableWidgetItem(it.text() if it else ""))
        t.setCurrentCell(r, 0)

    def _dup_rows(self, t):
        rows = sorted({i.row() for i in t.selectedIndexes()})
        for k, r in enumerate(rows):
            nr = rows[-1] + 1 + k
            t.insertRow(nr)
            for c in range(t.columnCount()):
                it = t.item(r, c)
                t.setItem(nr, c, QTableWidgetItem(it.text() if it else ""))

    def _del_rows(self, t):
        for r in sorted({i.row() for i in t.selectedIndexes()}, reverse=True):
            t.removeRow(r)

    # ---------------- chi tiết cấu kiện
    def _tab_detail(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        hb = QHBoxLayout()
        hb.addWidget(QLabel("Cấu kiện:"))
        self.c_member = QComboBox()
        self.c_member.setMinimumWidth(260)
        self.c_member.currentIndexChanged.connect(self.show_member)
        hb.addWidget(self.c_member)
        hb.addStretch()
        lay.addLayout(hb)
        self.detail_stack = QStackedWidget()
        # trang dầm
        self.beam_tabs = QTabWidget()
        self.beam_canvas_holder = QWidget()
        self.beam_canvas_layout = QVBoxLayout(self.beam_canvas_holder)
        self.beam_tabs.addTab(self.beam_canvas_holder, "Biểu đồ nội lực")
        self.beam_report = QTextBrowser()
        self.beam_tabs.addTab(self.beam_report, "Kết quả thiết kế")
        rb = QSplitter(Qt.Orientation.Vertical)
        self.rebar_scroll = QScrollArea()
        self.rebar_scroll.setWidgetResizable(True)
        rb.addWidget(self.rebar_scroll)
        self.schedule_view = QTextBrowser()
        rb.addWidget(self.schedule_view)
        rb.setSizes([520, 300])
        self.beam_tabs.addTab(rb, "Bố trí & thống kê thép")
        self.beam_qty = QTextBrowser()
        self.beam_tabs.addTab(self.beam_qty, "Khối lượng")
        # trang cột
        col_page = QSplitter(Qt.Orientation.Vertical)
        self.col_fig_holder = QWidget()
        self.col_fig_layout = QVBoxLayout(self.col_fig_holder)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setWidget(self.col_fig_holder)
        col_page.addWidget(sa)
        self.col_report = QTextBrowser()
        col_page.addWidget(self.col_report)
        col_page.setSizes([300, 500])
        self.detail_stack.addWidget(QLabel("Chưa có kết quả."))
        self.detail_stack.addWidget(self.beam_tabs)
        self.detail_stack.addWidget(col_page)
        # trang sàn
        slab_page = QSplitter(Qt.Orientation.Vertical)
        self.slab_fig_holder = QWidget()
        self.slab_fig_layout = QVBoxLayout(self.slab_fig_holder)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setWidget(self.slab_fig_holder)
        slab_page.addWidget(sa)
        self.slab_report = QTextBrowser()
        slab_page.addWidget(self.slab_report)
        slab_page.setSizes([380, 420])
        self.detail_stack.addWidget(slab_page)
        lay.addWidget(self.detail_stack, 1)
        return w

    # ================================================================ dữ liệu
    @staticmethod
    def _set_combo(c: QComboBox, val):
        i = c.findData(val)
        if i < 0:
            i = c.findText(str(val))
        if i >= 0:
            c.setCurrentIndex(i)

    def load_project(self, p: Project):
        c = p.common
        self.e_ten_ct.setText(c.ten_cong_trinh)
        self.c_bt.setCurrentText(c.be_tong)
        self.c_thep.setCurrentText(c.thep_doc)
        self.c_dai.setCurrentText(c.thep_dai)
        self.s_gb1.setValue(c.gamma_b1)
        self.s_cover_d.setValue(c.lop_bao_ve_dam)
        self.s_cover_c.setValue(c.lop_bao_ve_cot)
        self.k_co_san.setChecked(c.co_san)
        self.s_hs.setValue(c.hs)
        self.s_so_tang.setValue(c.so_tang)
        self.s_cao_tang.setValue(c.cao_tang)
        self.s_cao_tang_1.setValue(c.cao_tang_1)
        self.s_hstc.setValue(c.he_so_tc)
        self.s_dh.setValue(c.ty_le_dai_han)
        self.s_cot.setValue(c.cot_rong)
        self.k_kep.setChecked(c.cho_phep_cot_kep)
        self.s_psi.setValue(c.psi_cot)
        self.s_phiL.setValue(c.phi_L)
        self.s_gom.setValue(c.gom_tang)
        self.s_ght_san.setValue(c.g_hoan_thien_san)
        self.s_cover_s.setValue(c.lop_bao_ve_san)
        self.s_bdam_san.setValue(c.b_dam_san)
        self.t_beams.set_rows(p.beams)
        self.t_cols.set_rows(p.columns)
        self.t_slabs.set_rows(p.slabs)

    def _collect_common(self) -> Common:
        return Common(
            ten_cong_trinh=self.e_ten_ct.text().strip() or "Công trình", be_tong=self.c_bt.currentText(),
            thep_doc=self.c_thep.currentText(), thep_dai=self.c_dai.currentText(), gamma_b1=self.s_gb1.value(),
            lop_bao_ve_dam=self.s_cover_d.value(), lop_bao_ve_cot=self.s_cover_c.value(),
            cot_rong=self.s_cot.value(), hs=self.s_hs.value(), co_san=self.k_co_san.isChecked(),
            tinh_tiet_dien_T=False, cho_phep_cot_kep=self.k_kep.isChecked(),
            psi_cot=self.s_psi.value(),
            phi_L=self.s_phiL.value(), gom_tang=self.s_gom.value(), g_hoan_thien_san=self.s_ght_san.value(),
            lop_bao_ve_san=self.s_cover_s.value(), b_dam_san=self.s_bdam_san.value(), so_tang=self.s_so_tang.value(),
            cao_tang=self.s_cao_tang.value(), cao_tang_1=self.s_cao_tang_1.value(),
            he_so_tc=self.s_hstc.value(), ty_le_dai_han=self.s_dh.value())

    def collect_project(self) -> Project:
        c = self._collect_common()
        beams = self.t_beams.get_rows(BeamRow, "Bảng dầm")
        for b in beams:
            b.so_luong = max(b.so_luong, 1)
        cols = self.t_cols.get_rows(ColumnRow, "Bảng cột")
        for x in cols:
            x.so_luong = max(x.so_luong, 1)
        slabs = self.t_slabs.get_rows(SlabRow, "Bảng sàn")
        for x in slabs:
            x.so_luong = max(x.so_luong, 1)
            if x.L1 <= 0 or x.L2 <= 0:
                raise ValueError(f"Bảng sàn – ô {x.ten}: L1, L2 phải > 0")
        return Project(c, beams, cols, slabs)

    # ================================================================ tính & hiển thị
    def on_calc(self):
        try:
            p = self.collect_project()
            if not p.beams and not p.columns:
                QMessageBox.information(self, "Chưa có dữ liệu", "Hãy nhập ít nhất một dầm hoặc một cột.")
                return
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                self.result = run_project(p, self.data)
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as e:
            QMessageBox.critical(self, "Lỗi tính toán", f"{e}\n\n{traceback.format_exc(limit=3)}")
            return
        r = self.result
        self.sum_view.setHtml(PR.html_summary(r))
        self.c_member.blockSignals(True)
        self.c_member.clear()
        for i, b in enumerate(r.beams):
            self.c_member.addItem(f"Dầm {b.inp.ten}  ({b.b:.0f}×{b.h:.0f}){'' if b.ok else '  ⚠'}", ("b", i))
        for i, c in enumerate(r.columns):
            self.c_member.addItem(f"Cột {c.inp.ten}{'' if c.ok else '  ⚠'}", ("c", i))
        for i, x in enumerate(r.slabs):
            self.c_member.addItem(f"Sàn {x.inp.ten}  (hs {x.hs:.0f}){'' if x.ok else '  ⚠'}", ("s", i))
        self.c_member.blockSignals(False)
        self.show_member()
        self.out_tabs.setCurrentIndex(0)
        n_bad = sum(1 for b in r.beams if not b.ok) + sum(1 for c in r.columns if not c.ok) + \
            sum(1 for x in r.slabs if not x.ok)
        self.statusBar().showMessage(
            f"Đã tính {len(r.beams)} dầm, {len(r.columns)} cột, {len(r.slabs)} ô sàn – {n_bad} chưa đạt, "
            f"{len(r.errors)} lỗi dữ liệu | Bê tông {S.fmt(r.V_dam + r.V_cot + r.V_san, 2)} m³ | "
            f"Ván khuôn {S.fmt(r.S_dam + r.S_cot + r.S_san, 1)} m²")
        if r.errors:
            QMessageBox.warning(self, "Lỗi dữ liệu", "\n".join(f"{e.loai} {e.ten}: {e.loi}" for e in r.errors))

    def show_member(self):
        if not self.result or self.c_member.currentIndex() < 0:
            self.detail_stack.setCurrentIndex(0)
            return
        kind, i = self.c_member.currentData()
        if kind == "b":
            self.show_beam(self.result.beams[i])
            self.detail_stack.setCurrentIndex(1)
        elif kind == "c":
            self.show_column(self.result.columns[i])
            self.detail_stack.setCurrentIndex(2)
        else:
            self.show_slab(self.result.slabs[i])
            self.detail_stack.setCurrentIndex(3)

    @staticmethod
    def _clear(layout):
        while layout.count():
            it = layout.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def show_beam(self, r):
        self._clear(self.beam_canvas_layout)
        canvas = FigureCanvasQTAgg(make_figure(r))
        self.beam_canvas_layout.addWidget(NavigationToolbar2QT(canvas, self.beam_canvas_holder))
        self.beam_canvas_layout.addWidget(canvas)
        canvas.draw()
        self.beam_report.setHtml(S.html_report(r))
        # bố trí thép
        holder = QWidget()
        lay = QVBoxLayout(holder)
        fig = make_rebar_figure(r)
        cv = FigureCanvasQTAgg(fig)
        cv.setMinimumHeight(int(fig.get_figheight() * 70))
        cv.setMinimumWidth(int(fig.get_figwidth() * 62))
        lay.addWidget(NavigationToolbar2QT(cv, holder))
        lay.addWidget(cv)
        self.rebar_scroll.setWidget(holder)
        cv.draw()
        doc = self.schedule_view.document()
        body = ""
        rows = schedule_rows(r)
        for x in rows:
            name = f"shape_{id(r)}_{x['so_hieu']}.png"
            doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), QImage.fromData(shape_png(x["mark"], dpi=80)))
            body += (f"<tr><td align='center'><b>{x['so_hieu']}</b></td><td><img src='{name}'><br>"
                     f"<span class='note'>{S.escape(x['vi_tri'])}</span></td><td>Ø{x['d']}</td>"
                     f"<td>{x['dai_1']:.0f}</td><td>{x['sl_ck']}</td><td>{x['tong_sl']}</td>"
                     f"<td>{S.fmt(x['tong_dai'], 2)}</td><td>{S.fmt(x['kg'], 2)}</td>"
                     f"<td class='note'>{S.escape(x['ghi_chu'])}</td></tr>")
        head = "".join(f"<th>{t}</th>" for t in ["SH", "Hình dạng – kích thước (mm)", "Ø", "Dài 1 thanh (mm)",
                                                 "SL/1 CK", "Tổng SL", "Tổng dài (m)", "KL (kg)", "Ghi chú"])
        notes = "".join(f"<li>{S.escape(n)}</li>" for n in r.detail.notes) if r.detail else ""
        self.schedule_view.setHtml(
            S.CSS + f"<h2>Bảng thống kê cốt thép – {S.escape(r.inp.ten)} (×{r.inp.so_dam_giong_nhau})</h2>"
            f"<table><tr>{head}</tr>{body}<tr><td></td><td><b>TỔNG</b></td><td colspan='5'></td>"
            f"<td><b>{S.fmt(sum(x['kg'] for x in rows), 2)}</b></td><td></td></tr></table><ul class='note'>{notes}</ul>")
        # khối lượng
        h = [S.CSS, "<h2>Khối lượng</h2>",
             S._table(["Hạng mục", "Diễn giải", "Đơn vị", "Khối lượng"],
                      [[q.hang_muc, q.dien_giai, q.don_vi, S.fmt(q.kl, 3)] for q in r.concrete + r.formwork]
                      + [[f"Cốt thép {k}", "theo bảng thống kê thép", "kg", S.fmt(v, 1)]
                         for k, v in r.steel_by_group().items() if v > 0])]
        self.beam_qty.setHtml("".join(h))

    def show_slab(self, x):
        self._clear(self.slab_fig_layout)
        fig = SR.slab_figure(x)
        cv = FigureCanvasQTAgg(fig)
        cv.setMinimumHeight(int(fig.get_figheight() * 70))
        cv.setMinimumWidth(int(fig.get_figwidth() * 70))
        self.slab_fig_layout.addWidget(NavigationToolbar2QT(cv, self.slab_fig_holder))
        self.slab_fig_layout.addWidget(cv)
        cv.draw()
        self.slab_report.setHtml(SR.html_slab(x, self.result.project.common))

    def show_column(self, c):
        self._clear(self.col_fig_layout)
        fig = PR.column_figure(c, self.result.project.common.lop_bao_ve_cot)
        cv = FigureCanvasQTAgg(fig)
        cv.setMinimumHeight(int(fig.get_figheight() * 80))
        cv.setMinimumWidth(int(fig.get_figwidth() * 80))
        self.col_fig_layout.addWidget(cv)
        cv.draw()
        self.col_report.setHtml(PR.html_column(c, self.result.project.common))

    # ================================================================ file
    def on_new(self):
        if QMessageBox.question(self, "Dự án mới", "Xóa dữ liệu hiện tại và tạo dự án trống?") != QMessageBox.StandardButton.Yes:
            return
        self.project_path = None
        self.load_project(Project(beams=[BeamRow()], columns=[], slabs=[SlabRow()]))
        self.result = None

    def on_open(self):
        p, _ = QFileDialog.getOpenFileName(self, "Mở dự án", "", "Dự án DamBTCT (*.btct.json *.dam.json *.json)")
        if not p:
            return
        try:
            self.load_project(Project.from_dict(json.loads(Path(p).read_text(encoding="utf-8"))))
            self.project_path = p if p.endswith(".btct.json") else None
            self.on_calc()
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", f"Không mở được file:\n{e}")

    def on_save(self):
        if not self.project_path:
            return self.on_save_as()
        try:
            Path(self.project_path).write_text(json.dumps(self.collect_project().to_dict(), ensure_ascii=False,
                                                          indent=2), encoding="utf-8")
            self.statusBar().showMessage("Đã lưu " + self.project_path, 5000)
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", str(e))

    def on_save_as(self):
        p, _ = QFileDialog.getSaveFileName(self, "Lưu dự án", (self.e_ten_ct.text() or "cong_trinh") + ".btct.json",
                                           "Dự án DamBTCT (*.btct.json)")
        if p:
            if not p.endswith(".btct.json"):
                p = p.removesuffix(".json") + ".btct.json"
            self.project_path = p
            self.on_save()

    def _need_result(self):
        if self.result is None:
            self.on_calc()
        return self.result is not None

    def on_export_excel(self):
        if not self._need_result():
            return
        p, _ = QFileDialog.getSaveFileName(self, "Xuất Excel", f"{self.result.project.common.ten_cong_trinh}.xlsx",
                                           "Excel (*.xlsx)")
        if p:
            try:
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                PR.export_project_excel(self.result, p)
                self.statusBar().showMessage("Đã xuất " + p, 6000)
            except Exception as e:
                QMessageBox.critical(self, "Lỗi", str(e))
            finally:
                QApplication.restoreOverrideCursor()

    def on_export_word(self):
        if not self._need_result():
            return
        p, _ = QFileDialog.getSaveFileName(self, "Xuất thuyết minh Word",
                                           f"Thuyet minh {self.result.project.common.ten_cong_trinh}.docx",
                                           "Word (*.docx)")
        if p:
            try:
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                PR.export_project_word(self.result, p)
                self.statusBar().showMessage("Đã xuất " + p, 6000)
            except Exception as e:
                QMessageBox.critical(self, "Lỗi", str(e))
            finally:
                QApplication.restoreOverrideCursor()

    def on_help(self):
        QMessageBox.information(self, "Hướng dẫn nhập", (
            "1. Thông số chung: vật liệu, số tầng, chiều cao tầng… khai báo 1 lần cho cả công trình.\n\n"
            "2. Danh sách dầm – mỗi dòng 1 dầm, chỉ nhập chiều dài nhịp và nội lực tính toán:\n"
            "   • Chiều dài nhịp: nhập một số (m), ví dụ 6\n"
            "   • M nhịp, M gối (nhập số dương, kN·m), Q (kN): lấy giá trị lớn nhất từ ETABS/SAP.\n"
            "     M gối là mômen âm ở hai đầu dầm, nhập 0 nếu gối khớp.\n"
            "   • b, h = 0: phần mềm tự chọn tiết diện\n\n"
            "3. Danh sách cột: bấm “+ Thêm cột (đủ các tầng)” rồi điền N, Mx, My từng tầng (nội lực tính toán).\n\n"
            "4. Danh sách sàn – mỗi dòng 1 ô sàn: L1, L2 (m), số cạnh dài/ngắn ngàm (cạnh liền ô khác = ngàm), "
            "hoạt tải; công-xôn: ghi loại “công-xôn”, L1 = chiều vươn.\n\n"
            "Có thể soạn bảng trong Excel, bôi đen rồi Ctrl+C, chọn ô đầu tiên trong bảng và Ctrl+V."))

    def on_about(self):
        QMessageBox.about(self, "Giới thiệu",
                          f"<b>{ds.APP_NAME} {ds.APP_VERSION}</b><br>Phần mềm miễn phí tính dầm, cột, sàn bê tông cốt thép."
                          "<br>Tiêu chuẩn: TCVN 5574:2018, TCVN 2737:2023.<br>"
                          "Giấy phép mã nguồn: MIT.<br><br>" + S.DISCLAIMER)


def show_disclaimer_once(parent):
    if ds.settings_get("da_dong_y", False):
        return True
    box = QMessageBox(parent)
    box.setWindowTitle("Điều khoản sử dụng")
    box.setIcon(QMessageBox.Icon.Information)
    box.setText("<b>Lưu ý trước khi sử dụng</b>")
    box.setInformativeText(S.DISCLAIMER + "\n\nBạn đồng ý với điều khoản này?")
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    box.button(QMessageBox.StandardButton.Yes).setText("Tôi đồng ý")
    box.button(QMessageBox.StandardButton.No).setText("Thoát")
    if box.exec() == QMessageBox.StandardButton.Yes:
        ds.settings_set("da_dong_y", True)
        return True
    return False
