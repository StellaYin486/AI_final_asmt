"""Bind only to the Mac hardware camera and its floating AppKit preview."""
from ctypes import (CDLL, POINTER, byref, c_char_p, c_double, c_int, c_void_p,
                    create_string_buffer)
import hashlib
from pathlib import Path
import os
import platform
import subprocess
import sys
import time
import cv2
import numpy as np


def _native():
    if sys.platform != 'darwin':
        raise RuntimeError("此版本仅支持 Mac 内置相机。")
    source = Path(__file__).with_name("mac_camera.m")
    folder = source.parents[1] / "work" / "camera"
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    target = folder / f"preview-{platform.machine()}-{digest}.dylib"
    if not target.is_file():
        tmp = target.with_suffix(f".{os.getpid()}.tmp")
        subprocess.run(["/usr/bin/xcrun", "clang", "-fobjc-arc", "-O2", "-Wall",
                        "-mmacosx-version-min=13", "-dynamiclib", "-framework", "AVFoundation",
                        "-framework", "AppKit", "-framework", "CoreMedia", "-framework", "CoreVideo",
                        "-framework", "Foundation", str(source), "-o", str(tmp)], check=True)
        tmp.replace(target)
    lib = CDLL(str(target))
    lib.fp_device.argtypes = lib.fp_start.argtypes = [c_char_p, c_int]
    lib.fp_read.argtypes = [c_void_p, c_int, POINTER(c_int), POINTER(c_int), POINTER(c_double)]
    lib.fp_show.argtypes = [c_void_p, c_int, c_int, c_char_p, c_int]
    lib.fp_show.restype = lib.fp_stop.restype = None
    lib.fp_stop.argtypes = lib.fp_visible.argtypes = []
    return lib


def camera_name():
    lib = _native()
    name = create_string_buffer(512)
    if lib.fp_device(name, len(name)) != 1:
        raise RuntimeError("未找到 Mac 内置相机。不会改用 iPhone 或其他摄像头。")
    return name.value.decode()


class MacCamera:
    def __init__(self):
        self.lib = _native()
        self.data = np.empty(1920*1080*4, dtype=np.uint8)
        self.width, self.height, self.age = c_int(), c_int(), c_double()
        self.name = ""
        self.open = False
        self.visible = False

    def __enter__(self):
        return self.start()

    def start(self):
        msg = create_string_buffer(1024)
        rc = self.lib.fp_start(msg, len(msg))
        if rc != 1:
            reason = {-1: "请允许当前终端使用摄像头，随后重新启动。",
                      -2: "未找到 Mac 内置相机。不会改用 iPhone。",
                      -3: "内置摄像头不可用。", -4: "内置相机不支持所需视频格式。",
                      -5: "相机已经启动。"}.get(rc, "内置相机启动失败。")
            raise RuntimeError(reason + msg.value.decode())
        self.name = msg.value.decode()
        self.open = True
        return self

    def read(self):
        """Return BGR and exposure time on Python's monotonic clock, or None on close."""
        until = time.monotonic() + 5
        while self.open and time.monotonic() < until:
            rc = self.lib.fp_read(self.data.ctypes.data, self.data.nbytes,
                                  byref(self.width), byref(self.height), byref(self.age))
            now = time.monotonic()
            if rc == -1:
                return None
            if rc == -2:
                raise RuntimeError("内置摄像头返回了未知的视频格式。")
            if rc == 1:
                if not np.isfinite(self.age.value) or self.age.value < -.02 or self.age.value > 3.0:
                    raise RuntimeError(f"相机时间戳异常 ({self.age.value:.3f}s)，已停止。")
                w, h = self.width.value, self.height.value
                bgra = self.data[:w*h*4].reshape(h, w, 4)
                bgr = cv2.cvtColor(bgra, cv2.COLOR_BGRA2BGR)
                if w > 640:
                    bgr = cv2.resize(bgr, (640, round(h * 640 / w)), interpolation=cv2.INTER_AREA)
                return bgr, now - max(0, self.age.value)
            time.sleep(.004)
        raise RuntimeError("没有收到内置相机画面。请检查镜头是否可用。")

    def show(self, bgr, label, active):
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        self.lib.fp_show(rgb.ctypes.data, w, h, label.encode(), int(active))
        self.visible = bool(self.lib.fp_visible())

    def release(self):
        if self.open:
            self.lib.fp_stop()
            self.open = False

    def __exit__(self, *args):
        self.release()
