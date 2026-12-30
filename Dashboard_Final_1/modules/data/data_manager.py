"""Điều phối việc cập nhật dữ liệu và lưu lịch sử SQLite."""
import logging
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

from PyQt5.QtCore import QObject, QThreadPool, QTimer, pyqtSignal

from .. import config
from ..system.worker import Worker
from . import open_meteo

log = logging.getLogger("data")
COLUMNS = ("temperature", "humidity", "pm25")


class HistoryStore:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._run("CREATE TABLE IF NOT EXISTS hourly"
                  "(time TEXT PRIMARY KEY, temperature REAL, humidity REAL, pm25 REAL)")

    def _run(self, sql, rows=None):
        with closing(sqlite3.connect(self.path)) as db, db:
            if rows is None:
                return db.execute(sql).fetchall()
            db.executemany(sql, rows)

    def save(self, hourly):
        rows = [(t.isoformat(), *(v.get(c) for c in COLUMNS)) for t, v in hourly.items()]
        self._run("INSERT INTO hourly VALUES(?,?,?,?) ON CONFLICT(time) DO UPDATE SET "
                  + ",".join(f"{c}=COALESCE(excluded.{c}, {c})" for c in COLUMNS), rows)
        limit = datetime.now() - timedelta(days=config.HISTORY_KEEP_DAYS)
        self._run("DELETE FROM hourly WHERE time < ?", [(limit.isoformat(),)])

    def load(self, hours):
        rows = self._run("SELECT * FROM hourly ORDER BY time DESC LIMIT %d" % int(hours))
        return [(datetime.fromisoformat(r[0]), dict(zip(COLUMNS, r[1:]))) for r in reversed(rows)]


class DataManager(QObject):
    updating = pyqtSignal()
    updated = pyqtSignal(dict)

    def __init__(self, parent=None, store=None, fetcher=open_meteo.fetch_all):
        super().__init__(parent)
        self.store = store or HistoryStore(config.DB_PATH)
        self.fetcher = fetcher
        self.current, self.last_success = {}, None
        self._busy = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)

    def start(self):
        self.timer.start(config.REFRESH_MINUTES * 60_000)
        self.refresh()

    def stop(self):
        self.timer.stop()

    def refresh(self):
        if self._busy:
            return
        self._busy = True
        self.updating.emit()
        worker = Worker(self.fetcher)
        worker.signals.done.connect(self._on_done)
        worker.signals.failed.connect(
            lambda message: self._on_done({"current": {}, "hourly": {}, "times": {}, "errors": [message]}))
        QThreadPool.globalInstance().start(worker)

    def _on_done(self, result):
        self._busy = False
        for error in result["errors"]:
            log.error("Lỗi API %s", error)
        fresh = {k: v for k, v in result["current"].items() if v is not None}
        self.current.update(fresh)  # giữ giá trị cuối, trạng thái lỗi được báo riêng
        if result["hourly"]:
            try:
                self.store.save(result["hourly"])
            except sqlite3.Error:
                log.exception("Không lưu được lịch sử")
        if fresh and not result["errors"]:
            self.last_success = datetime.now()
            log.info("Đã cập nhật dữ liệu: %s", fresh)
        self.updated.emit({"fresh": fresh, "errors": result["errors"], "times": result["times"],
                           "hourly": result["hourly"]})

    def history(self, hours=config.CHART_HOURS):
        return self.store.load(hours)

    def is_stale(self, now=None):
        if self.last_success is None:
            return True
        return (now or datetime.now()) - self.last_success > timedelta(minutes=config.STALE_MINUTES)
