"""Cấu hình tập trung của ứng dụng."""
from datetime import timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "history" / "environment.db"
MODEL_DIR = DATA_DIR / "models"
LOG_PATH = DATA_DIR / "logs" / "dashboard.log"

LATITUDE, LONGITUDE = 10.8231, 106.6297  # TP. Hồ Chí Minh
TIMEZONE_NAME = "Asia/Ho_Chi_Minh"
TZ = timezone(timedelta(hours=7))  # Việt Nam không đổi giờ mùa
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
HTTP_TIMEOUT = 15  # giây
REFRESH_MINUTES = 15
STALE_MINUTES = 60
CHART_HOURS = 24
HISTORY_KEEP_DAYS = 30

# LSTM
WINDOW_HOURS = 48
HORIZON_HOURS = 6
TRAIN_PAST_DAYS = 92
MIN_TRAIN_POINTS = 24 * 30
MODEL_MAX_AGE_DAYS = 30

# Mỗi thông số một mô hình và scaler riêng; (min, max) là giới hạn vật lý
TARGETS = {
    "temperature": {"label": "Nhiệt độ", "unit": "°C", "range": (-10.0, 55.0)},
    "humidity": {"label": "Độ ẩm", "unit": "%", "range": (0.0, 100.0)},
    "pm25": {"label": "PM2.5", "unit": "µg/m³", "range": (0.0, 1000.0)},
}

# Ngưỡng THAM KHẢO cho gợi ý, không phải kết luận đạt/không đạt tiêu chuẩn
THRESHOLDS = {
    "temp_low": 20.0, "temp_high": 32.0, "temp_very_high": 35.0,
    "humidity_low": 40.0, "humidity_high": 80.0,
    "pm25_elevated": 35.0, "pm25_high": 55.0,
}
