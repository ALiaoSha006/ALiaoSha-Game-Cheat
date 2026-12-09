# -*- coding: utf-8 -*-
"""
ALiaoSha-Game-Cheat
===================
极简单机游戏数值修改器：

1. 选择进程（process，正在运行的程序）
2. 搜索数值（首次搜索 / 继续搜索，支持十进制与十六进制）
3. 修改选中地址的数值
4. 保持数值（freeze，定时把数值写回内存，也就是锁定数值）


作者：ALiaoSha

"""

import os
import sys
import time
import struct
import ctypes
import threading

try:
    import numpy as np          # 向量化扫描，速度更快
except ImportError:
    np = None
from ctypes import wintypes

from PyQt5 import QtWidgets
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer, QFileInfo, QSize
from PyQt5.QtGui import QIcon, QPixmap, QFont
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QDialog, QWidget, QVBoxLayout, QHBoxLayout,
    QGroupBox, QPushButton, QLabel, QLineEdit, QComboBox,
    QCheckBox, QTableWidget, QTableWidgetItem, QAbstractItemView,
    QHeaderView, QMenu, QAction, QStatusBar, QFrame,
    QProgressDialog, QMessageBox, QInputDialog, QSpinBox, QFileIconProvider,
)

from theme import Theme, resource

APP_NAME = "ALiaoSha-Game-Cheat"
APP_VERSION = "v1.3.1"
AUTHOR = "ALiaoSha"
APP_DESC = (
    "一款极简的游戏数值修改器：\n"
    "选择进程、搜索数值、修改数值、保持数值；\n"
    "支持多种进制数值。"
)

# 数值类型：显示名 -> (struct 格式符, 字节数)
TYPE_INFO = {
    "1 字节（byte）": ("b", 1),
    "2 字节（short）": ("h", 2),
    "4 字节（int）": ("i", 4),
    "8 字节（long）": ("q", 8),
    "单精度（float）": ("f", 4),
    "双精度（double）": ("d", 8),
}
TYPE_ORDER = list(TYPE_INFO.keys())
DEFAULT_TYPE = "4 字节（int）"

MAX_RESULTS = 200000     # 结果上限，避免一次搜索匹配太多导致卡死
DISPLAY_LIMIT = 2000     # 表格最多显示的行数；结果仍全部保留用于继续搜索
CHUNK_SIZE = 1 << 20     # 每次读取 1 MB（兆字节）
OVERLAP = 8              # 相邻块重叠读取 8 字节，避免数值刚好跨块边界被漏掉
SCAN_THREADS = min(8, max(2, (os.cpu_count() or 4)))  # 并行扫描线程数
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

IS_WINDOWS = sys.platform == "win32"


# ============================================================
# Windows 内存读写（Win32 API，通过 ctypes 调用，无需额外依赖）
# ============================================================

if IS_WINDOWS:
    kernel32 = ctypes.windll.kernel32
    advapi32 = ctypes.windll.advapi32

    PROCESS_QUERY_INFORMATION = 0x0400
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    PROCESS_VM_READ = 0x0010
    PROCESS_VM_WRITE = 0x0020
    PROCESS_VM_OPERATION = 0x0008
    MEM_COMMIT = 0x1000
    PAGE_GUARD = 0x100
    READABLE_PROTECT = {0x02, 0x04, 0x08, 0x20, 0x40, 0x80}  # 只读 / 读写 / 执行可读等
    TH32CS_SNAPPROCESS = 0x00000002

    class MEMORY_BASIC_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BaseAddress", ctypes.c_void_p),
            ("AllocationBase", ctypes.c_void_p),
            ("AllocationProtect", wintypes.DWORD),
            ("RegionSize", ctypes.c_size_t),
            ("State", wintypes.DWORD),
            ("Protect", wintypes.DWORD),
            ("Type", wintypes.DWORD),
        ]

    class SYSTEM_INFO(ctypes.Structure):
        _fields_ = [
            ("wProcessorArchitecture", wintypes.WORD),
            ("wReserved", wintypes.WORD),
            ("dwPageSize", wintypes.DWORD),
            ("lpMinimumApplicationAddress", ctypes.c_void_p),
            ("lpMaximumApplicationAddress", ctypes.c_void_p),
            ("dwActiveProcessorMask", ctypes.c_size_t),
            ("dwNumberOfProcessors", wintypes.DWORD),
            ("dwProcessorType", wintypes.DWORD),
            ("dwAllocationGranularity", wintypes.DWORD),
            ("wProcessorLevel", wintypes.WORD),
            ("wProcessorRevision", wintypes.WORD),
        ]

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    class LUID(ctypes.Structure):
        _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]

    class LUID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("Luid", LUID), ("Attributes", wintypes.DWORD)]

    class TOKEN_PRIVILEGES(ctypes.Structure):
        _fields_ = [
            ("PrivilegeCount", wintypes.DWORD),
            ("Privileges", LUID_AND_ATTRIBUTES * 1),
        ]

    # 明确声明参数/返回类型，避免 64 位系统上指针被截断
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.VirtualQueryEx.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p,
        ctypes.POINTER(MEMORY_BASIC_INFORMATION), ctypes.c_size_t,
    ]
    kernel32.VirtualQueryEx.restype = ctypes.c_size_t
    kernel32.ReadProcessMemory.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t),
    ]
    kernel32.ReadProcessMemory.restype = wintypes.BOOL
    kernel32.WriteProcessMemory.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t),
    ]
    kernel32.WriteProcessMemory.restype = wintypes.BOOL
    kernel32.GetSystemInfo.argtypes = [ctypes.POINTER(SYSTEM_INFO)]
    kernel32.GetSystemInfo.restype = None
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.POINTER(LUID)]
    advapi32.LookupPrivilegeValueW.restype = wintypes.BOOL
    advapi32.AdjustTokenPrivileges.argtypes = [
        wintypes.HANDLE, wintypes.BOOL, ctypes.POINTER(TOKEN_PRIVILEGES),
        wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
    ]
    advapi32.AdjustTokenPrivileges.restype = wintypes.BOOL

    user32 = ctypes.windll.user32
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND


