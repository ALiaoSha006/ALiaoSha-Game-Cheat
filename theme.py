# -*- coding: utf-8 -*-
import json
import os
import sys
from collections import Counter

DEFAULT_ACCENT = "#2C46B2"   # 当前蓝色鲨鱼 logo 的主色，RGB(红绿蓝值) = 44, 70, 178
THEME_FILE = "theme.json"


def app_dir():
    """资源目录：打包后为 exe 所在目录，源码运行时为脚本所在目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def resource(name):
    """优先读取 exe 同目录的外部文件，方便直接替换 logo 换色。"""
    if getattr(sys, "frozen", False):
        external = os.path.join(app_dir(), name)
        if os.path.isfile(external):
            return external
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def _clamp(value):
    return max(0, min(255, int(value)))


def hex_to_rgb(value):
    text = (value or "").lstrip("#")
    if len(text) != 6:
        return (44, 70, 178)
    try:
        return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (44, 70, 178)


def lighten(hex_color, amount=0.16):
    r, g, b = hex_to_rgb(hex_color)
    return "#%02X%02X%02X" % (
        _clamp(r + (255 - r) * amount),
        _clamp(g + (255 - g) * amount),
        _clamp(b + (255 - b) * amount),
    )


def darken(hex_color, amount=0.14):
    r, g, b = hex_to_rgb(hex_color)
    return "#%02X%02X%02X" % (
        _clamp(r * (1 - amount)),
        _clamp(g * (1 - amount)),
        _clamp(b * (1 - amount)),
    )


def readable_text(hex_color):
    """在深色主色按钮上用白字，浅色主色按钮上用深字，保证看得清。"""
    r, g, b = hex_to_rgb(hex_color)
    return "#111111" if 0.299 * r + 0.587 * g + 0.114 * b > 155 else "#FFFFFF"


def detect_accent(path):
    """从 logo.png 自动提取主色：取出现次数最多的非黑、非白、不透明像素。"""
    try:
        from PIL import Image
        with Image.open(path) as image:
            image = image.convert("RGBA")
            image.thumbnail((160, 160))
            try:
                pixels = image.get_flattened_data()
            except AttributeError:
                pixels = image.getdata()
            counter = Counter(pixels)
        for (r, g, b, alpha), _ in counter.most_common(80):
            if alpha < 180:
                continue
            if max(r, g, b) < 80 or min(r, g, b) > 235:
                continue
            if max(r, g, b) - min(r, g, b) < 12:
                continue
            return "#%02X%02X%02X" % (r, g, b)
    except Exception:
        pass
    return DEFAULT_ACCENT


class Theme:
    """主题配置：只保存界面风格与保持数值刷新间隔，主色跟随 logo。"""

    def __init__(self, directory=None):
        self.directory = directory or app_dir()
        self.style = "light"        # 固定浅色面板（灰底 + 白块），不再提供深色切换
        self.interval = 120         # 保持数值的写入间隔，毫秒（ms）
        self.always_on_top = False  # 窗口置顶（always on top）
        self.show_background = True  # 是否显示后台进程（没有可见窗口的进程）
        self.accent_override = ""   # 留空 = 从 logo 自动提取
        self.load()

    @property
    def config_path(self):
        return os.path.join(self.directory, THEME_FILE)

    @property
    def accent(self):
        if self.accent_override:
            return self.accent_override
        return detect_accent(resource("logo.png"))

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        # 不再读取 style：面板固定为浅色（灰底 + 白块），避免误改成黑色
        try:
            self.interval = max(30, min(2000, int(data.get("interval", 120))))
        except (TypeError, ValueError):
            self.interval = 120
        self.always_on_top = bool(data.get("always_on_top", False))
        self.show_background = bool(data.get("show_background", True))
        override = str(data.get("accent", "") or "").strip()
        if len(override.lstrip("#")) == 6:
            self.accent_override = "#" + override.lstrip("#").upper()

    def save(self):
        data = {
            "interval": self.interval,
            "always_on_top": self.always_on_top,
            "show_background": self.show_background,
            "accent": self.accent_override,
            "_hint": "界面固定为浅色；留空 accent 即自动取 logo.png 的主色。",
        }
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            return True, ""
        except OSError as exc:
            return False, str(exc)

    def stylesheet(self):
        return build_qss(self.style, self.accent)


def build_qss(style, accent):
    """生成全局 QSS：结构与 ALiaoSha 系列其他软件一致，只换主色。"""
    dark = style == "dark"
    c = {
        "base": "#2B2B2B" if dark else "#F7F7F9",
        "panel": "#333333" if dark else "#FFFFFF",
        "alt": "#3C3C3C" if dark else "#F0F0F3",
        "border": "#494949" if dark else "#E2E2E7",
        "input_border": "#5A5A5A" if dark else "#CFCFD8",
        "text": "#E8E8E8" if dark else "#2F2F33",
        "muted": "#9A9A9A" if dark else "#888888",
        "input": "#3C3C3C" if dark else "#FFFFFF",
        "btn": "#3C3C3C" if dark else "#FFFFFF",
        "btn_press": "#4A4A4A" if dark else "#EFEFF3",
        "btn_disabled": "#383838" if dark else "#EEEEEF",
        "btn_disabled_text": "#777777" if dark else "#A9A9AD",
        "grid": "#454545" if dark else "#E6E6EC",
        "accent": accent,
        "accent_hover": lighten(accent),
        "accent_press": darken(accent),
        "on_accent": readable_text(accent),
    }
    return """
