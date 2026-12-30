"""Gọi Open-Meteo và chuẩn hóa JSON. Không phụ thuộc giao diện."""
import math
from datetime import datetime

import requests

from .. import config


def _get(url, **params):
    params.update(latitude=config.LATITUDE, longitude=config.LONGITUDE,
                  timezone=config.TIMEZONE_NAME)
    response = requests.get(url, params=params, timeout=config.HTTP_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("JSON không đúng định dạng")
    return payload


def _number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return None


def parse(payload, fields):
    """Trả về (current, hourly). fields = {tên_api: tên_nội_bộ}."""
    current_raw = payload.get("current") or {}
    hourly_raw = payload.get("hourly") or {}
    current = {name: _number(current_raw.get(api)) for api, name in fields.items() if api in current_raw}
    current_time = current_raw.get("time")
    current["time"] = datetime.fromisoformat(current_time) if current_time else None
    now = current["time"] or datetime.now(config.TZ).replace(tzinfo=None)
    hourly = {}
    times = hourly_raw.get("time") or []
    for api, name in fields.items():
        for text, value in zip(times, hourly_raw.get(api) or []):
            moment, number = datetime.fromisoformat(text), _number(value)
            if number is not None and moment <= now:  # bỏ giờ tương lai và giá trị thiếu
                hourly.setdefault(moment, {})[name] = number
    if not hourly and all(v is None for k, v in current.items() if k != "time"):
        raise ValueError("API không trả về dữ liệu")
    return current, hourly


WEATHER_FIELDS = {"temperature_2m": "temperature", "relative_humidity_2m": "humidity",
                  "wind_speed_10m": "wind"}
AIR_FIELDS = {"pm2_5": "pm25"}
WEATHER_URL_AND_FIELDS = (config.WEATHER_URL, WEATHER_FIELDS)
AIR_URL_AND_FIELDS = (config.AIR_URL, AIR_FIELDS)


def fetch_all():
    """Lấy thời tiết và không khí; lỗi của một API không làm mất API còn lại."""
    result = {"current": {}, "hourly": {}, "times": {}, "errors": []}
    requests_list = (
        ("weather", config.WEATHER_URL, WEATHER_FIELDS, {"wind_speed_unit": "kmh"}),
        ("air", config.AIR_URL, AIR_FIELDS, {}),
    )
    for source, url, fields, extra in requests_list:
        try:
            names = ",".join(fields)
            current, hourly = parse(_get(url, current=names, hourly=names,
                                         past_days=3, forecast_days=1, **extra), fields)
        except (requests.RequestException, ValueError, TypeError, AttributeError) as exc:
            result["errors"].append(f"{source}: {exc}")
            continue
        result["times"][source] = current.pop("time")
        result["current"].update(current)
        for moment, values in hourly.items():
            result["hourly"].setdefault(moment, {}).update(values)
    return result


def fetch_training_series(name):
    """Chuỗi theo giờ của một thông số để huấn luyện."""
    url, fields = (AIR_URL_AND_FIELDS if name == "pm25" else WEATHER_URL_AND_FIELDS)
    api = next(a for a, internal in fields.items() if internal == name)
    payload = _get(url, hourly=api, past_days=config.TRAIN_PAST_DAYS, forecast_days=1)
    _, hourly = parse(payload, {api: name})
    return sorted((moment, v[name]) for moment, v in hourly.items())
