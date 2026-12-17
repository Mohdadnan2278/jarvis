import ctypes
from ctypes import wintypes
from datetime import datetime
import math
import queue
import textwrap
import threading
import time
import tkinter as tk
import numpy as np


# ==========================================================
# SYSTEM TELEMETRY (PURE WINDOWS CTYPES — ZERO DEPS)
# ==========================================================

class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class SystemMetrics:
    """Lightweight non-blocking Windows CPU & RAM telemetry reader."""

    def __init__(self):
        self._prev_idle = None
        self._prev_kernel = None
        self._prev_user = None
        self.cpu_percent = 0.0
        self.ram_percent = 0.0
        self.ram_used_gb = 0.0
        self.ram_total_gb = 0.0
        self._last_poll = 0.0

    def poll(self, min_interval=0.8):
        now = time.monotonic()
        if now - self._last_poll < min_interval:
            return
        self._last_poll = now

        try:
            ms = _MEMORYSTATUSEX()
            ms.dwLength = ctypes.sizeof(ms)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                self.ram_percent = float(ms.dwMemoryLoad)
                total = ms.ullTotalPhys / (1024 ** 3)
                avail = ms.ullAvailPhys / (1024 ** 3)
                self.ram_total_gb = total
                self.ram_used_gb = max(0.0, total - avail)
        except Exception:
            pass

        try:
            idle = ctypes.c_uint64()
            kernel = ctypes.c_uint64()
            user = ctypes.c_uint64()
            if ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
            ):
                i_val, k_val, u_val = idle.value, kernel.value, user.value
                if self._prev_idle is not None:
                    d_idle = i_val - self._prev_idle
                    d_total = (k_val - self._prev_kernel) + (u_val - self._prev_user)
                    if d_total > 0:
                        self.cpu_percent = max(
                            0.0, min(100.0, 100.0 * (1.0 - d_idle / d_total))
                        )
                self._prev_idle = i_val
                self._prev_kernel = k_val
                self._prev_user = u_val
        except Exception:
            pass


# ==========================================================
# 3D HOLOGRAPHIC GEOMETRY GENERATOR
# ==========================================================

def _build_sphere_geometry(lat_steps=6, lon_steps=12):
    """Build 3D vertices and edge indices for a holographic geodesic wireframe."""
    vertices = []
    edges = []

    # North pole (index 0) and South pole (index 1)
    vertices.append([0.0, 1.0, 0.0])
    vertices.append([0.0, -1.0, 0.0])

    ring_indices = []
    for i in range(1, lat_steps):
        phi = math.pi * i / lat_steps
        y = math.cos(phi)
        r = math.sin(phi)
        ring = []
        for j in range(lon_steps):
            theta = 2.0 * math.pi * j / lon_steps
            x = r * math.cos(theta)
            z = r * math.sin(theta)
            ring.append(len(vertices))
            vertices.append([x, y, z])
        ring_indices.append(ring)

    # Latitude rings
    for ring in ring_indices:
        for j in range(lon_steps):
            edges.append((ring[j], ring[(j + 1) % lon_steps]))

    # Longitude meridians
    for j in range(lon_steps):
        edges.append((0, ring_indices[0][j]))
        for i in range(len(ring_indices) - 1):
            edges.append((ring_indices[i][j], ring_indices[i + 1][j]))
        edges.append((ring_indices[-1][j], 1))

    return np.array(vertices, dtype=np.float64), edges


def _build_octahedron_geometry():
    """Build inner crystalline core vertices and edges."""
    vertices = np.array(
        [
            [0.0, 1.0, 0.0],
            [0.0, -1.0, 0.0],
            [1.0, 0.0, 0.0],
            [-1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0],
            [0.0, 0.0, -1.0],
        ],
        dtype=np.float64,
    )
    edges = [
        (0, 2), (0, 3), (0, 4), (0, 5),
        (1, 2), (1, 3), (1, 4), (1, 5),
        (2, 4), (4, 3), (3, 5), (5, 2),
    ]
    return vertices, edges


def _build_ring_geometry(segments=36, tilt_x=0.0, tilt_z=0.0):
    """Build a 3D tilted orbital ring."""
    pts = []
    cx, sx = math.cos(tilt_x), math.sin(tilt_x)
    cz, sz = math.cos(tilt_z), math.sin(tilt_z)
    rx_mat = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    rz_mat = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    tilt = rz_mat @ rx_mat

    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        p = tilt @ np.array([math.cos(a), 0.0, math.sin(a)])
        pts.append(p)
    edges = [(i, (i + 1) % segments) for i in range(segments)]
    return np.array(pts, dtype=np.float64), edges


# ==========================================================
# COLOR PALETTES BY OPERATIONAL STATE
# ==========================================================