QWidget {
    font-family: "Microsoft YaHei";
    font-size: 9pt;
    color: %(text)s;
    background: %(base)s;
}
QMainWindow, QDialog { background: %(base)s; }
QLabel { background: transparent; }
QMenuBar { background: %(base)s; border-bottom: 1px solid %(border)s; padding: 2px; }
QMenuBar::item { padding: 5px 12px; }
QMenuBar::item:selected { background: %(accent)s; color: %(on_accent)s; border-radius: 4px; }
QMenu { background: %(panel)s; border: 1px solid %(border)s; color: %(text)s; }
QMenu::item { padding: 6px 20px; }
QMenu::item:selected { background: %(accent)s; color: %(on_accent)s; }

QFrame#header {
    background: %(panel)s;
    border: 1px solid %(border)s;
    border-radius: 8px;
    padding: 6px 10px;
}
QLabel#appTitle { color: %(accent)s; font-size: 14pt; font-weight: bold; }
QLabel#appVersion { color: %(muted)s; font-size: 8pt; }
QLabel#hint { color: %(muted)s; font-size: 8pt; }
QLabel#count { color: %(accent)s; font-weight: bold; }

QGroupBox {
    background: %(panel)s;
    border: 1px solid %(border)s;
    border-radius: 8px;
    margin-top: 7px;
    padding: 6px 10px 8px 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 5px;
    color: %(accent)s;
    font-weight: bold;
}

QPushButton {
    background: %(btn)s;
    border: 1px solid %(input_border)s;
    border-radius: 5px;
    padding: 5px 12px;
    color: %(text)s;
    min-height: 20px;
}
QPushButton:hover { border-color: %(accent)s; color: %(accent)s; }
QPushButton:pressed { background: %(btn_press)s; }
QPushButton:disabled { background: %(btn_disabled)s; color: %(btn_disabled_text)s; border-color: %(border)s; }
QPushButton#primary {
    background: %(accent)s;
    color: %(on_accent)s;
    border: 1px solid %(accent)s;
    border-radius: 6px;
    padding: 7px 12px;
    font-weight: bold;
}
QPushButton#primary:hover { background: %(accent_hover)s; border-color: %(accent_hover)s; }
QPushButton#primary:pressed { background: %(accent_press)s; }
QPushButton#primary:disabled { background: %(input_border)s; color: %(text)s; border-color: %(input_border)s; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: %(input)s;
    border: 1px solid %(input_border)s;
    border-radius: 4px;
    padding: 4px 6px;
    color: %(text)s;
    selection-background-color: %(accent)s;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: %(accent)s; }
QCheckBox, QRadioButton { spacing: 6px; color: %(text)s; }
QCheckBox::indicator, QRadioButton::indicator { width: 14px; height: 14px; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked { background: %(accent)s; }

QTableWidget {
    background: %(panel)s;
    alternate-background-color: %(alt)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    gridline-color: %(grid)s;
    color: %(text)s;
    selection-background-color: %(accent)s;
    selection-color: %(on_accent)s;
}
QHeaderView::section {
    background: %(alt)s;
    color: %(text)s;
    border: none;
    border-bottom: 1px solid %(border)s;
    padding: 5px;
    font-weight: bold;
}
QTableWidget::item { padding: 3px 5px; }

QStatusBar { background: %(base)s; color: %(muted)s; border-top: 1px solid %(border)s; }
QToolTip {
    background: %(panel)s; color: %(text)s;
    border: 1px solid %(border)s; padding: 3px 5px;
}
QProgressDialog { background: %(base)s; }
""" % c
