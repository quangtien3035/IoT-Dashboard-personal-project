"""Quy tắc gợi ý; mức độ 2 = cảnh báo, 1 = lưu ý."""
from ..config import THRESHOLDS as T

NO_DATA = "Chưa có dữ liệu để đưa ra gợi ý. Hãy cập nhật dữ liệu môi trường."
STALE = "Dữ liệu đã cũ, tạm ngừng đưa ra gợi ý."


def assess(temperature, humidity, pm25, stale=False):
    if temperature is None or humidity is None or pm25 is None:
        return NO_DATA
    if stale:
        return STALE
    notes = []
    if temperature >= T["temp_very_high"]:
        notes.append((2, "Nhiệt độ rất cao, nên bật quạt và hạn chế ở lâu nơi nóng."))
    elif temperature >= T["temp_high"]:
        notes.append((1, "Nhiệt độ cao, có thể bật quạt để tăng thông gió."))
    elif temperature <= T["temp_low"]:
        notes.append((1, "Nhiệt độ thấp, có thể bật máy sưởi."))
    if pm25 >= T["pm25_high"]:
        notes.append((2, "PM2.5 cao, nên đóng cửa và đeo khẩu trang khi ra ngoài."))
    elif pm25 >= T["pm25_elevated"]:
        notes.append((1, "Chất lượng không khí (PM2.5) ở mức cần chú ý."))
    if humidity <= T["humidity_low"]:
        notes.append((1, "Độ ẩm thấp, cần chú ý bổ sung độ ẩm."))
    elif humidity >= T["humidity_high"]:
        notes.append((1, "Độ ẩm cao, nên tăng thông gió."))
    if not notes:
        return "Các thông số đang trong ngưỡng tham khảo tốt."
    notes.sort(key=lambda n: -n[0])
    return "\n".join(("⚠ " if level == 2 else "• ") + text for level, text in notes) + "\n(Đánh giá tham khảo)"
