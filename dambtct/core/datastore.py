"""Đọc số liệu tiêu chuẩn (vật liệu TCVN 5574, hệ số TCVN 2737).

Bản mặc định nằm trong thư mục data/ của chương trình; thư mục người dùng (~/.dambtct)
lưu cài đặt và các bản sửa (nếu có).
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

APP_NAME = "DamBTCT"
APP_VERSION = "0.7.0"


def resource_dir() -> Path:
    """Thư mục data/ (chạy từ mã nguồn hoặc từ bản đóng gói PyInstaller)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        p = Path(base) / "dambtct" / "data"
        if p.exists():
            return p
    return Path(__file__).resolve().parent.parent / "data"


def user_dir() -> Path:
    p = Path.home() / ".dambtct"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _merge(default, user):
    """Ghép bản người dùng lên bản mặc định (giữ các mục mới của phiên bản sau)."""
    if isinstance(default, dict) and isinstance(user, dict):
        out = dict(default)
        for k, v in user.items():
            out[k] = _merge(default.get(k), v) if k in default else v
        return out
    return user


def _load(name: str, prefer_user: bool = True) -> dict:
    default = json.loads((resource_dir() / name).read_text(encoding="utf-8"))
    up = user_dir() / name
    if prefer_user and up.exists():
        try:
            return _merge(default, json.loads(up.read_text(encoding="utf-8")))
        except Exception:
            pass
    return default


def load_default(name: str) -> dict:
    return _load(name, prefer_user=False)


def save_user(name: str, data: dict) -> None:
    (user_dir() / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def reset_user(name: str) -> None:
    p = user_dir() / name
    if p.exists():
        p.unlink()


class Data:
    """Gói toàn bộ số liệu dùng cho một lần tính."""

    def __init__(self):
        self.reload()

    def reload(self):
        self.tcvn5574 = _load("tcvn5574.json")
        self.tcvn2737 = _load("tcvn2737.json")

    def copy(self) -> "Data":
        return copy.deepcopy(self)


def settings_get(key, default=None):
    p = user_dir() / "settings.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")).get(key, default)
    except Exception:
        return default


def settings_set(key, value):
    p = user_dir() / "settings.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        d = {}
    d[key] = value
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