STATE_THEMES = {
    "STANDBY": {
        "primary": "#00d8ff",
        "secondary": "#0c6a88",
        "back_wire": "#09374c",
        "accent": "#85f1ff",
        "panel_border": "#0d5c78",
        "badge_bg": "#062333",
    },
    "LISTENING": {
        "primary": "#00f6ff",
        "secondary": "#008fb8",
        "back_wire": "#0a4259",
        "accent": "#b0ffff",
        "panel_border": "#0098bd",
        "badge_bg": "#052d3d",
    },
    "THINKING": {
        "primary": "#ffb703",
        "secondary": "#9e6700",
        "back_wire": "#4a3004",
        "accent": "#ffe28a",
        "panel_border": "#a86f00",
        "badge_bg": "#2e1e03",
    },
    "SPEAKING": {
        "primary": "#00ffa6",
        "secondary": "#008a62",
        "back_wire": "#074231",
        "accent": "#a6ffe0",
        "panel_border": "#009c6d",
        "badge_bg": "#052e22",
    },
    "EXECUTING": {
        "primary": "#38ff7a",
        "secondary": "#15873e",
        "back_wire": "#0b4220",
        "accent": "#b0ffca",
        "panel_border": "#1da650",
        "badge_bg": "#072b14",
    },
    "WEB ACCESS": {
        "primary": "#58a6ff",
        "secondary": "#26599e",
        "back_wire": "#10284a",
        "accent": "#b3d7ff",
        "panel_border": "#3672c4",
        "badge_bg": "#091d38",
    },
    "ERROR": {
        "primary": "#ff4757",
        "secondary": "#961c2a",
        "back_wire": "#4a0e16",
        "accent": "#ffa6ae",
        "panel_border": "#b52435",
        "badge_bg": "#330a10",
    },
}


# ==========================================================
# HOLOGRAPHIC HUD CLASS
# ==========================================================

