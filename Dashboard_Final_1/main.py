"""Điểm khởi chạy: python main.py"""
import sys

from PyQt5 import QtWidgets
from PyQt5.QtCore import QThreadPool

from Dashboard import Ui_MainWindow
from modules.controller import DashboardController
from modules.system.logger import setup_logging


def main():
    setup_logging()
    app = QtWidgets.QApplication(sys.argv)
    window = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(window)
    controller = DashboardController(window, ui)
    app.aboutToQuit.connect(controller.shutdown)
    window.show()
    controller.start()
    code = app.exec_()
    QThreadPool.globalInstance().waitForDone(35_000)
    sys.exit(code)


if __name__ == "__main__":
    main()
