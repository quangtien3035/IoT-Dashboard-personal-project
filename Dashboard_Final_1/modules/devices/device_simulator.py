"""Trạng thái thiết bị mô phỏng (không gửi lệnh tới phần cứng)."""
import logging

from PyQt5.QtCore import QObject, pyqtSignal

log = logging.getLogger("devices")
FAN_SPEEDS = ("Thấp", "Trung bình", "Cao")


class DeviceSimulator(QObject):
    changed = pyqtSignal(str)  # tên thiết bị

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = {"light": {"on": False, "brightness": 70},
                      "fan": {"on": False, "speed": 1},
                      "heater": {"on": False, "setpoint": 30}}

    def _set(self, device, key, value):
        if self.state[device][key] == value:
            return
        self.state[device][key] = value
        log.info("%s.%s = %s", device, key, value)
        self.changed.emit(device)

    def set_power(self, device, on):
        self._set(device, "on", bool(on))

    def set_brightness(self, value):
        self._set("light", "brightness", max(0, min(100, int(value))))

    def set_fan_speed(self, index):
        if 0 <= index < len(FAN_SPEEDS):
            self._set("fan", "speed", int(index))

    def set_setpoint(self, value):
        self._set("heater", "setpoint", max(15, min(40, int(value))))
