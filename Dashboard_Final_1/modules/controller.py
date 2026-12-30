"""Nối giao diện (Ui_MainWindow) với các module nghiệp vụ."""
from datetime import datetime

from PyQt5.QtCore import QObject, QTimer
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import QMessageBox, QShortcut

from . import config
from .ai.prediction_manager import PredictionManager
from .charts.chart_manager import ChartManager
from .data.data_manager import DataManager
from .devices.device_simulator import FAN_SPEEDS, DeviceSimulator
from .environment.environment_assessment import assess

# Cùng kiểu với QLabel#deviceStatusOn có sẵn trong stylesheet
STATUS_ON_STYLE = ("color:#078767; background-color:#ddf8ef; border-radius:8px;"
                   "padding:3px 8px; font-size:8.5pt; font-weight:700;")
METRICS = (("temperature", "metric_temperature_value", "°C"), ("humidity", "metric_humidity_value", "%"),
           ("pm25", "metric_pm25_value", "µg/m³"), ("wind", "metric_wind_value", "km/h"))


class DashboardController(QObject):
    def __init__(self, window, ui, data=None, prediction=None):
        super().__init__(window)
        self.ui = ui
        self.data = data or DataManager(self)
        self.ai = prediction or PredictionManager(self)
        self.devices = DeviceSimulator(self)
        self.charts = ChartManager(ui)
        self._status = None
        self._message, self._outdated = None, {}

        ui.label_esp32_status.setText("● Chế độ: Mô phỏng")
        ui.label_control_mode.setText("Điều khiển thủ công  •  Thiết bị đang ở chế độ mô phỏng")
        self._connect_devices()
        self._connect_data_and_ai()
        QShortcut(QKeySequence("F5"), window, activated=self.data.refresh)

        self.clock = QTimer(self)
        self.clock.timeout.connect(self._tick)
        self.clock.start(1000)
        self._tick()
        self.charts.update_history(self.data.history())  # lịch sử đã lưu

    def start(self):
        self.data.start()

    def shutdown(self):
        self.clock.stop()
        self.data.stop()
        self.ai.stop()

    # ---- thiết bị ----
    def _connect_devices(self):
        ui, dev = self.ui, self.devices
        for name in ("light", "fan", "heater"):
            getattr(ui, f"btn_{name}_toggle").toggled.connect(
                lambda on, n=name: dev.set_power(n, on))
        ui.slider_light.valueChanged.connect(dev.set_brightness)
        ui.combo_fan_speed.currentIndexChanged.connect(dev.set_fan_speed)
        ui.spin_heater_temperature.valueChanged.connect(dev.set_setpoint)
        dev.changed.connect(self._render_device)
        for name in ("light", "fan", "heater"):
            self._render_device(name)

    def _render_device(self, name):
        state = self.devices.state[name]
        button = getattr(self.ui, f"btn_{name}_toggle")
        status = getattr(self.ui, f"label_{name}_status")
        button.setText("ON" if state["on"] else "OFF")
        if not state["on"]:
            status.setText("● Đang tắt")
        elif name == "light":
            status.setText(f"● Đang bật · {state['brightness']}%")
        elif name == "fan":
            status.setText(f"● Đang chạy · {FAN_SPEEDS[state['speed']]}")
        else:
            status.setText(f"● Đang bật · {state['setpoint']} °C")
        status.setStyleSheet(STATUS_ON_STYLE if state["on"] else "")
        if name == "light":
            self.ui.label_light_value.setText(f"{state['brightness']}%")

    # ---- dữ liệu và AI ----
    def _connect_data_and_ai(self):
        self.data.updating.connect(self._on_updating)
        self.data.updated.connect(self._on_updated)
        self.ui.btn_ai_predict.clicked.connect(self._predict)
        self.ai.started.connect(self._on_ai_started)
        self.ai.finished.connect(self._on_forecast)

    def _on_updating(self):
        self.ui.label_api_status.setText("● Open-Meteo: Đang cập nhật…")

    def _on_updated(self, report):
        for key, widget, unit in METRICS:
            value = self.data.current.get(key)
            label = getattr(self.ui, widget)
            label.setText(f"-- {unit}" if value is None else f"{value:.1f} {unit}")
            old = value is not None and key not in report["fresh"]
            label.setToolTip("Dữ liệu cũ, chưa cập nhật được" if old else "")
        last = self.data.last_success
        stamp = f"{last:%H:%M %d/%m}" if last else "chưa có"
        if not report["errors"] and report["fresh"]:
            self._status = f"● Open-Meteo: Đã cập nhật\n{stamp}"
        else:
            kind = "Lỗi một phần" if report["fresh"] else "Lỗi kết nối"
            self._status = f"● Open-Meteo: {kind}\nDữ liệu cũ · {stamp}" if self.data.current else \
                f"● Open-Meteo: {kind}"
        self.ui.label_api_status.setText(self._status)
        self.ui.label_api_status.setToolTip("\n".join(report["errors"]) or "Nhấn F5 để cập nhật")
        self.charts.update_history(self.data.history())
        self._render_advice()

    def _render_advice(self):
        current = self.data.current
        text = assess(current.get("temperature"), current.get("humidity"), current.get("pm25"),
                      self.data.is_stale())
        if self.ui.label_suggestion.text() != text:
            self.ui.label_suggestion.setText(text)

    def _tick(self):
        self.ui.label_datetime.setText(f"{datetime.now(config.TZ):%d/%m/%Y  |  %H:%M:%S}")
        if self.data.current:
            self._render_advice()  # tự chuyển sang "dữ liệu cũ" khi quá hạn

    def _predict(self):
        self.ui.btn_ai_predict.setChecked(True)  # giữ kiểu nút như thiết kế
        rows = self.data.history(config.WINDOW_HOURS)
        now = datetime.now(config.TZ).replace(tzinfo=None)
        recent, outdated = {}, {}
        for name in config.TARGETS:
            series = [(t, v[name]) for t, v in rows if v.get(name) is not None]
            if not series or (now - series[-1][0]).total_seconds() > 3 * 3600:
                outdated[name] = "Thiếu dữ liệu mới, hãy cập nhật (F5)"
            else:
                recent[name] = series
        self._outdated = outdated
        if recent:
            self.ai.request(recent)
        else:
            self.charts.clear_forecasts()
            self._on_forecast({"results": {}, "errors": {}})

    def _on_ai_started(self, training):
        self.ui.btn_ai_predict.setEnabled(False)
        self.ui.btn_ai_predict.setText("Đang học…" if training else "Đang đoán…")
        self.ui.label_prediction_value.setText("…")
        self.charts.clear_forecasts()

    def _on_forecast(self, report):
        self.ui.btn_ai_predict.setEnabled(True)
        self.ui.btn_ai_predict.setText("Dự đoán AI")
        errors = {**self._outdated, **report["errors"]}
        lines = []
        for name, info in config.TARGETS.items():
            result = report["results"].get(name)
            if result:
                self.charts.show_forecast(name, result)
                lines.append(f"✓ {info['label']}: {result['values'][-1]:.1f} {info['unit']} lúc "
                             f"{result['times'][-1]:%H:%M}\n     Kiểm thử: MAE {result['mae']:.2f}, "
                             f"RMSE {result['rmse']:.2f} {info['unit']}")
            else:
                lines.append(f"✗ {info['label']}: {errors.get(name, 'Không có kết quả')}")
        temperature = report["results"].get("temperature")
        label = self.ui.label_prediction_value
        label.setText(f"{temperature['values'][-1]:.1f} °C" if temperature else "Lỗi AI")
        label.setToolTip("\n".join(lines))
        self._notify(f"Dự đoán thành công {len(report['results'])}/{len(config.TARGETS)} thông số "
                     f"({config.HORIZON_HOURS} giờ tới)", "\n".join(lines))

    def _notify(self, title, detail):
        if self._message:
            self._message.close()
        self._message = QMessageBox(QMessageBox.Information, "Dự đoán AI",
                                    f"{title}\n\n{detail}", QMessageBox.Ok, self.parent())
        self._message.setModal(False)  # không chặn giao diện
        self._message.show()