def windowed_process_ids():
    """返回拥有可见窗口的进程 PID（也就是“前台”进程）。"""
    pids = set()
    if not IS_WINDOWS:
        return pids

    @WNDENUMPROC
    def collect(hwnd, unused):
        if user32.IsWindowVisible(hwnd):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value:
                pids.add(int(pid.value))
        return True

    try:
        user32.EnumWindows(collect, 0)
    except Exception:
        pass
    return pids


def foreground_process_pid():
    """当前最前面窗口对应的 PID；取不到时返回 0。"""
    if not IS_WINDOWS:
        return 0
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return 0
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


def enable_debug_privilege():
    """尝试开启调试权限（SeDebugPrivilege），失败也不影响普通游戏进程。"""
    if not IS_WINDOWS:
        return False
    try:
        token = wintypes.HANDLE()
        if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), 0x0008 | 0x0002, ctypes.byref(token)):
            return False
        try:
            luid = LUID()
            if not advapi32.LookupPrivilegeValueW(None, "SeDebugPrivilege", ctypes.byref(luid)):
                return False
            tp = TOKEN_PRIVILEGES()
            tp.PrivilegeCount = 1
            tp.Privileges[0].Luid = luid
            tp.Privileges[0].Attributes = 0x00000002  # SE_PRIVILEGE_ENABLED
            return bool(advapi32.AdjustTokenPrivileges(token, False, ctypes.byref(tp), ctypes.sizeof(tp), None, None))
        finally:
            kernel32.CloseHandle(token)
    except Exception:
        return False


def list_processes(show_background=True):
    """列出进程，返回 [(名称, PID（进程编号）, 是否有可见窗口), ...]。

    有可见窗口的进程（前台）排在前面；后台进程可在设置里选择是否显示。
    """
    if not IS_WINDOWS:
        return []
    windowed = windowed_process_ids()
    active = foreground_process_pid()
    result = []
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot == INVALID_HANDLE_VALUE or not snapshot:
        return result
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            pid = int(entry.th32ProcessID)
            has_window = pid in windowed
            if pid not in (0, 4) and pid != os.getpid():
                if show_background or has_window:
                    result.append((entry.szExeFile, pid, has_window))
            ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    result.sort(key=lambda item: (
        0 if item[1] == active else 1 if item[2] else 2,
        item[0].lower(), item[1],
    ))
    return result


def process_executable_path(pid):
    """获取进程对应的 exe 路径，用来取系统图标。失败返回空字符串。"""
    if not IS_WINDOWS:
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle or handle == INVALID_HANDLE_VALUE:
        return ""
    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        ok = kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size))
        return buffer.value if ok else ""
    except Exception:
        return ""
    finally:
        kernel32.CloseHandle(handle)


_ICON_PROVIDER = None
_ICON_CACHE = {}


def process_icon(pid):
    """返回进程 exe 的系统图标；按路径缓存，避免每次刷新都重复读取。"""
    global _ICON_PROVIDER
    path = process_executable_path(pid)
    if not path:
        return QIcon()
    if path in _ICON_CACHE:
        return _ICON_CACHE[path]
    try:
        if _ICON_PROVIDER is None:
            _ICON_PROVIDER = QFileIconProvider()
        icon = _ICON_PROVIDER.icon(QFileInfo(path))
    except Exception:
        icon = QIcon()
    if icon.isNull():
        icon = QIcon(resource("logo.png"))
    _ICON_CACHE[path] = icon
    return icon


def open_process(pid):
    flags = PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_VM_OPERATION | PROCESS_QUERY_INFORMATION
    handle = kernel32.OpenProcess(flags, False, int(pid))
    if not handle or handle == INVALID_HANDLE_VALUE:
        return None
    return handle


def read_memory(handle, address, size):
    """读取指定地址的内存，失败返回 b''。"""
    buffer = ctypes.create_string_buffer(size)
    read = ctypes.c_size_t(0)
    ok = kernel32.ReadProcessMemory(handle, ctypes.c_void_p(address), buffer, size, ctypes.byref(read))
    if not ok or read.value == 0:
        return b""
    return buffer.raw[:read.value]


def write_memory(handle, address, data):
    """把字节数据写入指定地址，成功返回 True。"""
    written = ctypes.c_size_t(0)
    return bool(kernel32.WriteProcessMemory(
        handle, ctypes.c_void_p(address), ctypes.c_char_p(data),
        len(data), ctypes.byref(written),
    )) and written.value == len(data)


def pack_value(text, type_key, hex_mode=False):
    """把用户输入的文本转换成目标字节数据；文本可以是十进制或 0x 开头的十六进制。"""
    fmt, size = TYPE_INFO[type_key]
    text = (text or "").strip()
    if not text:
        raise ValueError("请先输入数值")
    use_hex = hex_mode or text.lower().startswith("0x") or text.lower().startswith("-0x")
    if fmt in "bhiq":
        negative = text.startswith("-")
        body = text.lstrip("+-")
        if body.lower().startswith("0x"):
            body = body[2:]
        number = int(body, 16 if use_hex else 10)
        if negative:
            number = -number
        limit = 1 << (size * 8 - 1)
        if number >= limit:
            number -= 1 << (size * 8)
        if number < -limit:
            raise ValueError("数值超出 %d 字节范围" % size)
        if fmt == "b" and number >= 0:
            # 1 字节（byte）按无符号 0~255 处理，更符合游戏里的状态/标志习惯
            return struct.pack("<B", number)
        return struct.pack("<" + fmt, number)
    if use_hex:
        body = text.lstrip("+-").lower()
        if body.startswith("0x"):
            body = body[2:]
        number = int(body, 16)
        return struct.pack("<I" if size == 4 else "<Q", number)
    return struct.pack("<" + fmt, float(text))


