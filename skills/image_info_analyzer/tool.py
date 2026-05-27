from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from PIL import ExifTags, Image

from core.tool_protocol import error_result, success_result

TOOL_NAME = "image_info_analyzer"
GPS_TAG_ID = next((key for key, value in ExifTags.TAGS.items() if value == "GPSInfo"), None)
GPS_TAGS = {value: key for key, value in ExifTags.GPSTAGS.items()}


def run(args: Dict[str, Any], context: Dict[str, Any] | None = None, models: Any = None) -> Dict[str, Any]:
    image = args.get("image") or args.get("image_path")
    if not image:
        return error_result(tool=TOOL_NAME, error="missing required argument: image")

    image_path = Path(str(image))
    if not image_path.exists():
        return error_result(tool=TOOL_NAME, error=f"image not found: {image_path}")

    try:
        with Image.open(image_path) as img:
            width, height = img.size
            exif = _read_exif(img)
            data = {
                "image_path": str(image_path),
                "format": img.format,
                "width": width,
                "height": height,
                "mode": img.mode,
                "file_size_bytes": image_path.stat().st_size,
                "megapixels": round((width * height) / 1_000_000, 3),
                "exif": exif,
                "regions": _regions(width, height),
            }
    except Exception as exc:
        return error_result(tool=TOOL_NAME, error=str(exc))

    gps = data["exif"]["gps"]
    gps_text = "有GPS信息" if gps["exists"] else "无GPS信息"
    text = f"图像尺寸{width}x{height}，格式{data['format']}，{gps_text}。"
    return success_result(tool=TOOL_NAME, result_type="metadata", data=data, text=text)


def _regions(width: int, height: int) -> Dict[str, list[int]]:
    mid_x = width // 2
    mid_y = height // 2
    quarter_x = width // 4
    quarter_y = height // 4
    return {
        "full": [0, 0, width, height],
        "southwest": [0, mid_y, mid_x, height],
        "southeast": [mid_x, mid_y, width, height],
        "northwest": [0, 0, mid_x, mid_y],
        "northeast": [mid_x, 0, width, mid_y],
        "center": [quarter_x, quarter_y, width - quarter_x, height - quarter_y],
    }


def _read_exif(img: Image.Image) -> Dict[str, Any]:
    raw_exif = img.getexif()
    gps = _empty_gps()
    if not raw_exif:
        return {"exists": False, "gps": gps}

    gps_info = raw_exif.get(GPS_TAG_ID) if GPS_TAG_ID is not None else None
    if gps_info:
        gps = _parse_gps(gps_info)
    return {"exists": True, "gps": gps}


def _empty_gps() -> Dict[str, Any]:
    return {"exists": False, "lat": None, "lon": None, "altitude": None}


def _parse_gps(gps_info: Any) -> Dict[str, Any]:
    gps = _empty_gps()
    try:
        lat = _coordinate(gps_info.get(GPS_TAGS.get("GPSLatitude")), gps_info.get(GPS_TAGS.get("GPSLatitudeRef")))
        lon = _coordinate(gps_info.get(GPS_TAGS.get("GPSLongitude")), gps_info.get(GPS_TAGS.get("GPSLongitudeRef")))
        altitude = gps_info.get(GPS_TAGS.get("GPSAltitude"))
        if altitude is not None:
            altitude = float(altitude)
        gps.update({"exists": lat is not None and lon is not None, "lat": lat, "lon": lon, "altitude": altitude})
    except Exception:
        gps["exists"] = True
    return gps


def _coordinate(values: Any, ref: Optional[str]) -> Optional[float]:
    if not values or not ref:
        return None
    degrees = float(values[0])
    minutes = float(values[1])
    seconds = float(values[2])
    decimal = degrees + minutes / 60 + seconds / 3600
    if str(ref).upper() in {"S", "W"}:
        decimal = -decimal
    return decimal
