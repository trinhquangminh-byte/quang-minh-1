"""Điểm khởi động phần mềm DamBTCT."""
import os
import sys

os.environ.setdefault("QT_API", "pyside6")


def main():
    import matplotlib
    matplotlib.use("QtAgg")
    from PySide6.QtWidgets import QApplication

    from dambtct.gui.main_window import MainWindow, show_disclaimer_once

    app = QApplication(sys.argv)
    app.setApplicationName("DamBTCT")
    app.setStyle("Fusion")
    w = MainWindow()
    if not show_disclaimer_once(w):
        return 0
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