def format_value(data, type_key, hex_mode=False):
    """把内存字节格式化成可显示的文本。"""
    fmt, size = TYPE_INFO[type_key]
    if len(data) < size:
        return "?"
    if hex_mode:
        number = int.from_bytes(data[:size], "little", signed=False)
        return "0x%0*X" % (size * 2, number)
    value = struct.unpack("<B" if fmt == "b" else "<" + fmt, data[:size])[0]
    if isinstance(value, float):
        return "%.6g" % value
    return str(value)


# ============================================================
# 后台扫描线程：扫描时不卡住界面
# ============================================================

class ScanWorker(QThread):
    progress = pyqtSignal(int, str)
    done = pyqtSignal(list, str)

    def __init__(self, pid, patterns, mode, addresses=None, aligned=True, parent=None):
        super().__init__(parent)
        self.pid = pid
        self.patterns = patterns     # {类型名: 要搜的字节}，支持一次搜多种类型
        self.mode = mode             # "first" 首次搜索 / "next" 继续搜索
        self.addresses = addresses or []   # 继续搜索时为结果项字典列表
        self.aligned = aligned       # 对齐快扫：只扫类型宽度的整数倍地址
        self.cancelled = False
        self._last_progress = 0.0

    def cancel(self):
        self.cancelled = True

    def emit_progress(self, percent, text):
        """节流进度信号：最多每 80 毫秒一次，避免扫描时刷爆界面事件队列。"""
        now = time.monotonic()
        if now - self._last_progress >= 0.08 or percent >= 100:
            self._last_progress = now
            self.progress.emit(percent, text)

    def run(self):
        if not IS_WINDOWS:
            self.done.emit([], "仅支持 Windows 系统")
            return
        handle = open_process(self.pid)
        if not handle:
            self.done.emit([], "无法打开该进程，可能是权限不足或进程已退出")
            return
        try:
            if self.mode == "first":
                results = self.first_scan(handle)
            else:
                results = self.next_scan(handle)
            if self.cancelled:
                self.done.emit([], "扫描已取消")
            else:
                self.done.emit(results, "")
        except Exception as exc:
            self.done.emit([], "扫描出错：%s" % exc)
        finally:
            kernel32.CloseHandle(handle)

    def readable_regions(self, handle):
        """先枚举所有可读内存区域，返回 [(起始地址, 字节数), ...] 与总字节数。"""
        regions = []
        info = SYSTEM_INFO()
        kernel32.GetSystemInfo(ctypes.byref(info))
        start = int(info.lpMinimumApplicationAddress or 0)
        limit = int(info.lpMaximumApplicationAddress or 0x7FFFFFFFFFFF)
        region = MEMORY_BASIC_INFORMATION()
        address = start
        while address < limit:
            if not kernel32.VirtualQueryEx(
                handle, ctypes.c_void_p(address), ctypes.byref(region), ctypes.sizeof(region)
            ):
                break
            base = int(region.BaseAddress or 0)
            size = int(region.RegionSize)
            if size <= 0:
                break
            protect = region.Protect & 0xFF
            if region.State == MEM_COMMIT and not (region.Protect & PAGE_GUARD) and protect in READABLE_PROTECT:
                regions.append((base, size))
            address = base + size
        return regions, sum(size for _, size in regions)

    def find_matches(self, data, pattern, block_base, take):
        """返回 pattern 在 data 中的匹配偏移（只保留起点 < take 的）。
        对齐快扫时用 numpy 一次性比较，比 Python 逐字节 find 快数倍。"""
        width = len(pattern)
        if self.aligned and np is not None and width in (1, 2, 4, 8):
            usable = (len(data) // width) * width
            if usable == 0:
                return []
            dtype = np.dtype(("<u%d" % width))
            # 从块起点对齐到 width 的整数倍
            shift = (-block_base) % width
            if shift >= usable:
                return []
            array = np.frombuffer(data, dtype=dtype, count=(usable - shift) // width, offset=shift)
            target = int.from_bytes(pattern, "little")
            if not array.size:
                return []
            hits = (np.flatnonzero(array == target).astype(np.int64) * width + shift).tolist()
            return [hit for hit in hits if hit < take]
        # 完整扫描（含未对齐地址）：逐字节 find
        hits = []
        pos = 0
        while pos < take:
            index = data.find(pattern, pos)
            if index < 0 or index >= take:
                break
            hits.append(index)
            pos = index + 1
            if len(hits) >= MAX_RESULTS:
                break
        return hits

    def scan_regions(self, pid, regions, result_lock, results, state):
        """单个线程扫描分配到的区域；state 里累计已读字节数供进度显示。"""
        handle = open_process(pid)
        if not handle:
            return
        try:
            for base, size in regions:
                if self.cancelled or state["full"]:
                    return
                offset = 0
                while offset < size and not self.cancelled and not state["full"]:
                    take = min(CHUNK_SIZE, size - offset)
                    data = read_memory(handle, base + offset, take)
                    if data:
                        # 多读 OVERLAP 字节补全跨块边界的数值
                        extra = read_memory(handle, base + offset + take, OVERLAP) \
                            if offset + take < size else b""
                        scan_data = data + extra
                        for type_key, pattern in self.patterns.items():
                            hits = self.find_matches(scan_data, pattern, base + offset, take)
                            for index in hits:
                                with result_lock:
                                    results.append({
                                        "addr": base + offset + index,
                                        "prev": pattern,
                                        "type": type_key,
                                    })
                                    if len(results) >= MAX_RESULTS:
                                        state["full"] = True
                                if state["full"] or self.cancelled:
                                    break
                            if state["full"] or self.cancelled:
                                break
                    offset += take
                    with result_lock:
                        state["scanned"] += take
        finally:
            kernel32.CloseHandle(handle)

    def first_scan(self, handle):
        """多线程扫描可读内存（按 CPU 核心并行）。"""
        regions, total = self.readable_regions(handle)
        if not regions:
            self.emit_progress(100, "扫描完成")
            return []
        # 按字节数均衡分配到各线程：大区域轮流分给当前负载最小的线程
        buckets = [[] for _ in range(SCAN_THREADS)]
        loads = [0] * SCAN_THREADS
        for region in sorted(regions, key=lambda r: r[1], reverse=True):
            index = loads.index(min(loads))
            buckets[index].append(region)
            loads[index] += region[1]
        results = []
        state = {"scanned": 0, "full": False}
        lock = threading.Lock()
        threads = [threading.Thread(
            target=self.scan_regions,
            args=(self.pid, bucket, lock, results, state),
            daemon=True,
        ) for bucket in buckets if bucket]
        for thread in threads:
            thread.start()
        started = time.monotonic()
        while any(thread.is_alive() for thread in threads):
            scanned = state["scanned"]
            elapsed = time.monotonic() - started
            speed = scanned / max(0.1, elapsed)
            left = (total - scanned) / max(1.0, speed)
            self.emit_progress(
                min(99, int(scanned * 100 / max(1, total))),
                "正在扫描：%.0f / %.0f MB（%d 线程，约剩 %d 秒）" % (
                    scanned / 1048576.0, total / 1048576.0, len(threads), int(left)),
            )
            time.sleep(0.05)
        for thread in threads:
            thread.join()
        self.emit_progress(100, "扫描完成")
        return results[:MAX_RESULTS]

    def next_scan(self, handle):
        results = []
        total = len(self.addresses)
        for index, entry in enumerate(self.addresses):
            if self.cancelled:
                break
            type_key = entry.get("type", DEFAULT_TYPE)
            pattern = self.patterns.get(type_key)
            if not pattern:
                continue
            data = read_memory(handle, entry["addr"], len(pattern))
            if data == pattern:
                results.append({"addr": entry["addr"], "prev": pattern, "type": type_key})
            if index % 500 == 0:
                self.emit_progress(min(99, int(index * 100 / max(1, total))),
                                   "正在筛选结果：%d / %d" % (index, total))
        self.emit_progress(100, "筛选完成")
        return results


# ============================================================
# 对话框
# ============================================================

class AboutDialog(QDialog):
    """与 ALiaoSha 系列其他软件一致的关于窗口，只换 logo、文案和主色。"""

    def __init__(self, accent, parent=None):
        super().__init__(parent)
        self.accent = accent
        self.setWindowTitle("关于 " + APP_NAME)
        self.setWindowIcon(QIcon(resource("logo.png")))
        self.setFixedSize(440, 560)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setStyleSheet("""
            QDialog { background: #F0F0F0; }
            QLabel#aboutLogo { background: transparent; }
            QLabel#aboutTitle {
                font-family: "Microsoft YaHei"; font-size: 17pt; font-weight: bold;
                color: #000000; background: transparent;
            }
            QLabel#aboutVer {
                font-family: "Microsoft YaHei"; font-size: 10pt;
                color: #777777; background: transparent;
            }
            QFrame#aboutLine { color: #DDDDDD; background: #DDDDDD; }
            QLabel#aboutInfo {
                font-family: "Microsoft YaHei"; font-size: 10pt;
                color: #000000; background: transparent;
            }
        """)

        root = QVBoxLayout(self)
        root.setAlignment(Qt.AlignCenter)
        root.setContentsMargins(36, 24, 36, 24)
        root.setSpacing(8)

        logo = QLabel()
        logo.setObjectName("aboutLogo")
        logo.setPixmap(QPixmap(resource("about_logo.png")).scaled(
            170, 170, Qt.KeepAspectRatio, Qt.SmoothTransformation
        ))
        logo.setAlignment(Qt.AlignCenter)
        root.addWidget(logo)

        title = QLabel(APP_NAME)
        title.setObjectName("aboutTitle")
        title.setFont(QFont("Microsoft YaHei", 17, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        root.addWidget(title)

        version = QLabel(APP_VERSION)
        version.setObjectName("aboutVer")
        version.setAlignment(Qt.AlignCenter)
        root.addWidget(version)

        line = QFrame()
        line.setObjectName("aboutLine")
        line.setFrameShape(QFrame.HLine)
        root.addWidget(line)

        info = QLabel("作者：" + AUTHOR + "\n\n" + APP_DESC)
        info.setObjectName("aboutInfo")
        info.setFont(QFont("Microsoft YaHei", 10))
        info.setAlignment(Qt.AlignCenter)
        info.setWordWrap(True)
        root.addWidget(info)
        root.addStretch()

        close = QPushButton("关闭")
        close.setFixedWidth(110)
        close.clicked.connect(self.close)
        root.addWidget(close, alignment=Qt.AlignCenter)


class SettingsDialog(QDialog):
    """极简设置：窗口置顶、是否显示后台进程。保持间隔已移到主界面。"""

    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self.theme = theme
        self.setWindowTitle("设置 - " + APP_NAME)
        self.setWindowIcon(QIcon(resource("logo.png")))
        self.setFixedSize(380, 150)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(12)

        self.top_check = QCheckBox("窗口置顶（always on top，始终显示在最前面）")
        self.top_check.setChecked(bool(theme.always_on_top))
        root.addWidget(self.top_check)

        self.bg_check = QCheckBox("显示后台进程（没有可见窗口的进程）")
        self.bg_check.setChecked(bool(theme.show_background))
        self.bg_check.setToolTip("不勾选时，进程列表只显示有窗口的程序，并把它们排在最前面")
        root.addWidget(self.bg_check)

        root.addStretch()

        buttons = QHBoxLayout()
        save = QPushButton("保存")
        save.setObjectName("primary")
        save.clicked.connect(self.accept)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        buttons.addStretch()
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        root.addLayout(buttons)

    def accept(self):
        self.theme.always_on_top = self.top_check.isChecked()
        self.theme.show_background = self.bg_check.isChecked()
        self.theme.save()
        super().accept()


# ============================================================
# 主窗口
# ============================================================

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.theme = Theme()
        self.pid = None
        self.handle = None
        self.type_key = DEFAULT_TYPE
        self.results = []         # 每项：{"addr": 地址, "prev": 搜索时的字节}
        self.history = []         # 撤销搜索用的历史快照，最多保留 20 步
        self.frozen = []          # 每项：{"addr": 地址, "data": 保持的字节, "type": 类型}
        self.worker = None
        self.progress = None

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(resource("logo.png")))
        self.resize(1020, 780)
        self.setStyleSheet(self.theme.stylesheet())
        self.build_ui()

        self.freeze_timer = QTimer(self)
        self.freeze_timer.setInterval(self.theme.interval)
        self.freeze_timer.timeout.connect(self.tick_freeze)
        self.freeze_timer.start()
        self.apply_always_on_top(self.theme.always_on_top)

        self.refresh_processes()
        if IS_WINDOWS:
            enable_debug_privilege()

    # ---------- 面板构建 ----------

    def build_ui(self):
        menubar = self.menuBar()
        # 与 ALiaoSha 系列一致：菜单项直接点击就打开面板，不再多一层子菜单
        act_settings = QAction("设置", self)
        act_settings.triggered.connect(self.open_settings)
        menubar.addAction(act_settings)

        act_about = QAction("关于", self)
        act_about.triggered.connect(self.open_about)
        menubar.addAction(act_about)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(8)

        # 顶部：logo + 软件名
        header = QFrame()
        header.setObjectName("header")
        head = QHBoxLayout(header)
        head.setContentsMargins(8, 4, 8, 4)
        logo = QLabel()
        logo.setPixmap(QPixmap(resource("logo.png")).scaled(44, 44, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        head.addWidget(logo)
        title = QLabel(APP_NAME)
        title.setObjectName("appTitle")
        head.addWidget(title)
        version = QLabel(APP_VERSION)
        version.setObjectName("appVersion")
        head.addWidget(version)
        head.addStretch(1)
        self.process_tag = QLabel("未选择进程")
        self.process_tag.setObjectName("hint")
        head.addWidget(self.process_tag)
        root.addWidget(header)

        # ① 选择进程
        group1 = QGroupBox("① 选择目标进程（process，正在运行的程序）")
        layout1 = QHBoxLayout(group1)
        self.process_combo = QComboBox()
        self.process_combo.setMinimumWidth(380)
        self.process_combo.setIconSize(QSize(18, 18))
        self.process_combo.currentIndexChanged.connect(self.on_process_changed)
        layout1.addWidget(self.process_combo, 1)
        self.btn_refresh = QPushButton("刷新列表")
        self.btn_refresh.clicked.connect(self.refresh_processes)
        layout1.addWidget(self.btn_refresh)
        self.pid_label = QLabel("PID（进程编号）：-")
        self.pid_label.setObjectName("hint")
        layout1.addWidget(self.pid_label)
        root.addWidget(group1)

        # ② 搜索数值
        group2 = QGroupBox("② 搜索数值")
        layout2 = QHBoxLayout(group2)
        layout2.addWidget(QLabel("数值："))
        self.value_edit = QLineEdit()
        self.value_edit.setPlaceholderText("例如 100 或 0x64")
        self.value_edit.returnPressed.connect(self.first_scan)
        layout2.addWidget(self.value_edit, 1)
        # 数值类型可多选：点按钮弹出勾选菜单
        self.type_menu = QMenu(self)
        self.type_actions = {}
        for type_key in TYPE_ORDER:
            action = self.type_menu.addAction(type_key)
            action.setCheckable(True)
            action.setChecked(type_key == DEFAULT_TYPE)
            action.toggled.connect(self.on_type_toggled)
            self.type_actions[type_key] = action
        self.type_button = QPushButton()
        self.type_button.clicked.connect(self.show_type_menu)
        self.update_type_button()
        layout2.addWidget(self.type_button)
        self.hex_check = QCheckBox("十六进制（hex）")
        self.hex_check.setToolTip("勾选后按十六进制输入和显示，例如 0xFF；也可直接输入 0x 开头的值")
        layout2.addWidget(self.hex_check)
        self.aligned_check = QCheckBox("对齐快扫")
        self.aligned_check.setChecked(True)
        self.aligned_check.setToolTip(
            "默认只扫对齐地址，速度更快。找不到数值时取消勾选做完整扫描。"
        )
        layout2.addWidget(self.aligned_check)
        self.btn_first = QPushButton("首次搜索")
        self.btn_first.setObjectName("primary")
        self.btn_first.clicked.connect(self.first_scan)
        layout2.addWidget(self.btn_first)
        self.btn_next = QPushButton("继续搜索")
        self.btn_next.clicked.connect(self.next_scan)
        layout2.addWidget(self.btn_next)
        self.btn_reset = QPushButton("清空结果")
        self.btn_reset.clicked.connect(self.reset_results)
        layout2.addWidget(self.btn_reset)
        self.btn_undo = QPushButton("撤销搜索")
        self.btn_undo.setToolTip("回到上一次搜索之前的结果")
        self.btn_undo.setEnabled(False)
        self.btn_undo.clicked.connect(self.undo_search)
        layout2.addWidget(self.btn_undo)
        root.addWidget(group2)

        hint2 = QLabel("用法：可勾选多种类型一起搜 → 输入数值 → 首次搜索；数值变化后输入新数值 → 继续搜索。结果表会标出每个地址的类型。")
        hint2.setObjectName("hint")
        root.addWidget(hint2)

        # ③ 搜索结果
        group3 = QGroupBox("③ 搜索结果")
        layout3 = QVBoxLayout(group3)
        self.result_table = QTableWidget(0, 4)
        self.result_table.setHorizontalHeaderLabels(["地址（Address）", "类型", "先前值", "当前数值"])
        self.result_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.result_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.result_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.result_table.setAlternatingRowColors(True)
        self.result_table.verticalHeader().setVisible(False)
        header3 = self.result_table.horizontalHeader()
        header3.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header3.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header3.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header3.setSectionResizeMode(3, QHeaderView.Stretch)
        self.result_table.doubleClicked.connect(self.copy_address)
        layout3.addWidget(self.result_table, 1)

        row3 = QHBoxLayout()
        self.count_label = QLabel("共 0 个结果")
        self.count_label.setObjectName("count")
        row3.addWidget(self.count_label)
        row3.addStretch(1)
        row3.addWidget(QLabel("新数值："))
        self.new_edit = QLineEdit()
        self.new_edit.setPlaceholderText("修改选中项时填写")
        self.new_edit.setFixedWidth(160)
        row3.addWidget(self.new_edit)
        self.btn_refresh_values = QPushButton("刷新数值")
        self.btn_refresh_values.clicked.connect(self.refresh_values)
        row3.addWidget(self.btn_refresh_values)
        self.btn_modify = QPushButton("修改选中")
        self.btn_modify.setObjectName("primary")
        self.btn_modify.clicked.connect(self.modify_selected)
        row3.addWidget(self.btn_modify)
        self.btn_freeze = QPushButton("加入保持")
        self.btn_freeze.setObjectName("primary")
        self.btn_freeze.clicked.connect(self.add_to_freeze)
        row3.addWidget(self.btn_freeze)
        layout3.addLayout(row3)
        root.addWidget(group3, 1)

        # ④ 保持数值
        group4 = QGroupBox("④ 保持数值（freeze，锁定数值）")
        layout4 = QVBoxLayout(group4)
        self.freeze_table = QTableWidget(0, 3)
        self.freeze_table.setHorizontalHeaderLabels(["地址（Address）", "类型", "保持值"])
        self.freeze_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.freeze_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.freeze_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.freeze_table.setAlternatingRowColors(True)
        self.freeze_table.verticalHeader().setVisible(False)
        self.freeze_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.freeze_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.freeze_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.freeze_table.doubleClicked.connect(self.edit_frozen_value)
        layout4.addWidget(self.freeze_table)

        row4 = QHBoxLayout()
        row4.addWidget(QLabel("保持间隔："))
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(30, 2000)
        self.interval_spin.setSuffix(" 毫秒（ms）")
        self.interval_spin.setValue(self.theme.interval)
        self.interval_spin.setToolTip("多久把保持值写回内存一次，数值越小越及时但越占资源")
        self.interval_spin.valueChanged.connect(self.on_interval_changed)
        row4.addWidget(self.interval_spin)
        hint4 = QLabel("双击“保持值”可修改；程序会定时把保持值写回内存。")
        hint4.setObjectName("hint")
        row4.addWidget(hint4)
        row4.addStretch(1)
        self.btn_remove = QPushButton("移除保持")
        self.btn_remove.clicked.connect(self.remove_frozen)
        row4.addWidget(self.btn_remove)
        self.btn_clear = QPushButton("清空保持")
        self.btn_clear.clicked.connect(self.clear_frozen)
        row4.addWidget(self.btn_clear)
        layout4.addLayout(row4)
        root.addWidget(group4)

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("就绪；仅用于自己的单机游戏或学习用途")

    # ---------- 进程管理 ----------

    def refresh_processes(self):
        current = self.process_combo.currentData()
        self.process_combo.blockSignals(True)
        self.process_combo.clear()
        for name, pid, has_window in list_processes(self.theme.show_background):
            label = "%s  (PID %d)" % (name, pid)
            if not has_window:
                label += "（后台）"
            self.process_combo.addItem(process_icon(pid), label, pid)
        index = self.process_combo.findData(current) if current else -1
        self.process_combo.setCurrentIndex(max(0, index))
        self.process_combo.blockSignals(False)
        self.on_process_changed()
        self.status.showMessage(
            "进程列表已刷新，共 %d 个（有窗口的排前面）" % self.process_combo.count()
        )

    def on_process_changed(self):
        if self.handle:
            ctypes.windll.kernel32.CloseHandle(self.handle) if IS_WINDOWS else None
            self.handle = None
        self.pid = self.process_combo.currentData()
        if not self.pid or not IS_WINDOWS:
            self.process_tag.setText("未选择进程")
            self.pid_label.setText("PID（进程编号）：-")
            return
        self.handle = open_process(self.pid)
        name = self.process_combo.currentText().split("  (PID")[0].replace("（后台）", "").strip()
        self.process_tag.setText("目标：" + name)
        if self.handle:
            self.pid_label.setText("PID（进程编号）：%d（已连接）" % self.pid)
            self.status.showMessage("已选择进程：%s，可以开始搜索" % name)
        else:
            self.pid_label.setText("PID（进程编号）：%d（访问失败）" % self.pid)
            self.status.showMessage("无法打开该进程，请换一个进程或尝试以管理员身份运行")

    def open_settings(self):
        dialog = SettingsDialog(self.theme, self)
        if dialog.exec_() == QDialog.Accepted:
            self.apply_always_on_top(self.theme.always_on_top)
            self.refresh_processes()

    def apply_always_on_top(self, enabled):
        """切换窗口置顶；Qt 改窗口标志后会隐藏窗口，需要再 show 一次。"""
        self.setWindowFlag(Qt.WindowStaysOnTopHint, bool(enabled))
        self.show()

    def on_interval_changed(self, value):
        self.theme.interval = int(value)
        self.theme.save()
        self.freeze_timer.setInterval(self.theme.interval)

    def open_about(self):
        AboutDialog(self.theme.accent, self).exec_()

    # ---------- 搜索 ----------

    def set_scanning(self, busy):
        for button in (self.btn_first, self.btn_next, self.btn_refresh,
                       self.btn_reset, self.btn_undo, self.type_button):
            button.setEnabled(not busy and (button is not self.btn_undo or bool(self.history)))
        # 扫描中禁止切换进程，否则 worker 还在扫旧进程，界面却指向新进程
        self.process_combo.setEnabled(not busy)

    def selected_types(self):
        """返回当前勾选的类型列表，顺序与 TYPE_ORDER 一致。"""
        return [key for key in TYPE_ORDER if self.type_actions[key].isChecked()]

    def update_type_button(self):
        selected = self.selected_types()
        if not selected:
            self.type_button.setText("未选类型 ▾")
        elif len(selected) == 1:
            self.type_button.setText(selected[0] + " ▾")
        else:
            self.type_button.setText("已选 %d 种类型 ▾" % len(selected))
        self.type_button.setToolTip("点击勾选要一起搜索的类型：\n" + "\n".join(selected))

    def show_type_menu(self):
        self.type_menu.exec_(self.type_button.mapToGlobal(self.type_button.rect().bottomLeft()))

    def on_type_toggled(self, checked):
        if not self.selected_types():
            # 至少保留一种类型，避免无法搜索
            sender = self.sender()
            if isinstance(sender, QAction) and not checked:
                sender.blockSignals(True)
                sender.setChecked(True)
                sender.blockSignals(False)
        self.update_type_button()
        # 每个保持项有自己的类型，只清空当前搜索结果，不动保持列表
        self.reset_results()

    def push_history(self):
        """保存当前结果快照，供“撤销搜索”恢复。"""
        self.history.append([dict(item) for item in self.results])
        if len(self.history) > 20:
            self.history.pop(0)
        self.btn_undo.setEnabled(bool(self.history))

    def reset_results(self):
        self.push_history()
        self.results = []
        self.result_table.setRowCount(0)
        self.count_label.setText("共 0 个结果")

    def undo_search(self):
        if not self.history:
            QMessageBox.information(self, APP_NAME, "没有可以撤销的搜索")
            return
        self.results = self.history.pop()
        self.populate_results()
        self.btn_undo.setEnabled(bool(self.history))
        self.status.showMessage("已撤销上一次搜索，恢复 %d 个结果" % len(self.results))

    def first_scan(self):
        self.start_scan("first")

    def next_scan(self):
        self.start_scan("next")

    def start_scan(self, mode):
        if not IS_WINDOWS:
            QMessageBox.warning(self, APP_NAME, "本工具仅支持 Windows 系统")
            return
        if mode == "next" and not self.results:
            QMessageBox.information(self, APP_NAME, "请先执行首次搜索")
            return
        if self.worker is not None and self.worker.isRunning():
            return
        if not self.pid:
            QMessageBox.information(self, APP_NAME, "请先在①里选择目标进程")
            return
        types = self.selected_types()
        if not types:
            QMessageBox.information(self, APP_NAME, "请至少勾选一种数值类型")
            return
        patterns = {}
        for type_key in types:
            try:
                patterns[type_key] = pack_value(
                    self.value_edit.text(), type_key, self.hex_check.isChecked()
                )
            except ValueError as exc:
                QMessageBox.warning(self, APP_NAME, "%s：%s" % (type_key, exc))
                return

        self.push_history()
        self.set_scanning(True)
        # 不把线程设成窗口的子对象：窗口销毁时 Qt 会连带删除仍在运行的线程，
        # 那正是 “QThread: Destroyed while thread is still running” 崩溃的来源。
        self.worker = ScanWorker(
            self.pid, patterns, mode,
            [dict(item) for item in self.results] if mode == "next" else None,
            aligned=self.aligned_check.isChecked(),
        )
        self.worker.progress.connect(self.on_scan_progress)
        self.worker.done.connect(self.on_scan_done)
        self.progress = QProgressDialog("正在扫描内存…", "取消", 0, 100, self)
        self.progress.setWindowTitle(APP_NAME)
        # 不能用 WindowModal：窗口模态在扫描结束销毁对话框时，
        # 仍排队的进度信号会让 Qt 直接终止进程（0xc0000409）。
        self.progress.setWindowModality(Qt.NonModal)
        self.progress.setMinimumDuration(0)
        self.progress.setValue(0)
        self.progress.canceled.connect(self.worker.cancel)
        self.progress.show()
        self.worker.start()

    def on_scan_progress(self, value, text):
        if self.progress:
            self.progress.setValue(value)
            self.progress.setLabelText(text)

    def on_scan_done(self, results, error):
        self.set_scanning(False)
        if self.progress:
            self.progress.close()
            self.progress.deleteLater()
            self.progress = None
        # done 信号在 run() 末尾发出，Qt 此时仍可能排队着该线程的信号事件。
        # 这里只等待线程退出，保留 worker 引用直到窗口关闭，避免对象被提前销毁。
        worker = self.worker
        if worker is not None:
            worker.wait(3000)
        if error:
            if error != "扫描已取消":
                QMessageBox.warning(self, APP_NAME, error)
            self.status.showMessage(error)
            return
        self.results = results
        self.populate_results()
        self.status.showMessage("扫描完成，找到 %d 个结果" % len(results))

    def populate_results(self):
        """只把前 DISPLAY_LIMIT 条结果显示到表格，避免上万个结果把界面卡死；
        完整结果仍保存在 self.results 里，继续搜索会用全部结果筛选。"""
        self.result_table.setUpdatesEnabled(False)
        try:
            self.result_table.setRowCount(0)
            hex_mode = self.hex_check.isChecked()
            shown = min(len(self.results), DISPLAY_LIMIT)
            for entry in self.results[:shown]:
                address = entry["addr"]
                type_key = entry.get("type", DEFAULT_TYPE)
                size = TYPE_INFO[type_key][1]
                data = read_memory(self.handle, address, size) if self.handle else b""
                current = format_value(data, type_key, hex_mode) if data else "?"
                previous = format_value(entry["prev"], type_key, hex_mode)
                row = self.result_table.rowCount()
                self.result_table.insertRow(row)
                self.result_table.setItem(row, 0, QTableWidgetItem("0x%016X" % address))
                self.result_table.setItem(row, 1, QTableWidgetItem(type_key))
                self.result_table.setItem(row, 2, QTableWidgetItem(previous))
                self.result_table.setItem(row, 3, QTableWidgetItem(current))
        finally:
            self.result_table.setUpdatesEnabled(True)
        if len(self.results) > shown:
            self.count_label.setText(
                "共 %d 个结果（表格只显示前 %d 个，继续搜索会筛选全部）" % (len(self.results), shown)
            )
        else:
            self.count_label.setText("共 %d 个结果" % len(self.results))

    def refresh_values(self):
        if not self.handle:
            QMessageBox.information(self, APP_NAME, "请先选择目标进程")
            return
        hex_mode = self.hex_check.isChecked()
        for row, entry in enumerate(self.results):
            if row >= self.result_table.rowCount():
                break
            type_key = entry.get("type", DEFAULT_TYPE)
            data = read_memory(self.handle, entry["addr"], TYPE_INFO[type_key][1])
            self.result_table.setItem(row, 3, QTableWidgetItem(
                format_value(data, type_key, hex_mode) if data else "?"
            ))
        self.status.showMessage("已刷新 %d 个数值" % min(len(self.results), self.result_table.rowCount()))

    def selected_entries(self):
        rows = sorted({index.row() for index in self.result_table.selectedIndexes()})
        return rows, [self.results[row] for row in rows if 0 <= row < len(self.results)]

    def modify_selected(self):
        rows, entries = self.selected_entries()
        if not entries:
            QMessageBox.information(self, APP_NAME, "请先在③的结果列表里选中一行（按住 Ctrl 可多选）")
            return
        if not self.handle:
            QMessageBox.information(self, APP_NAME, "请先选择目标进程")
            return
        hex_mode = self.hex_check.isChecked()
        ok = 0
        for entry in entries:
            type_key = entry.get("type", DEFAULT_TYPE)
            try:
                data = pack_value(self.new_edit.text(), type_key, hex_mode)
            except ValueError as exc:
                QMessageBox.warning(self, APP_NAME, "%s：%s" % (type_key, exc))
                return
            if write_memory(self.handle, entry["addr"], data):
                ok += 1
        self.refresh_values()
        self.status.showMessage("已修改 %d / %d 个地址" % (ok, len(entries)))

    def copy_address(self, index):
        """双击结果行把当前数值填入“新数值”输入框，改完再点“修改选中”。"""
        item = self.result_table.item(index.row(), 3)
        if item:
            self.new_edit.setText(item.text())
            self.status.showMessage("已填入当前数值 %s，修改后点“修改选中”写入" % item.text())

    # ---------- 保持数值 ----------

    def add_to_freeze(self):
        rows, entries = self.selected_entries()
        if not entries:
            QMessageBox.information(self, APP_NAME, "请先选中要保持的结果")
            return
        if not self.handle:
            QMessageBox.information(self, APP_NAME, "请先选择目标进程")
            return
        added = 0
        for entry in entries:
            address = entry["addr"]
            type_key = entry.get("type", DEFAULT_TYPE)
            if any(item["addr"] == address for item in self.frozen):
                continue
            data = read_memory(self.handle, address, TYPE_INFO[type_key][1])
            if not data:
                continue
            self.frozen.append({"addr": address, "data": data, "type": type_key})
            row = self.freeze_table.rowCount()
            self.freeze_table.insertRow(row)
            self.freeze_table.setItem(row, 0, QTableWidgetItem("0x%016X" % address))
            self.freeze_table.setItem(row, 1, QTableWidgetItem(type_key))
            self.freeze_table.setItem(row, 2, QTableWidgetItem(
                format_value(data, type_key, self.hex_check.isChecked())
            ))
            added += 1
        self.status.showMessage("已加入保持 %d 个地址" % added)

    def edit_frozen_value(self, index):
        if index.column() != 2 or index.row() >= len(self.frozen):
            return
        entry = self.frozen[index.row()]
        current = format_value(entry["data"], entry["type"], self.hex_check.isChecked())
        text, ok = QInputDialog.getText(
            self, "修改保持值", "地址 0x%016X 的保持值：" % entry["addr"], QLineEdit.Normal, current
        )
        if not ok:
            return
        try:
            data = pack_value(text, entry["type"], self.hex_check.isChecked())
        except ValueError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        entry["data"] = data
        self.freeze_table.setItem(index.row(), 2, QTableWidgetItem(
            format_value(data, entry["type"], self.hex_check.isChecked())
        ))
        self.status.showMessage("保持值已更新为 %s" % format_value(data, entry["type"], self.hex_check.isChecked()))

    def remove_frozen(self):
        rows = sorted({index.row() for index in self.freeze_table.selectedIndexes()}, reverse=True)
        if not rows:
            QMessageBox.information(self, APP_NAME, "请先选中要移除的保持项")
            return
        for row in rows:
            if 0 <= row < len(self.frozen):
                self.frozen.pop(row)
            self.freeze_table.removeRow(row)
        self.status.showMessage("已移除 %d 个保持项" % len(rows))

    def clear_frozen(self):
        self.frozen = []
        self.freeze_table.setRowCount(0)
        self.status.showMessage("已清空保持列表")

    def tick_freeze(self):
        if not self.frozen:
            return
        if not self.handle and self.pid:
            self.handle = open_process(self.pid)
        if not self.handle:
            return
        failed = 0
        for entry in self.frozen:
            if not write_memory(self.handle, entry["addr"], entry["data"]):
                failed += 1
        if failed:
            self.status.showMessage("有 %d 个保持地址写入失败（进程可能已退出）" % failed)

    def closeEvent(self, event):
        self.freeze_timer.stop()
        if self.progress is not None:
            self.progress.close()
        worker = self.worker
        if worker is not None:
            worker.cancel()
            # 阻塞等线程退出，不要在 closeEvent 里再 processEvents()：
            # 那会重入 on_scan_done，导致同一个 QThread 被清理两次而崩溃。
            if worker.isRunning():
                worker.wait(8000)
            self.worker = None
        if self.handle and IS_WINDOWS:
            ctypes.windll.kernel32.CloseHandle(self.handle)
            self.handle = None
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    if not IS_WINDOWS:
        print("本工具仅支持 Windows 系统")
        sys.exit(1)
    main()
