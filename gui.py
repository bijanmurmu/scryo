"""Desktop control panel for scryo (standard-library tkinter)."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from hive65_device import HIVE65_KEYS
from screen_sampler import ColorSettings, list_monitors
from screen_sync import SyncConfig, SyncRunner


class Hive65SyncGUI:
    """Live preview and parameter control window for Kreo Hive 65 screen sync."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("scryo")
        self.root.configure(bg="#111318")
        self.root.resizable(False, False)

        self._runner: SyncRunner | None = None
        self._worker: threading.Thread | None = None
        self._key_rects: list[int] = []
        self._latest_colors: list[tuple[int, int, int]] = [(24, 28, 36)] * len(HIVE65_KEYS)
        self._color_lock = threading.Lock()
        self._monitors = list_monitors()

        self.mode_var = tk.StringVar(value="zone")
        self.monitor_var = tk.StringVar(value=self._format_monitor(self._monitors[0]))
        self.fps_var = tk.DoubleVar(value=20.0)
        self.brightness_var = tk.DoubleVar(value=0.85)
        self.smoothing_var = tk.DoubleVar(value=0.30)
        self.saturation_var = tk.DoubleVar(value=1.35)
        self.crop_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="Ready (RAM-only CMD 0x08 — zero flash writes)")

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll_preview()

    @staticmethod
    def _format_monitor(m) -> str:
        return f"Display {m.index}: {m.width}x{m.height}"

    def _build_ui(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#111318")
        style.configure("TLabel", background="#111318", foreground="#e6edf3", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 14, "bold"), foreground="#ffffff")
        style.configure("Status.TLabel", font=("Segoe UI", 9), foreground="#8b949e")
        style.configure("TCheckbutton", background="#111318", foreground="#e6edf3")

        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="scryo", style="Title.TLabel").pack(side="left")
        self.toggle_btn = tk.Button(
            header,
            text="Start Sync",
            command=self._toggle,
            bg="#238636",
            fg="#ffffff",
            activebackground="#2ea043",
            activeforeground="#ffffff",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            padx=16,
            pady=6,
            cursor="hand2",
        )
        self.toggle_btn.pack(side="right")

        # 67-key live preview canvas
        self.canvas = tk.Canvas(outer, width=688, height=232, bg="#0b0d11", highlightthickness=1, highlightbackground="#282e38")
        self.canvas.pack(pady=(0, 14))
        self._draw_keyboard_layout()

        controls = ttk.Frame(outer)
        controls.pack(fill="x")

        # Mode & monitor row
        row1 = ttk.Frame(controls)
        row1.pack(fill="x", pady=(0, 10))
        ttk.Label(row1, text="Mode:").pack(side="left", padx=(0, 6))
        for label, val in (("Per-Key Zone", "zone"), ("Screen Edge", "edge"), ("Whole Ambient", "ambient")):
            rb = tk.Radiobutton(
                row1,
                text=label,
                value=val,
                variable=self.mode_var,
                command=self._sync_live_settings,
                bg="#111318",
                fg="#e6edf3",
                selectcolor="#1f6feb",
                activebackground="#111318",
                activeforeground="#ffffff",
                font=("Segoe UI", 9),
            )
            rb.pack(side="left", padx=(0, 10))

        ttk.Label(row1, text="Monitor:").pack(side="left", padx=(12, 6))
        mon_menu = ttk.Combobox(
            row1,
            textvariable=self.monitor_var,
            values=[self._format_monitor(m) for m in self._monitors],
            state="readonly",
            width=20,
        )
        mon_menu.pack(side="left")

        # Sliders
        self._add_slider(controls, "Brightness", self.brightness_var, 0.10, 1.00, 0.05)
        self._add_slider(controls, "Smoothing", self.smoothing_var, 0.00, 0.85, 0.05)
        self._add_slider(controls, "Saturation", self.saturation_var, 0.80, 2.00, 0.05)
        self._add_slider(controls, "Target FPS", self.fps_var, 5.0, 30.0, 1.0)

        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(10, 0))
        ttk.Checkbutton(
            bottom,
            text="Ignore black letterbox bars",
            variable=self.crop_var,
            command=self._sync_live_settings,
        ).pack(side="left")
        ttk.Label(bottom, textvariable=self.status_var, style="Status.TLabel").pack(side="right")

    def _add_slider(
        self, parent: ttk.Frame, label: str, var: tk.DoubleVar, lo: float, hi: float, res: float
    ) -> None:
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=f"{label}:", width=12).pack(side="left")
        val_lbl = ttk.Label(row, text=f"{var.get():.2f}", width=6)
        val_lbl.pack(side="right")

        def _on_move(_v: str) -> None:
            val_lbl.configure(text=f"{var.get():.0f}" if res >= 1.0 else f"{var.get():.2f}")
            self._sync_live_settings()

        scale = tk.Scale(
            row,
            variable=var,
            from_=lo,
            to=hi,
            resolution=res,
            orient="horizontal",
            showvalue=False,
            bg="#111318",
            fg="#e6edf3",
            troughcolor="#21262d",
            highlightthickness=0,
            sliderlength=16,
            command=_on_move,
        )
        scale.pack(side="left", fill="x", expand=True, padx=8)
        val_lbl.configure(text=f"{var.get():.0f}" if res >= 1.0 else f"{var.get():.2f}")

    def _draw_keyboard_layout(self) -> None:
        pad_x, pad_y = 14, 14
        unit = 41
        gap = 4
        # Compute physical x offsets per row using exact key widths.
        row_x = {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0}
        self._key_rects.clear()
        for key in HIVE65_KEYS:
            if key.phys_col >= 13 and key.row == 4 and row_x[4] < 13.0:
                row_x[4] = 13.0
            if key.phys_col == 15 and row_x[key.row] < 15.0:
                row_x[key.row] = 15.0
            if key.phys_col == 14 and key.row == 3 and row_x[3] < 14.0:
                row_x[3] = 14.0

            x0 = pad_x + row_x[key.row] * unit
            y0 = pad_y + key.row * unit
            w = key.width_u * unit - gap
            h = unit - gap
            rect = self.canvas.create_rectangle(x0, y0, x0 + w, y0 + h, fill="#181c24", outline="#30363d", width=1)
            short = key.logical_id[:4] if len(key.logical_id) > 4 else key.logical_id
            self.canvas.create_text(x0 + w / 2, y0 + h / 2, text=short, fill="#c9d1d9", font=("Segoe UI", 7))
            self._key_rects.append(rect)
            row_x[key.row] += key.width_u

    def _sync_live_settings(self) -> None:
        if not self._runner:
            return
        self._runner.update_settings(
            mode=self.mode_var.get(),
            brightness=float(self.brightness_var.get()),
            smoothing=float(self.smoothing_var.get()),
            saturation=float(self.saturation_var.get()),
            trim_black_bars=bool(self.crop_var.get()),
            fps=float(self.fps_var.get()),
        )

    def _toggle(self) -> None:
        if self._runner is not None and not self._runner.is_stopped:
            self._stop_sync()
        else:
            self._start_sync()

    def _start_sync(self) -> None:
        mon_idx = 0
        sel = self.monitor_var.get()
        for m in self._monitors:
            if self._format_monitor(m) == sel:
                mon_idx = m.index
                break

        sync_cfg = SyncConfig(fps=float(self.fps_var.get()), monitor=mon_idx)
        color_cfg = ColorSettings(
            mode=self.mode_var.get(),  # type: ignore[arg-type]
            brightness=float(self.brightness_var.get()),
            smoothing=float(self.smoothing_var.get()),
            saturation=float(self.saturation_var.get()),
            trim_black_bars=bool(self.crop_var.get()),
        )

        def _on_frame(colors: list[tuple[int, int, int]]) -> None:
            with self._color_lock:
                self._latest_colors = colors

        def _on_status(msg: str) -> None:
            self.root.after(0, lambda m=msg: self.status_var.set(m))

        self._runner = SyncRunner(sync_cfg, color_cfg, on_frame=_on_frame, on_status=_on_status)
        self._worker = threading.Thread(target=self._run_worker, daemon=True)
        self._worker.start()
        self.toggle_btn.configure(text="Stop Sync", bg="#da3633", activebackground="#f85149")

    def _run_worker(self) -> None:
        assert self._runner is not None
        try:
            self._runner.run()
        finally:
            self.root.after(0, self._on_worker_stopped)

    def _on_worker_stopped(self) -> None:
        self.toggle_btn.configure(text="Start Sync", bg="#238636", activebackground="#2ea043")
        self.status_var.set("Stopped (keyboard reverts to saved lighting in ~1s)")

    def _stop_sync(self) -> None:
        if self._runner:
            self._runner.stop()

    def _poll_preview(self) -> None:
        with self._color_lock:
            colors = list(self._latest_colors)
        for rect, (r, g, b) in zip(self._key_rects, colors):
            self.canvas.itemconfigure(rect, fill=f"#{r:02x}{g:02x}{b:02x}")
        self.root.after(50, self._poll_preview)

    def _on_close(self) -> None:
        self._stop_sync()
        if self._worker and self._worker.is_alive():
            self._worker.join(timeout=1.5)
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    Hive65SyncGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
