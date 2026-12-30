"""Chuẩn bị dữ liệu, huấn luyện/lưu/tải LSTM và dự đoán."""
import logging
import threading
from datetime import datetime, timedelta

import numpy as np
from PyQt5.QtCore import QObject, QThreadPool, pyqtSignal

from .. import config
from ..data import open_meteo
from ..system.worker import Worker
from .lstm_model import LSTMRegressor

log = logging.getLogger("ai")
W, H = config.WINDOW_HOURS, config.HORIZON_HOURS


def features(times, temps, mean, std):
    hours = np.array([t.hour for t in times]) * 2 * np.pi / 24
    return np.stack([(np.asarray(temps) - mean) / std, np.sin(hours), np.cos(hours)], axis=1)


def contiguous(series):
    return all(b[0] - a[0] == timedelta(hours=1) for a, b in zip(series, series[1:]))


def build_samples(series, mean, std):
    X, Y = [], []
    for i in range(len(series) - W - H + 1):
        part = series[i:i + W + H]
        if not contiguous(part):  # không nội suy dữ liệu thiếu
            continue
        times, values = zip(*part)
        X.append(features(times[:W], values[:W], mean, std))
        Y.append((np.array(values[W:]) - values[W - 1]) / std)
    return np.array(X), np.array(Y)


def train(series, should_stop=None, **fit_options):
    """Chia theo thời gian: 70% học, 15% dừng sớm, 15% kiểm thử (mô hình chưa thấy)."""
    if len(series) < config.MIN_TRAIN_POINTS:
        raise ValueError(f"Chưa đủ dữ liệu huấn luyện ({len(series)}/{config.MIN_TRAIN_POINTS} giờ)")
    a, b = int(len(series) * 0.70), int(len(series) * 0.85)
    values = np.array([v for _, v in series[:a]])
    mean, std = float(values.mean()), float(values.std())  # scaler chỉ từ tập học
    if std < 0.1:
        raise ValueError("Dữ liệu gần như không đổi, không thể huấn luyện")
    sets = [build_samples(part, mean, std) for part in (series[:a], series[a:b], series[b:])]
    if not all(len(x) for x, _ in sets):
        raise ValueError("Dữ liệu bị gián đoạn, không đủ cửa sổ liên tục")
    (X, Y), (X_val, Y_val), (X_test, Y_test) = sets
    model = LSTMRegressor(outputs=H)
    model.fit(X, Y, X_val, Y_val, should_stop=should_stop, **fit_options)
    error = (model.forward(X_test)[0] - Y_test) * std
    naive = Y_test * std  # sai số nếu giữ nguyên giá trị cuối
    return {"model": model, "mean": mean, "std": std, "trained_at": datetime.now(),
            "mae": float(np.mean(np.abs(error))), "rmse": float(np.sqrt(np.mean(error ** 2))),
            "baseline": float(np.mean(np.abs(naive)))}


METRICS = ("mean", "std", "mae", "rmse", "baseline")


def model_path(folder, name):
    return folder / f"lstm_{name}.npz"


def save(bundle, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, trained_at=bundle["trained_at"].isoformat(), window=W,
             **{k: bundle[k] for k in METRICS}, **bundle["model"].params)


def load(path):
    """Trả về None nếu không có, hỏng, khác cấu hình hoặc đã quá cũ."""
    try:
        with np.load(path, allow_pickle=False) as data:
            trained_at = datetime.fromisoformat(str(data["trained_at"]))
            if int(data["window"]) != W or data["c"].shape != (H,):
                return None
            if datetime.now() - trained_at > timedelta(days=config.MODEL_MAX_AGE_DAYS):
                return None
            model = LSTMRegressor(outputs=H)
            model.params = {k: data[k].copy() for k in ("W", "b", "V", "c")}
            return {"model": model, "trained_at": trained_at, **{k: float(data[k]) for k in METRICS}}
    except (OSError, KeyError, ValueError):
        return None


def predict(bundle, recent, name):
    recent = recent[-W:]
    if len(recent) < W or not contiguous(recent):
        raise ValueError(f"Cần {W} giờ dữ liệu liên tục")
    times, history = zip(*recent)
    X = features(times, history, bundle["mean"], bundle["std"])[None]
    values = history[-1] + bundle["model"].forward(X)[0][0] * bundle["std"]
    if not np.isfinite(values).all():
        raise ValueError("Kết quả dự đoán không hợp lệ")
    values = np.clip(values, *config.TARGETS[name]["range"])
    return {"origin": times[-1], "origin_value": history[-1],
            "times": [times[-1] + timedelta(hours=k + 1) for k in range(H)],
            "values": [float(v) for v in values],
            **{k: bundle[k] for k in ("mae", "rmse", "baseline")}}


class PredictionManager(QObject):
    started = pyqtSignal(bool)  # True nếu cần huấn luyện
    finished = pyqtSignal(dict)  # {"results": {tên: kết quả}, "errors": {tên: lý do}}

    def __init__(self, parent=None, folder=config.MODEL_DIR, fetcher=open_meteo.fetch_training_series):
        super().__init__(parent)
        self.folder, self.fetcher = folder, fetcher
        self._busy = False
        self._cancel = threading.Event()

    def request(self, recent):
        """recent = {tên: [(giờ, giá trị), ...]}"""
        if self._busy:
            return
        self._busy = True
        self.started.emit(any(load(model_path(self.folder, n)) is None for n in recent))
        worker = Worker(self._job, dict(recent))
        worker.signals.done.connect(self._on_done)
        worker.signals.failed.connect(
            lambda message: self._on_done({"results": {}, "errors": {n: message for n in recent}}))
        QThreadPool.globalInstance().start(worker)

    def _job(self, recent):
        report = {"results": {}, "errors": {}}
        for name, series in recent.items():
            try:  # một thông số lỗi không làm dừng các thông số khác
                report["results"][name] = self._predict_one(name, series)
            except Exception as exc:
                log.exception("Dự đoán %s thất bại", name)
                report["errors"][name] = str(exc)
        return report

    def _predict_one(self, name, recent):
        if self._cancel.is_set():
            raise RuntimeError("Đã hủy")
        path = model_path(self.folder, name)
        bundle = load(path)
        if bundle is None:
            bundle = train(self.fetcher(name), should_stop=self._cancel.is_set)
            save(bundle, path)
        log.info("%s: MAE=%.2f RMSE=%.2f baseline=%.2f", name, bundle["mae"], bundle["rmse"],
                 bundle["baseline"])
        if bundle["mae"] >= bundle["baseline"]:
            raise ValueError(f"Mô hình chưa đáng tin cậy (MAE {bundle['mae']:.2f} không tốt hơn "
                             f"đoán giữ nguyên {bundle['baseline']:.2f})")
        return predict(bundle, recent, name)

    def _on_done(self, report):
        self._busy = False
        self.finished.emit(report)

    def stop(self):
        self._cancel.set()
