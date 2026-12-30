"""Ba biểu đồ Matplotlib; mỗi biểu đồ chỉ tạo Figure một lần."""
from datetime import timedelta

import numpy as np
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.dates import AutoDateLocator, num2date
from matplotlib.figure import Figure
from PyQt5.QtWidgets import QSizePolicy


FORECAST_COLORS = {"temperature": "#e8740c", "humidity": "#e11d48", "pm25": "#b45309"}


def format_hour(value, _position=None):
    """Nhãn giờ; tại nửa đêm ghi ngày để không lặp "00h" khó hiểu."""
    moment = num2date(value)
    return f"{moment:%d/%m}" if moment.hour == 0 else f"{moment:%Hh}"


class Chart:
    def __init__(self, layout, placeholder, ylabel, color):
        self.layout, self.placeholder = layout, placeholder
        self.figure = Figure(facecolor="#fbfdff", layout="constrained")
        self.axes = self.figure.add_subplot()
        self.canvas = FigureCanvasQTAgg(self.figure)
        # Ignored: canvas không được phép đẩy giãn bố cục đã thiết kế
        self.canvas.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.canvas.setMinimumSize(0, 62)
        self.canvas.hide()
        layout.addWidget(self.canvas, 1)
        self.line, = self.axes.plot([], [], color=color, linewidth=1.6, marker="o", markersize=2.5)
        self.axes.set_ylabel(ylabel, fontsize=7)
        self.axes.tick_params(labelsize=7)
        self.axes.grid(alpha=0.25)
        self.axes.xaxis.set_major_locator(AutoDateLocator(maxticks=8))
        self.axes.xaxis.axis_date()  # trục X là thời gian ngay từ đầu
        self.axes.xaxis.set_major_formatter(format_hour)

    def set_data(self, times, values):
        y = np.array([np.nan if v is None else v for v in values], dtype=float)
        if not np.isfinite(y).any():
            return
        # Chèn NaN khi thiếu giờ để không nối thẳng qua khoảng trống
        xs, ys = [], []
        for moment, value in sorted(dict(zip(times, y)).items()):
            if xs and moment - xs[-1] > timedelta(hours=1):
                xs.append(xs[-1] + timedelta(hours=1))
                ys.append(np.nan)
            xs.append(moment)
            ys.append(value)
        self.line.set_data(xs, ys)
        # Dự đoán cũ không còn nối tiếp sau dữ liệu thực tế thì bỏ
        if self.origin_time and xs[-1] > self.origin_time:
            self.clear_forecast()
        self.redraw()

    def add_forecast(self, color):
        self.forecast, = self.axes.plot([], [], "--", color=color, linewidth=1.8, marker="s",
                                        markersize=2.5)
        self.color, self.origin, self.origin_time = color, None, None

    def show_forecast(self, origin_time, origin_value, times, values):
        self._remove_origin()
        self.origin_time = origin_time
        self.forecast.set_data([origin_time, *times], [origin_value, *values])
        self.origin = self.axes.axvline(origin_time, color=self.color, alpha=0.4, linestyle=":")
        self.redraw()

    def clear_forecast(self):
        self.origin_time = None
        self.forecast.set_data([], [])
        self._remove_origin()
        self.axes.relim()
        self.axes.autoscale_view()
        self.canvas.draw_idle()

    def _remove_origin(self):
        if self.origin:
            self.origin.remove()
            self.origin = None

    def redraw(self):
        self.placeholder.hide()
        self.canvas.show()
        self.axes.relim()
        self.axes.autoscale_view()
        self.canvas.draw_idle()


class ChartManager:
    def __init__(self, ui):
        self.temperature = Chart(ui.layout_chart_temperature, ui.chart_temperature_placeholder, "°C", "#0c9a6f")
        self.humidity = Chart(ui.layout_chart_humidity, ui.chart_humidity_placeholder, "%", "#1677e8")
        self.pm25 = Chart(ui.layout_chart_air_quality, ui.chart_air_quality_placeholder, "µg/m³", "#7c3aed")
        self.charts = {"temperature": self.temperature, "humidity": self.humidity, "pm25": self.pm25}
        for name, color in FORECAST_COLORS.items():
            self.charts[name].add_forecast(color)
        # Chú giải ở tiêu đề (nhiệt độ đã có sẵn trong thiết kế)
        for label, color, name in ((ui.legend_humidity_actual, "#1677e8", "humidity"),
                                   (ui.legend_air_quality_actual, "#7c3aed", "pm25")):
            label.setText(f'<span style="color:{color}">━●━ Thực tế</span>&nbsp;&nbsp;'
                          f'<span style="color:{FORECAST_COLORS[name]}">╍╍ Dự đoán AI</span>')

    def update_history(self, rows):
        times = [t for t, _ in rows]
        for name, chart in self.charts.items():
            chart.set_data(times, [v.get(name) for _, v in rows])

    def show_forecast(self, name, result):
        self.charts[name].show_forecast(result["origin"], result["origin_value"],
                                        result["times"], result["values"])

    def clear_forecasts(self):
        for chart in self.charts.values():
            chart.clear_forecast()