class JarvisHUD:
    """Floating Iron-Man-style 3D holographic HUD triggered on JARVIS wake-up."""

    WIDTH = 920
    HEIGHT = 580
    TRANSPARENT_KEY = "#010101"
    PANEL_BG = "#020b16"
    SUBPANEL_BG = "#041222"
    TARGET_ALPHA = 0.93

    def __init__(self, model_name="gemma3:4b"):
        self.events = queue.Queue()
        self.root = None
        self.canvas = None
        self.visible = False
        self._running = True

        self.status = "STANDBY"
        self.message = "AT YOUR SERVICE"
        self.user_text = ""
        self.model_name = model_name

        # Animation state
        self.angle = 0.0
        self.core_rx = 0.35
        self.core_ry = 0.0
        self.core_rz = 0.15
        self.alpha = 0.0
        self.fading_out = False
        self.boot_progress = 0.0
        self.scan_y = 20.0

        # Audio reactivity
        self.audio_level = 0.0
        self.smooth_audio = 0.0
        self.audio_bands = np.zeros(36, dtype=np.float64)
        self.smooth_bands = np.zeros(36, dtype=np.float64)

        # Telemetry & session state
        self.metrics = SystemMetrics()
        self.cpu_history = [12.0] * 28
        self.audio_history = [0.0] * 28
        self.wake_count = 0
        self.session_start = None

        # Precomputed 3D meshes
        self.sphere_verts, self.sphere_edges = _build_sphere_geometry(6, 12)
        self.core_verts, self.core_edges = _build_octahedron_geometry()
        self.ring1_verts, self.ring1_edges = _build_ring_geometry(36, tilt_x=0.58, tilt_z=0.32)
        self.ring2_verts, self.ring2_edges = _build_ring_geometry(36, tilt_x=-0.52, tilt_z=-0.44)

        # Drag state
        self._drag_x = 0
        self._drag_y = 0

        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    # ----------------------------------------------------------
    # THREAD-SAFE PUBLIC API
    # ----------------------------------------------------------

    def show(self):
        self.events.put(("show", None))

    def hide(self):
        self.events.put(("hide", None))

    def set_status(self, status):
        self.events.put(("status", str(status).upper().strip()))

    def set_message(self, message):
        self.events.put(("message", str(message).strip()))

    def set_user_text(self, text):
        self.events.put(("user_text", str(text).strip()))

    def set_audio_level(self, level, bands=None):
        self.events.put(("audio", (float(level), bands)))

    def set_model(self, model_name):
        self.events.put(("model", str(model_name)))

    def stop(self):
        self._running = False
        self.events.put(("stop", None))
        if self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(timeout=1.5)

    # ----------------------------------------------------------
    # TKINTER LIFECYCLE
    # ----------------------------------------------------------

    def _run(self):
        root = tk.Tk()
        self.root = root
        root.title("J.A.R.V.I.S Holographic Interface")
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-transparentcolor", self.TRANSPARENT_KEY)
        root.attributes("-alpha", 0.0)
        root.configure(bg=self.TRANSPARENT_KEY)

        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        x = max(0, (sw - self.WIDTH) // 2)
        y = max(0, (sh - self.HEIGHT) // 2)
        root.geometry(f"{self.WIDTH}x{self.HEIGHT}+{x}+{y}")

        self.canvas = tk.Canvas(
            root,
            width=self.WIDTH,
            height=self.HEIGHT,
            bg=self.TRANSPARENT_KEY,
            highlightthickness=0,
        )
        self.canvas.pack(fill="both", expand=True)

        # Mouse drag & close interactions
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        root.bind("<Escape>", lambda _e: self.hide())

        root.withdraw()
        root.after(20, self._process_events)
        root.after(33, self._animate)
        try:
            root.mainloop()
        finally:
            self.canvas = None
            self.root = None
            del root

    def _on_press(self, event):
        # Check close button hotspot (top-right corner around 876, 38)
        if 856 <= event.x <= 896 and 20 <= event.y <= 56:
            self.hide()
            return
        self._drag_x = event.x
        self._drag_y = event.y

    def _on_drag(self, event):
        dx = event.x - self._drag_x
        dy = event.y - self._drag_y
        new_x = self.root.winfo_x() + dx
        new_y = self.root.winfo_y() + dy
        self.root.geometry(f"+{new_x}+{new_y}")

    def _process_events(self):
        if not self._running:
            try:
                self.root.destroy()
            except Exception:
                pass
            return

        try:
            while True:
                event, value = self.events.get_nowait()

                if event == "show":
                    was_hidden = not self.visible or self.fading_out
                    self.fading_out = False
                    self.visible = True
                    if was_hidden:
                        self.boot_progress = 0.0
                        self.alpha = 0.0
                        self.wake_count += 1
                        self.session_start = time.monotonic()
                        self.root.attributes("-alpha", 0.0)
                    self.root.deiconify()
                    self.root.lift()
                    self.root.attributes("-topmost", True)

                elif event == "hide":
                    if self.visible:
                        self.fading_out = True

                elif event == "status":
                    self.status = value
                    if value != "LISTENING" and value != "SPEAKING":
                        self.audio_level = 0.0

                elif event == "message":
                    self.message = value

                elif event == "user_text":
                    self.user_text = value

                elif event == "audio":
                    level, bands = value
                    self.audio_level = max(0.0, min(1.0, level))
                    if bands is not None and len(bands) > 0:
                        arr = np.asarray(bands, dtype=np.float64)
                        if len(arr) != 36:
                            arr = np.interp(
                                np.linspace(0, len(arr) - 1, 36),
                                np.arange(len(arr)),
                                arr,
                            )
                        self.audio_bands = np.clip(arr, 0.0, 1.0)

                elif event == "model":
                    self.model_name = value

                elif event == "stop":
                    self._running = False
                    self.root.destroy()
                    return

        except queue.Empty:
            pass

        self.root.after(20, self._process_events)

    # ----------------------------------------------------------
    # 3D PROJECTION & RENDERING HELPERS
    # ----------------------------------------------------------

    @staticmethod
    def _rotation_matrix(rx, ry, rz):
        cx, sx = math.cos(rx), math.sin(rx)
        cy, sy = math.cos(ry), math.sin(ry)
        cz, sz = math.cos(rz), math.sin(rz)
        mx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
        my = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
        mz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
        return mz @ my @ mx

    def _project_points(self, pts, rot, scale, cx, cy, fov=360.0, z_cam=290.0):
        rotated = pts @ rot.T * scale
        z_vals = z_cam - rotated[:, 2]
        z_vals = np.maximum(z_vals, 40.0)
        factor = fov / z_vals
        sx = cx + rotated[:, 0] * factor
        sy = cy - rotated[:, 1] * factor
        return sx, sy, rotated[:, 2]

    @staticmethod
    def _chamfer_coords(x1, y1, x2, y2, c):
        return [
            x1 + c, y1,
            x2 - c, y1,
            x2, y1 + c,
            x2, y2 - c,
            x2 - c, y2,
            x1 + c, y2,
            x1, y2 - c,
            x1, y1 + c,
        ]

    def _draw_corner_brackets(self, x1, y1, x2, y2, length, color, width=2):
        c = self.canvas
        # Top-left
        c.create_line(x1, y1 + length, x1, y1, x1 + length, y1, fill=color, width=width)
        # Top-right
        c.create_line(x2 - length, y1, x2, y1, x2, y1 + length, fill=color, width=width)
        # Bottom-right
        c.create_line(x2, y2 - length, x2, y2, x2 - length, y2, fill=color, width=width)
        # Bottom-left
        c.create_line(x1 + length, y2, x1, y2, x1, y2 - length, fill=color, width=width)

    def _draw_progress_bar(self, x, y, w, h, ratio, fill_color, border_color):
        c = self.canvas
        ratio = max(0.0, min(1.0, ratio))
        c.create_rectangle(x, y, x + w, y + h, outline=border_color, fill="#020c18", width=1)
        inner_w = int((w - 4) * ratio)
        if inner_w > 0:
            c.create_rectangle(x + 2, y + 2, x + 2 + inner_w, y + h - 2, outline="", fill=fill_color)

    # ----------------------------------------------------------
    # MAIN ANIMATION LOOP (~30 FPS)
    # ----------------------------------------------------------

    def _animate(self):
        if not self._running:
            return

        if self.visible:
            # Handle fade-in / fade-out alpha
            if self.fading_out:
                self.alpha = max(0.0, self.alpha - 0.11)
                self.root.attributes("-alpha", self.alpha)
                if self.alpha <= 0.01:
                    self.fading_out = False
                    self.visible = False
                    self.root.withdraw()
                    self.root.after(33, self._animate)
                    return
            else:
                if self.alpha < self.TARGET_ALPHA:
                    self.alpha = min(self.TARGET_ALPHA, self.alpha + 0.10)
                    self.root.attributes("-alpha", self.alpha)
                if self.boot_progress < 1.0:
                    self.boot_progress = min(1.0, self.boot_progress + 0.065)

            self._update_state_dynamics()
            self._render_frame()

        self.root.after(33, self._animate)

    def _update_state_dynamics(self):
        prev_poll = self.metrics._last_poll
        self.metrics.poll(min_interval=0.8)
        if self.metrics._last_poll != prev_poll:
            self.cpu_history.append(self.metrics.cpu_percent)
            if len(self.cpu_history) > 28:
                self.cpu_history.pop(0)

        # Synthetic organic audio pulse when SPEAKING or THINKING without mic input
        t = time.monotonic()
        if self.status == "SPEAKING":
            speech_env = 0.38 + 0.32 * abs(math.sin(t * 7.5)) + 0.18 * math.sin(t * 17.3)
            target_level = max(self.audio_level, speech_env)
            synth_bands = np.array([
                0.22 + 0.58 * abs(math.sin(t * 8.2 + i * 0.45)) * abs(math.cos(t * 3.1 - i * 0.2))
                for i in range(36)
            ])
            target_bands = np.maximum(self.audio_bands, synth_bands)
        elif self.status == "LISTENING":
            idle_hum = 0.06 + 0.04 * math.sin(t * 3.0)
            target_level = max(self.audio_level, idle_hum)
            idle_bands = np.array([
                0.08 + 0.06 * abs(math.sin(t * 4.0 + i * 0.3))
                for i in range(36)
            ])
            target_bands = np.maximum(self.audio_bands, idle_bands)
        elif self.status in ("THINKING", "WEB ACCESS"):
            target_level = 0.25 + 0.15 * math.sin(t * 6.0)
            target_bands = np.array([
                0.15 + 0.35 * (0.5 + 0.5 * math.sin(t * 9.0 + i * 0.52))
                for i in range(36)
            ])
        else:
            target_level = self.audio_level
            target_bands = self.audio_bands * 0.85

        self.smooth_audio = self.smooth_audio * 0.68 + target_level * 0.32
        self.smooth_bands = self.smooth_bands * 0.65 + target_bands * 0.35

        # Update audio mini-history every few frames
        if int(self.angle) % 4 == 0:
            self.audio_history.append(self.smooth_audio * 100.0)
            if len(self.audio_history) > 28:
                self.audio_history.pop(0)

        # Rotation speed by state
        speed_mult = {
            "STANDBY": 0.7,
            "LISTENING": 1.3 + self.smooth_audio * 1.6,
            "THINKING": 2.6,
            "SPEAKING": 1.7 + self.smooth_audio * 1.4,
            "EXECUTING": 2.1,
            "WEB ACCESS": 2.4,
            "ERROR": 2.8,
        }.get(self.status, 1.0)

        self.angle = (self.angle + 1.8 * speed_mult) % 360.0
        self.core_ry += 0.025 * speed_mult
        self.core_rx += 0.011 * speed_mult
        self.core_rz += 0.007 * speed_mult

        self.scan_y += 4.2
        if self.scan_y > self.HEIGHT - 24:
            self.scan_y = 24.0

    # ----------------------------------------------------------
    # FRAME RENDERER
    # ----------------------------------------------------------

    def _render_frame(self):
        c = self.canvas
        c.delete("all")

        theme = STATE_THEMES.get(self.status, STATE_THEMES["STANDBY"])
        primary = theme["primary"]
        secondary = theme["secondary"]
        back_wire = theme["back_wire"]
        accent = theme["accent"]
        panel_border = theme["panel_border"]
        badge_bg = theme["badge_bg"]

        # 1. Outer Holographic Chamfered Frame
        outer_pts = self._chamfer_coords(10, 10, self.WIDTH - 10, self.HEIGHT - 10, 28)
        c.create_polygon(outer_pts, fill=self.PANEL_BG, outline=primary, width=2)

        inner_pts = self._chamfer_coords(17, 17, self.WIDTH - 17, self.HEIGHT - 17, 24)
        c.create_polygon(inner_pts, fill="", outline=secondary, width=1)

        # Subtle holographic horizontal grid lines
        for gy in range(92, 444, 24):
            c.create_line(26, gy, self.WIDTH - 26, gy, fill="#06192b", width=1)

        # Animated holographic projector scan beam
        sy = int(self.scan_y)
        c.create_line(24, sy, self.WIDTH - 24, sy, fill=secondary, width=1)

        # 2. Top Header Bar
        c.create_text(
            42, 34, anchor="w",
            text="SYS.CORE // MARK VII",
            fill=accent, font=("Consolas", 9, "bold"),
        )
        c.create_text(
            42, 52, anchor="w",
            text=f"AI ENGINE: {self.model_name.upper()}",
            fill=secondary, font=("Consolas", 9),
        )

        cx = self.WIDTH // 2
        c.create_text(
            cx, 35,
            text="J . A . R . V . I . S",
            fill=primary, font=("Segoe UI", 22, "bold"),
        )
        c.create_text(
            cx, 58,
            text="HOLOGRAPHIC NEURAL INTERFACE",
            fill=accent, font=("Consolas", 8, "bold"),
        )

        now_dt = datetime.now()
        c.create_text(
            844, 34, anchor="e",
            text=now_dt.strftime("%H:%M:%S"),
            fill=primary, font=("Consolas", 13, "bold"),
        )
        c.create_text(
            844, 52, anchor="e",
            text=now_dt.strftime("%Y-%m-%d").upper(),
            fill=secondary, font=("Consolas", 8),
        )

        # Close / Dismiss hotspot
        c.create_rectangle(860, 26, 888, 52, outline=panel_border, fill=badge_bg, width=1)
        c.create_text(874, 39, text="×", fill=accent, font=("Segoe UI", 13, "bold"))

        # Header divider
        c.create_line(28, 74, 320, 74, fill=panel_border, width=1)
        c.create_line(320, 74, 338, 82, 582, 82, 600, 74, fill=primary, width=2)
        c.create_line(600, 74, self.WIDTH - 28, 74, fill=panel_border, width=1)

        # 3. Left Wing — System Telemetry
        self._render_left_panel(theme)

        # 4. Right Wing — Voice & Neural Matrix
        self._render_right_panel(theme)

        # 5. Centerpiece — 3D Holographic Core & Spectrum
        self._render_center_core(theme)

        # 6. Bottom Comms Console
        self._render_comms_console(theme)

        # 7. Boot Materialization Sweep
        if self.boot_progress < 1.0:
            r_boot = 25 + 460 * self.boot_progress
            c.create_oval(
                cx - r_boot, 264 - r_boot * 0.62,
                cx + r_boot, 264 + r_boot * 0.62,
                outline=accent, width=2,
            )

    def _render_left_panel(self, theme):
        c = self.canvas
        x1, y1, x2, y2 = 32, 94, 248, 436
        pts = self._chamfer_coords(x1, y1, x2, y2, 14)
        c.create_polygon(pts, fill=self.SUBPANEL_BG, outline=theme["panel_border"], width=1)
        self._draw_corner_brackets(x1, y1, x2, y2, 12, theme["primary"], width=2)

        c.create_text(
            x1 + 14, y1 + 18, anchor="w",
            text="SYSTEM TELEMETRY",
            fill=theme["accent"], font=("Consolas", 10, "bold"),
        )
        c.create_line(x1 + 12, y1 + 31, x2 - 12, y1 + 31, fill=theme["panel_border"], width=1)

        # CPU
        c.create_text(x1 + 14, y1 + 52, anchor="w", text="CPU CORE", fill=theme["secondary"], font=("Consolas", 8, "bold"))
        c.create_text(x2 - 14, y1 + 52, anchor="e", text=f"{self.metrics.cpu_percent:4.1f}%", fill=theme["primary"], font=("Consolas", 9, "bold"))
        self._draw_progress_bar(x1 + 14, y1 + 64, 188, 10, self.metrics.cpu_percent / 100.0, theme["primary"], theme["panel_border"])

        # RAM
        c.create_text(x1 + 14, y1 + 96, anchor="w", text="MEMORY", fill=theme["secondary"], font=("Consolas", 8, "bold"))
        ram_lbl = f"{self.metrics.ram_used_gb:.1f}/{self.metrics.ram_total_gb:.0f}G"
        c.create_text(x2 - 14, y1 + 96, anchor="e", text=ram_lbl, fill=theme["primary"], font=("Consolas", 9, "bold"))
        self._draw_progress_bar(x1 + 14, y1 + 108, 188, 10, self.metrics.ram_percent / 100.0, theme["primary"], theme["panel_border"])

        # Audio Gain
        c.create_text(x1 + 14, y1 + 140, anchor="w", text="AUDIO GAIN", fill=theme["secondary"], font=("Consolas", 8, "bold"))
        c.create_text(x2 - 14, y1 + 140, anchor="e", text=f"{int(self.smooth_audio * 100):3d}%", fill=theme["accent"], font=("Consolas", 9, "bold"))
        self._draw_progress_bar(x1 + 14, y1 + 152, 188, 10, self.smooth_audio, theme["accent"], theme["panel_border"])

        # Signal History Graph
        c.create_text(x1 + 14, y1 + 186, anchor="w", text="ACTIVITY TRACE", fill=theme["secondary"], font=("Consolas", 8, "bold"))
        gx1, gy1, gx2, gy2 = x1 + 14, y1 + 200, x2 - 14, y1 + 286
        c.create_rectangle(gx1, gy1, gx2, gy2, outline=theme["panel_border"], fill="#020912", width=1)
        c.create_line(gx1, (gy1 + gy2) // 2, gx2, (gy1 + gy2) // 2, fill="#072236", dash=(3, 3))

        # Plot CPU trace & Audio trace
        step = (gx2 - gx1 - 4) / max(1, len(self.cpu_history) - 1)
        cpu_pts = []
        aud_pts = []
        for idx, val in enumerate(self.cpu_history):
            px = gx1 + 2 + idx * step
            py = gy2 - 4 - (min(100.0, val) / 100.0) * (gy2 - gy1 - 8)
            cpu_pts.extend([px, py])
        for idx, val in enumerate(self.audio_history):
            px = gx1 + 2 + idx * step
            py = gy2 - 4 - (min(100.0, val) / 100.0) * (gy2 - gy1 - 8)
            aud_pts.extend([px, py])

        if len(cpu_pts) >= 4:
            c.create_line(*cpu_pts, fill=theme["secondary"], width=1.5, smooth=True)
        if len(aud_pts) >= 4:
            c.create_line(*aud_pts, fill=theme["primary"], width=2, smooth=True)

        c.create_text(
            x1 + 14, y2 - 28, anchor="w",
            text="LINK: OLLAMA LOCALHOST",
            fill=theme["secondary"], font=("Consolas", 8),
        )
        c.create_text(
            x1 + 14, y2 - 13, anchor="w",
            text="PROTOCOL: VOICE + HUD",
            fill=theme["accent"], font=("Consolas", 8),
        )

    def _render_right_panel(self, theme):
        c = self.canvas
        x1, y1, x2, y2 = 672, 94, 888, 436
        pts = self._chamfer_coords(x1, y1, x2, y2, 14)
        c.create_polygon(pts, fill=self.SUBPANEL_BG, outline=theme["panel_border"], width=1)
        self._draw_corner_brackets(x1, y1, x2, y2, 12, theme["primary"], width=2)

        c.create_text(
            x1 + 14, y1 + 18, anchor="w",
            text="NEURAL & VOICE",
            fill=theme["accent"], font=("Consolas", 10, "bold"),
        )
        c.create_line(x1 + 12, y1 + 31, x2 - 12, y1 + 31, fill=theme["panel_border"], width=1)

        elapsed = int(time.monotonic() - self.session_start) if self.session_start else 0
        mm, ss = divmod(elapsed, 60)

        c.create_text(x1 + 14, y1 + 52, anchor="w", text=f"MODE    : {self.status}", fill=theme["primary"], font=("Consolas", 9, "bold"))
        c.create_text(x1 + 14, y1 + 70, anchor="w", text=f"WAKEUPS : {self.wake_count:02d}", fill=theme["accent"], font=("Consolas", 9))
        c.create_text(x1 + 14, y1 + 88, anchor="w", text=f"SESSION : {mm:02d}:{ss:02d}", fill=theme["secondary"], font=("Consolas", 9))

        # 18-bar Equalizer
        c.create_text(x1 + 14, y1 + 114, anchor="w", text="SPECTRUM ANALYZER", fill=theme["secondary"], font=("Consolas", 8, "bold"))
        eq_x1, eq_y1, eq_x2, eq_y2 = x1 + 14, y1 + 126, x2 - 14, y1 + 190
        c.create_rectangle(eq_x1, eq_y1, eq_x2, eq_y2, outline=theme["panel_border"], fill="#020912", width=1)

        bar_count = 18
        bar_space = (eq_x2 - eq_x1 - 10) / bar_count
        for i in range(bar_count):
            b_val = self.smooth_bands[(i * 2) % 36]
            bh = max(3, int(b_val * (eq_y2 - eq_y1 - 10)))
            bx1 = eq_x1 + 5 + i * bar_space
            bx2 = bx1 + max(4, bar_space - 3)
            by2 = eq_y2 - 5
            by1 = by2 - bh
            bar_col = theme["accent"] if b_val > 0.6 else theme["primary"]
            c.create_rectangle(bx1, by1, bx2, by2, outline="", fill=bar_col)

        # Subsystems checklist
        checks = [
            ("WAKE ENGINE", "ARMED"),
            ("SPEECH I/O", "ACTIVE" if self.status in ("LISTENING", "SPEAKING") else "READY"),
            ("NEURAL CORE", "COMPUTING" if self.status == "THINKING" else "ONLINE"),
            ("HOLOGRAM", "LOCKED"),
        ]
        cy_pos = y1 + 210
        for label, state_txt in checks:
            c.create_text(x1 + 14, cy_pos, anchor="w", text=f"> {label}", fill=theme["secondary"], font=("Consolas", 8))
            c.create_text(x2 - 14, cy_pos, anchor="e", text=state_txt, fill=theme["primary"], font=("Consolas", 8, "bold"))
            cy_pos += 18

        # Mini Phase Radar
        rcx, rcy, rr = (x1 + x2) // 2, y2 - 44, 28
        c.create_oval(rcx - rr, rcy - rr, rcx + rr, rcy + rr, outline=theme["panel_border"], width=1)
        c.create_oval(rcx - rr * 0.55, rcy - rr * 0.55, rcx + rr * 0.55, rcy + rr * 0.55, outline=theme["back_wire"], width=1)
        c.create_line(rcx - rr, rcy, rcx + rr, rcy, fill=theme["back_wire"])
        c.create_line(rcx, rcy - rr, rcx, rcy + rr, fill=theme["back_wire"])
        sweep = math.radians(-self.angle * 2.0)
        c.create_line(
            rcx, rcy,
            rcx + rr * math.cos(sweep), rcy + rr * math.sin(sweep),
            fill=theme["accent"], width=2,
        )

    def _render_center_core(self, theme):
        c = self.canvas
        cx, cy = self.WIDTH // 2, 260

        primary = theme["primary"]
        secondary = theme["secondary"]
        back_wire = theme["back_wire"]
        accent = theme["accent"]

        # Outer compass degree ring
        r_outer = 158
        c.create_oval(
            cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer,
            outline=back_wire, width=1,
        )
        for i in range(72):
            deg = i * 5
            rad = math.radians(deg + self.angle * 0.25)
            r_in = r_outer - (8 if i % 6 == 0 else 4)
            col = primary if i % 6 == 0 else secondary
            c.create_line(
                cx + r_in * math.cos(rad), cy + r_in * math.sin(rad),
                cx + r_outer * math.cos(rad), cy + r_outer * math.sin(rad),
                fill=col, width=1.5 if i % 6 == 0 else 1,
            )

        # 36-bar Radial Audio Spectrum Halo
        r_spec_base = 122 + self.smooth_audio * 6.0
        for i in range(36):
            rad = math.radians(i * 10.0 - self.angle * 0.4)
            amp = self.smooth_bands[i] * 28.0 + self.smooth_audio * 6.0
            r1 = r_spec_base
            r2 = r_spec_base + max(3.0, amp)
            col = accent if self.smooth_bands[i] > 0.55 else primary
            c.create_line(
                cx + r1 * math.cos(rad), cy + r1 * math.sin(rad),
                cx + r2 * math.cos(rad), cy + r2 * math.sin(rad),
                fill=col, width=3,
            )

        # Counter-rotating segmented holographic arcs
        for start_off in (0, 120, 240):
            c.create_arc(
                cx - 112, cy - 112, cx + 112, cy + 112,
                start=(self.angle + start_off) % 360,
                extent=75,
                style="arc", outline=primary, width=2,
            )
            c.create_arc(
                cx - 102, cy - 102, cx + 102, cy + 102,
                start=(-self.angle * 1.4 + start_off + 40) % 360,
                extent=55,
                style="arc", outline=secondary, width=2,
            )

        # 3D Tilted Gyroscopic Orbital Rings
        pulse_scale = 1.0 + self.smooth_audio * 0.14
        rot_r1 = self._rotation_matrix(0.25, self.core_ry * 1.5, 0.15)
        sx1, sy1, z1 = self._project_points(self.ring1_verts, rot_r1, 90.0 * pulse_scale, cx, cy)
        for a, b in self.ring1_edges:
            col = accent if (z1[a] + z1[b]) > 0 else back_wire
            c.create_line(sx1[a], sy1[a], sx1[b], sy1[b], fill=col, width=1.5)

        rot_r2 = self._rotation_matrix(-0.2, -self.core_ry * 1.2, -0.15)
        sx2, sy2, z2 = self._project_points(self.ring2_verts, rot_r2, 95.0 * pulse_scale, cx, cy)
        for a, b in self.ring2_edges:
            col = primary if (z2[a] + z2[b]) > 0 else back_wire
            c.create_line(sx2[a], sy2[a], sx2[b], sy2[b], fill=col, width=1.5)

        # Orbiting satellite nodes on ring 1
        node_idx = int(self.angle * 0.1) % len(sx1)
        nx, ny = sx1[node_idx], sy1[node_idx]
        c.create_oval(nx - 4, ny - 4, nx + 4, ny + 4, fill=accent, outline="")

        # 3D Wireframe Geodesic Sphere
        sphere_scale = (68.0 + self.smooth_audio * 12.0) * (0.4 + 0.6 * self.boot_progress)
        rot_sphere = self._rotation_matrix(self.core_rx, self.core_ry, self.core_rz)
        spx, spy, spz = self._project_points(self.sphere_verts, rot_sphere, sphere_scale, cx, cy)

        # Depth-sort sphere edges so front edges draw over back edges
        sorted_edges = sorted(
            self.sphere_edges,
            key=lambda e: spz[e[0]] + spz[e[1]],
        )
        for a, b in sorted_edges:
            avg_z = (spz[a] + spz[b]) * 0.5
            if avg_z > 8.0:
                col, w = primary, 1.5
            elif avg_z > -12.0:
                col, w = secondary, 1.0
            else:
                col, w = back_wire, 1.0
            c.create_line(spx[a], spy[a], spx[b], spy[b], fill=col, width=w)

        # Inner Counter-Rotating Crystalline Core
        core_scale = 34.0 + self.smooth_audio * 10.0
        rot_core = self._rotation_matrix(-self.core_rx * 1.4, -self.core_ry * 1.8, self.core_rz)
        crx, cry, crz = self._project_points(self.core_verts, rot_core, core_scale, cx, cy)
        for a, b in self.core_edges:
            col = accent if (crz[a] + crz[b]) > 0 else secondary
            c.create_line(crx[a], cry[a], crx[b], cry[b], fill=col, width=2)

        # Luminous Core Center Singularity
        r_glow = 7 + self.smooth_audio * 6
        c.create_oval(cx - r_glow * 1.8, cy - r_glow * 1.8, cx + r_glow * 1.8, cy + r_glow * 1.8, outline=primary, width=1)
        c.create_oval(cx - r_glow, cy - r_glow, cx + r_glow, cy + r_glow, fill=accent, outline=primary, width=2)

        # Status Badge beneath core
        bx1, by1, bx2, by2 = cx - 94, 424, cx + 94, 448
        badge_pts = self._chamfer_coords(bx1, by1, bx2, by2, 7)
        c.create_polygon(badge_pts, fill=theme["badge_bg"], outline=primary, width=1.5)
        c.create_text(
            cx, 436,
            text=f"[  {self.status}  ]",
            fill=accent, font=("Consolas", 10, "bold"),
        )

    def _render_comms_console(self, theme):
        c = self.canvas
        x1, y1, x2, y2 = 32, 456, self.WIDTH - 32, 554
        pts = self._chamfer_coords(x1, y1, x2, y2, 12)
        c.create_polygon(pts, fill=self.SUBPANEL_BG, outline=theme["panel_border"], width=1)
        self._draw_corner_brackets(x1, y1, x2, y2, 10, theme["primary"], width=1.5)

        c.create_text(
            x1 + 14, y1 + 14, anchor="w",
            text="TRANSMISSION LOG",
            fill=theme["secondary"], font=("Consolas", 8, "bold"),
        )
        c.create_text(
            x2 - 14, y1 + 14, anchor="e",
            text="DRAG TO MOVE  •  SAY 'GOODBYE' TO DISMISS",
            fill=theme["back_wire"] if self.status == "STANDBY" else theme["secondary"],
            font=("Consolas", 8),
        )

        # User line
        user_display = self.user_text if self.user_text else "Awaiting voice input..."
        if len(user_display) > 95:
            user_display = user_display[:92] + "..."
        c.create_text(
            x1 + 16, y1 + 35, anchor="w",
            text=f"YOU    > {user_display}",
            fill=theme["accent"], font=("Consolas", 10, "bold"),
        )

        # JARVIS wrapped response (up to 2 lines)
        msg_lines = textwrap.wrap(self.message or "AT YOUR SERVICE", width=96)
        line1 = msg_lines[0] if len(msg_lines) >= 1 else ""
        line2 = msg_lines[1] if len(msg_lines) >= 2 else ""
        if len(msg_lines) > 2:
            line2 = line2[:93] + "..."

        c.create_text(
            x1 + 16, y1 + 57, anchor="w",
            text=f"JARVIS > {line1}",
            fill=theme["primary"], font=("Consolas", 10),
        )
        if line2:
            c.create_text(
                x1 + 16, y1 + 76, anchor="w",
                text=f"         {line2}",
                fill=theme["primary"], font=("Consolas", 10),
            )


# ==========================================================
# STANDALONE HOLOGRAPHIC PREVIEW DEMO
# ==========================================================

if __name__ == "__main__":
    hud = JarvisHUD(model_name="gemma3:4b")
    hud.show()
    hud.set_status("LISTENING")
    hud.set_user_text("Hey JARVIS, run system diagnostics")
    hud.set_message("Holographic interface initialized. Listening for your command...")

    try:
        stages = [
            (2.8, "LISTENING", "Hey JARVIS, what is my system status?", "Listening to voice input..."),
            (2.5, "THINKING", "Hey JARVIS, what is my system status?", "Connecting to neural core and evaluating telemetry..."),
            (3.2, "SPEAKING", "Hey JARVIS, what is my system status?", "All systems are nominal. CPU and memory telemetry are operating within optimal thresholds."),
            (2.0, "EXECUTING", "Open calculator", "Launching calculator subsystem..."),
        ]
        for duration, state, user_msg, jarvis_msg in stages:
            hud.set_status(state)
            hud.set_user_text(user_msg)
            hud.set_message(jarvis_msg)
            end_t = time.monotonic() + duration
            while time.monotonic() < end_t:
                t = time.monotonic()
                if state == "LISTENING":
                    lvl = 0.25 + 0.45 * abs(math.sin(t * 6.5))
                    bands = [0.2 + 0.65 * abs(math.sin(t * 7.0 + i * 0.4)) for i in range(36)]
                    hud.set_audio_level(lvl, bands)
                time.sleep(0.05)

        hud.set_status("STANDBY")
        hud.set_message("Demo complete. Dematerializing projection.")
        time.sleep(1.5)
        hud.hide()
        time.sleep(0.8)
    except KeyboardInterrupt:
        pass
    finally:
        hud.stop()
