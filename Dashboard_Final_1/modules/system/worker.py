"""Chạy tác vụ nặng ngoài luồng giao diện."""
import logging

from PyQt5.QtCore import QObject, QRunnable, pyqtSignal


class _Signals(QObject):
    done = pyqtSignal(object)
    failed = pyqtSignal(str)


class Worker(QRunnable):
    def __init__(self, func, *args):
        super().__init__()
        self.func, self.args = func, args
        self.signals = _Signals()

    def run(self):
        try:
            result = self.func(*self.args)
        except Exception as exc:  # báo lỗi về luồng giao diện
            logging.getLogger("worker").exception("Tác vụ nền thất bại")
            self._emit(self.signals.failed, str(exc))
        else:
            self._emit(self.signals.done, result)

    @staticmethod
    def _emit(signal, value):
        try:
            signal.emit(value)
        except RuntimeError:  # ứng dụng đang đóng
            pass
