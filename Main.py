"""
Scrcpy & ADB Controller - Lightweight Windows Desktop Control Panel
Wrapper for adb.exe and scrcpy.exe built with CustomTkinter.
Includes local JSON persistence, Display Favorites (DPI & Resolution presets),
and Wi-Fi-optimized Scrcpy streaming profiles.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

import customtkinter as ctk


APP_TITLE = "Scrcpy & ADB Controller"
DEFAULT_TCP_PORT = "5555"
DEFAULT_TABLET_DPI = "280"
SUBPROCESS_TIMEOUT_SEC = 10
CONFIG_FILENAME = "config.json"

DEFAULT_FAVORITES: list[dict[str, str]] = [
    {"name": "Default (Reset)", "dpi": "reset", "size": "reset"},
    {"name": "Tablet 280 DPI", "dpi": "280", "size": ""},
    {"name": "Compact 320 DPI", "dpi": "320", "size": ""},
    {"name": "Wide Tablet (280 · 1920x1200)", "dpi": "280", "size": "1920x1200"},
]

STREAM_PROFILES: dict[str, dict[str, str]] = {
    "Wi-Fi Smooth (Old PC)": {
        "bitrate": "1500K",
        "fps": "30",
        "max_size": "1024",
        "buffer": "60",
        "codec": "h264",
        "iframe": "1",
    },
    "Wi-Fi Low-Lag": {
        "bitrate": "2M",
        "fps": "30",
        "max_size": "1280",
        "buffer": "40",
        "codec": "h264",
        "iframe": "1",
    },
    "Wi-Fi Balanced": {
        "bitrate": "4M",
        "fps": "60",
        "max_size": "1600",
        "buffer": "50",
        "codec": "h264",
        "iframe": "1",
    },
    "USB High Quality": {
        "bitrate": "16M",
        "fps": "60",
        "max_size": "Native",
        "buffer": "0",
        "codec": "h264",
        "iframe": "0",
    },
}


def get_app_dir() -> str:
    """Return the directory containing the executable (PyInstaller) or script."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def get_windows_creation_flags() -> int:
    """Prevent console window flashes for background ADB commands on Windows."""
    if sys.platform == "win32":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return 0


@dataclass
class AdbDevice:
    serial: str
    state: str
    model: str = ""
    transport: str = ""

    @property
    def display_label(self) -> str:
        details = [self.serial]
        if self.model:
            details.append(self.model)
        details.append(f"[{self.state}]")
        return " - ".join(details)


class ScrcpyControllerApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("Dark")
        ctk.set_default_color_theme("blue")

        self.title(APP_TITLE)
        self.geometry("920x870")
        self.minsize(860, 800)

        self.app_dir = get_app_dir()
        self.config_path = os.path.join(self.app_dir, CONFIG_FILENAME)
        self.adb_path: Optional[str] = None
        self.scrcpy_path: Optional[str] = None

        self.favorites: list[dict[str, str]] = [dict(item) for item in DEFAULT_FAVORITES]
        self._suppress_profile_sync = False

        self.devices: list[AdbDevice] = []
        self.selected_serial = ctk.StringVar(value="")
        self.detected_ip = ctk.StringVar(value="Not detected")
        self.connection_status = ctk.StringVar(value="Checking ADB...")
        self.wireless_ip_var = ctk.StringVar(value="")
        self.wireless_port_var = ctk.StringVar(value=DEFAULT_TCP_PORT)
        self.pair_port_var = ctk.StringVar(value="")
        self.pair_code_var = ctk.StringVar(value="")

        self.physical_density_var = ctk.StringVar(value="--")
        self.override_density_var = ctk.StringVar(value="--")
        self.physical_size_var = ctk.StringVar(value="--")
        self.override_size_var = ctk.StringVar(value="--")

        self.selected_favorite_var = ctk.StringVar(value=DEFAULT_FAVORITES[1]["name"])
        self.custom_dpi_var = ctk.StringVar(value=DEFAULT_TABLET_DPI)
        self.custom_size_var = ctk.StringVar(value="")

        self.stream_profile_var = ctk.StringVar(value="Auto (Dynamic USB / Wi-Fi)")
        self.bitrate_var = ctk.StringVar(value="1500K")
        self.fps_var = ctk.StringVar(value="30")
        self.max_size_var = ctk.StringVar(value="1024")
        self.video_buffer_var = ctk.StringVar(value="60")
        self.render_driver_var = ctk.StringVar(value="direct3d")
        self.turn_screen_off_var = ctk.BooleanVar(value=True)
        self.stay_awake_var = ctk.BooleanVar(value=True)
        self.no_audio_var = ctk.BooleanVar(value=True)

        self.scrcpy_process: Optional[subprocess.Popen[str]] = None

        self._load_config()
        self._build_ui()
        self._refresh_favorites_menu()
        self._resolve_binaries()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(150, self.refresh_all)

    # ------------------------------------------------------------------
    # Local JSON Configuration Persistence
    # ------------------------------------------------------------------
    def _load_config(self) -> None:
        if not os.path.isfile(self.config_path):
            return

        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data: dict[str, Any] = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return

        saved_favs = data.get("favorites")
        if isinstance(saved_favs, list):
            cleaned: list[dict[str, str]] = []
            for item in saved_favs:
                if (
                    isinstance(item, dict)
                    and isinstance(item.get("name"), str)
                    and item["name"].strip()
                ):
                    cleaned.append(
                        {
                            "name": item["name"].strip(),
                            "dpi": str(item.get("dpi", "")).strip(),
                            "size": str(item.get("size", "")).strip(),
                        }
                    )
            if cleaned:
                self.favorites = cleaned

        if isinstance(data.get("wireless_ip"), str):
            self.wireless_ip_var.set(data["wireless_ip"])
        if isinstance(data.get("wireless_port"), str) and data["wireless_port"].strip():
            self.wireless_port_var.set(data["wireless_port"].strip())
        if isinstance(data.get("pair_port"), str):
            self.pair_port_var.set(data["pair_port"].strip())
        if isinstance(data.get("last_dpi"), str) and data["last_dpi"].strip():
            self.custom_dpi_var.set(data["last_dpi"].strip())
        if isinstance(data.get("last_size"), str):
            self.custom_size_var.set(data["last_size"].strip())
        if isinstance(data.get("selected_favorite"), str):
            self.selected_favorite_var.set(data["selected_favorite"])

        if isinstance(data.get("stream_profile"), str):
            self.stream_profile_var.set(data["stream_profile"])
        if isinstance(data.get("bitrate"), str):
            self.bitrate_var.set(data["bitrate"])
        if isinstance(data.get("fps"), str):
            self.fps_var.set(data["fps"])
        if isinstance(data.get("max_size"), str):
            self.max_size_var.set(data["max_size"])
        if isinstance(data.get("video_buffer"), str):
            self.video_buffer_var.set(data["video_buffer"])
        if isinstance(data.get("render_driver"), str):
            self.render_driver_var.set(data["render_driver"])
        if isinstance(data.get("turn_screen_off"), bool):
            self.turn_screen_off_var.set(data["turn_screen_off"])
        if isinstance(data.get("stay_awake"), bool):
            self.stay_awake_var.set(data["stay_awake"])
        if isinstance(data.get("no_audio"), bool):
            self.no_audio_var.set(data["no_audio"])

    def _save_config(self) -> None:
        payload = {
            "favorites": self.favorites,
            "selected_favorite": self.selected_favorite_var.get(),
            "last_dpi": self.custom_dpi_var.get().strip(),
            "last_size": self.custom_size_var.get().strip(),
            "wireless_ip": self.wireless_ip_var.get().strip(),
            "wireless_port": self.wireless_port_var.get().strip() or DEFAULT_TCP_PORT,
            "pair_port": self.pair_port_var.get().strip(),
            "stream_profile": self.stream_profile_var.get(),
            "bitrate": self.bitrate_var.get(),
            "fps": self.fps_var.get(),
            "max_size": self.max_size_var.get(),
            "video_buffer": self.video_buffer_var.get(),
            "render_driver": self.render_driver_var.get(),
            "turn_screen_off": self.turn_screen_off_var.get(),
            "stay_awake": self.stay_awake_var.get(),
            "no_audio": self.no_audio_var.get(),
        }
        try:
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
        except OSError as exc:
            self.log(f"[WARN] Could not save config.json: {exc}")

    def _on_close(self) -> None:
        self._save_config()
        self.stop_mirroring()
        self.destroy()

    # ------------------------------------------------------------------
    # Binary Discovery & Subprocess Helpers
    # ------------------------------------------------------------------
    def _find_binary(self, exe_name: str) -> Optional[str]:
        local_candidate = os.path.join(self.app_dir, exe_name)
        if os.path.isfile(local_candidate):
            return local_candidate
        return shutil.which(exe_name)

    def _resolve_binaries(self) -> None:
        adb_name = "adb.exe" if sys.platform == "win32" else "adb"
        scrcpy_name = "scrcpy.exe" if sys.platform == "win32" else "scrcpy"

        self.adb_path = self._find_binary(adb_name)
        self.scrcpy_path = self._find_binary(scrcpy_name)

        missing = []
        if not self.adb_path:
            missing.append(adb_name)
        if not self.scrcpy_path:
            missing.append(scrcpy_name)

        if missing:
            msg = (
                f"Missing {', '.join(missing)} in '{self.app_dir}' (and PATH). "
                "Place adb.exe and scrcpy.exe in the same folder as this app."
            )
            self.binary_banner.configure(
                text=msg,
                fg_color="#5C1D1D",
                text_color="#FCA5A5",
            )
            self.binary_banner.grid()
            self.log(f"[ERROR] {msg}")
        else:
            self.binary_banner.grid_remove()
            self.log(f"[INFO] Using adb: {self.adb_path}")
            self.log(f"[INFO] Using scrcpy: {self.scrcpy_path}")

    def _run_adb(
        self,
        args: list[str],
        use_selected_serial: bool = False,
        timeout: int = SUBPROCESS_TIMEOUT_SEC,
    ) -> tuple[int, str, str]:
        if not self.adb_path:
            return 1, "", "adb executable not found in application folder or PATH."

        cmd = [self.adb_path]
        if use_selected_serial:
            serial = self._get_active_serial()
            if serial:
                cmd.extend(["-s", serial])
        cmd.extend(args)

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=get_windows_creation_flags(),
            )
            return result.returncode, result.stdout.strip(), result.stderr.strip()
        except subprocess.TimeoutExpired:
            return 1, "", f"ADB command timed out after {timeout}s: {' '.join(args)}"
        except OSError as exc:
            return 1, "", f"Failed to execute adb: {exc}"

    def _get_active_serial(self) -> Optional[str]:
        label = self.selected_serial.get()
        for dev in self.devices:
            if dev.display_label == label:
                return dev.serial
        online = [d for d in self.devices if d.state == "device"]
        return online[0].serial if online else None

    def _run_in_thread(
        self,
        fn: Callable[[], None],
        button_to_disable: Optional[ctk.CTkButton] = None,
    ) -> None:
        if button_to_disable is not None:
            button_to_disable.configure(state="disabled")

        def worker() -> None:
            try:
                fn()
            finally:
                if button_to_disable is not None:
                    self.after(0, lambda: button_to_disable.configure(state="normal"))

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        # Missing binary alert banner (hidden when adb.exe & scrcpy.exe exist)
        self.binary_banner = ctk.CTkLabel(
            self,
            text="",
            corner_radius=8,
            height=38,
            padx=14,
            font=ctk.CTkFont(size=12, weight="bold"),
            wraplength=820,
        )
        self.binary_banner.grid(row=0, column=0, padx=16, pady=(12, 0), sticky="ew")
        self.binary_banner.grid_remove()

        # Header
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.grid(row=1, column=0, padx=16, pady=(14, 6), sticky="ew")
        header_frame.grid_columnconfigure(0, weight=1)

        title_lbl = ctk.CTkLabel(
            header_frame,
            text="Scrcpy & ADB Control Panel",
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        title_lbl.grid(row=0, column=0, sticky="w")

        self.status_badge = ctk.CTkLabel(
            header_frame,
            textvariable=self.connection_status,
            fg_color="#1E293B",
            text_color="#94A3B8",
            corner_radius=6,
            padx=12,
            pady=4,
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self.status_badge.grid(row=0, column=1, padx=(8, 8), sticky="e")

        self.refresh_btn = ctk.CTkButton(
            header_frame,
            text="Refresh Devices",
            width=130,
            command=lambda: self._run_in_thread(self._refresh_all_worker, self.refresh_btn),
        )
        self.refresh_btn.grid(row=0, column=2, sticky="e")

        # Main 2-column grid container
        main_frame = ctk.CTkFrame(self, fg_color="transparent")
        main_frame.grid(row=2, column=0, padx=16, pady=6, sticky="ew")
        main_frame.grid_columnconfigure(0, weight=1)
        main_frame.grid_columnconfigure(1, weight=1)

        # --- Card 1: Device & Wireless ADB ---
        device_card = ctk.CTkFrame(main_frame, corner_radius=10)
        device_card.grid(row=0, column=0, padx=(0, 8), pady=4, sticky="nsew")
        device_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            device_card,
            text="1. Device & Wireless ADB",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).grid(row=0, column=0, columnspan=2, padx=14, pady=(12, 8), sticky="w")

        ctk.CTkLabel(device_card, text="Target Device:").grid(
            row=1, column=0, padx=(14, 8), pady=5, sticky="w"
        )
        self.device_menu = ctk.CTkOptionMenu(
            device_card,
            variable=self.selected_serial,
            values=["No devices found"],
            command=lambda _: self._run_in_thread(self._refresh_device_details_worker),
        )
        self.device_menu.grid(row=1, column=1, padx=(0, 14), pady=5, sticky="ew")

        ctk.CTkLabel(device_card, text="Local Wi-Fi IP:").grid(
            row=2, column=0, padx=(14, 8), pady=5, sticky="w"
        )
        ctk.CTkLabel(
            device_card,
            textvariable=self.detected_ip,
            font=ctk.CTkFont(family="Consolas", size=13, weight="bold"),
            text_color="#38BDF8",
        ).grid(row=2, column=1, padx=(0, 14), pady=5, sticky="w")

        ctk.CTkLabel(device_card, text="Connect IP:").grid(
            row=3, column=0, padx=(14, 8), pady=5, sticky="w"
        )
        ip_port_row = ctk.CTkFrame(device_card, fg_color="transparent")
        ip_port_row.grid(row=3, column=1, padx=(0, 14), pady=5, sticky="ew")
        ip_port_row.grid_columnconfigure(0, weight=3)
        ip_port_row.grid_columnconfigure(1, weight=1)

        self.ip_entry = ctk.CTkEntry(
            ip_port_row,
            textvariable=self.wireless_ip_var,
            placeholder_text="192.168.1.x",
        )
        self.ip_entry.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        self.port_entry = ctk.CTkEntry(
            ip_port_row,
            textvariable=self.wireless_port_var,
            placeholder_text="5555",
            width=68,
        )
        self.port_entry.grid(row=0, column=1, sticky="ew")

        ctk.CTkLabel(device_card, text="Pair (Android 11+):").grid(
            row=4, column=0, padx=(14, 8), pady=5, sticky="w"
        )
        pair_row = ctk.CTkFrame(device_card, fg_color="transparent")
        pair_row.grid(row=4, column=1, padx=(0, 14), pady=5, sticky="ew")
        pair_row.grid_columnconfigure(0, weight=1)
        pair_row.grid_columnconfigure(1, weight=1)

        self.pair_port_entry = ctk.CTkEntry(
            pair_row,
            textvariable=self.pair_port_var,
            placeholder_text="Pair port",
        )
        self.pair_port_entry.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        self.pair_code_entry = ctk.CTkEntry(
            pair_row,
            textvariable=self.pair_code_var,
            placeholder_text="6-digit code",
        )
        self.pair_code_entry.grid(row=0, column=1, sticky="ew")

        pair_btn_row = ctk.CTkFrame(device_card, fg_color="transparent")
        pair_btn_row.grid(
            row=5, column=0, columnspan=2, padx=14, pady=(4, 4), sticky="ew"
        )
        pair_btn_row.grid_columnconfigure(0, weight=1)
        pair_btn_row.grid_columnconfigure(1, weight=1)

        self.pair_btn = ctk.CTkButton(
            pair_btn_row,
            text="Pair Wi-Fi (No Cable)",
            fg_color="#0F766E",
            hover_color="#115E59",
            command=lambda: self._run_in_thread(
                self._pair_wireless_adb_worker, self.pair_btn
            ),
        )
        self.pair_btn.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        self.mdns_btn = ctk.CTkButton(
            pair_btn_row,
            text="Auto-Find (mDNS)",
            fg_color="#1E3A5F",
            hover_color="#254B7A",
            command=lambda: self._run_in_thread(
                self._discover_mdns_worker, self.mdns_btn
            ),
        )
        self.mdns_btn.grid(row=0, column=1, padx=(6, 0), sticky="ew")

        wireless_btn_row = ctk.CTkFrame(device_card, fg_color="transparent")
        wireless_btn_row.grid(
            row=6, column=0, columnspan=2, padx=14, pady=(6, 14), sticky="ew"
        )
        wireless_btn_row.grid_columnconfigure(0, weight=1)
        wireless_btn_row.grid_columnconfigure(1, weight=1)

        self.tcpip_btn = ctk.CTkButton(
            wireless_btn_row,
            text="Connect Wi-Fi",
            command=lambda: self._run_in_thread(
                self._enable_wireless_adb_worker, self.tcpip_btn
            ),
        )
        self.tcpip_btn.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        self.disconnect_btn = ctk.CTkButton(
            wireless_btn_row,
            text="Disconnect Wi-Fi",
            fg_color="#334155",
            hover_color="#475569",
            command=lambda: self._run_in_thread(
                self._disconnect_wireless_worker, self.disconnect_btn
            ),
        )
        self.disconnect_btn.grid(row=0, column=1, padx=(6, 0), sticky="ew")

        # --- Card 2: Instant Tablet Mode & Favorites ---
        display_card = ctk.CTkFrame(main_frame, corner_radius=10)
        display_card.grid(row=0, column=1, padx=(8, 0), pady=4, sticky="nsew")
        display_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            display_card,
            text="2. Instant Tablet Mode & Favorites",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).grid(row=0, column=0, columnspan=2, padx=14, pady=(12, 8), sticky="w")

        ctk.CTkLabel(display_card, text="Physical / Override DPI:").grid(
            row=1, column=0, padx=(14, 8), pady=3, sticky="w"
        )
        dpi_readout = ctk.CTkFrame(display_card, fg_color="transparent")
        dpi_readout.grid(row=1, column=1, padx=(0, 14), pady=3, sticky="w")
        ctk.CTkLabel(
            dpi_readout,
            textvariable=self.physical_density_var,
            font=ctk.CTkFont(family="Consolas", size=12),
        ).pack(side="left")
        ctk.CTkLabel(dpi_readout, text="  /  ").pack(side="left")
        ctk.CTkLabel(
            dpi_readout,
            textvariable=self.override_density_var,
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color="#38BDF8",
        ).pack(side="left")

        ctk.CTkLabel(display_card, text="Physical / Override Size:").grid(
            row=2, column=0, padx=(14, 8), pady=3, sticky="w"
        )
        size_readout = ctk.CTkFrame(display_card, fg_color="transparent")
        size_readout.grid(row=2, column=1, padx=(0, 14), pady=3, sticky="w")
        ctk.CTkLabel(
            size_readout,
            textvariable=self.physical_size_var,
            font=ctk.CTkFont(family="Consolas", size=12),
        ).pack(side="left")
        ctk.CTkLabel(size_readout, text="  /  ").pack(side="left")
        ctk.CTkLabel(
            size_readout,
            textvariable=self.override_size_var,
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color="#38BDF8",
        ).pack(side="left")

        # Quick-select preset buttons
        ctk.CTkLabel(display_card, text="Quick Presets:").grid(
            row=3, column=0, padx=(14, 8), pady=4, sticky="w"
        )
        quick_row = ctk.CTkFrame(display_card, fg_color="transparent")
        quick_row.grid(row=3, column=1, padx=(0, 14), pady=4, sticky="ew")
        quick_row.grid_columnconfigure((0, 1, 2), weight=1)

        ctk.CTkButton(
            quick_row,
            text="Default",
            height=26,
            fg_color="#334155",
            hover_color="#475569",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: self._apply_quick_preset("reset", "reset"),
        ).grid(row=0, column=0, padx=(0, 4), sticky="ew")

        ctk.CTkButton(
            quick_row,
            text="Tablet 280",
            height=26,
            fg_color="#1E3A5F",
            hover_color="#254B7A",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: self._apply_quick_preset("280", ""),
        ).grid(row=0, column=1, padx=2, sticky="ew")

        ctk.CTkButton(
            quick_row,
            text="Compact 320",
            height=26,
            fg_color="#1E3A5F",
            hover_color="#254B7A",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: self._apply_quick_preset("320", ""),
        ).grid(row=0, column=2, padx=(4, 0), sticky="ew")

        # Saved Favorites dropdown + Save/Delete
        ctk.CTkLabel(display_card, text="Saved Favorites:").grid(
            row=4, column=0, padx=(14, 8), pady=4, sticky="w"
        )
        fav_row = ctk.CTkFrame(display_card, fg_color="transparent")
        fav_row.grid(row=4, column=1, padx=(0, 14), pady=4, sticky="ew")
        fav_row.grid_columnconfigure(0, weight=1)

        self.favorite_menu = ctk.CTkOptionMenu(
            fav_row,
            variable=self.selected_favorite_var,
            values=[f["name"] for f in self.favorites],
            command=self._on_favorite_selected,
        )
        self.favorite_menu.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        ctk.CTkButton(
            fav_row,
            text="Save",
            width=52,
            height=28,
            command=self._save_current_as_favorite,
        ).grid(row=0, column=1, padx=(0, 4))

        ctk.CTkButton(
            fav_row,
            text="Del",
            width=44,
            height=28,
            fg_color="#7F1D1D",
            hover_color="#991B1B",
            command=self._delete_selected_favorite,
        ).grid(row=0, column=2)

        # Custom DPI / Size Inputs
        ctk.CTkLabel(display_card, text="Target DPI / Size (opt):").grid(
            row=5, column=0, padx=(14, 8), pady=4, sticky="w"
        )
        custom_display_row = ctk.CTkFrame(display_card, fg_color="transparent")
        custom_display_row.grid(row=5, column=1, padx=(0, 14), pady=4, sticky="ew")
        custom_display_row.grid_columnconfigure(0, weight=1)
        custom_display_row.grid_columnconfigure(1, weight=2)

        self.dpi_entry = ctk.CTkEntry(
            custom_display_row,
            textvariable=self.custom_dpi_var,
            placeholder_text="280",
        )
        self.dpi_entry.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        self.size_entry = ctk.CTkEntry(
            custom_display_row,
            textvariable=self.custom_size_var,
            placeholder_text="e.g. 1920x1200 (optional)",
        )
        self.size_entry.grid(row=0, column=1, sticky="ew")

        display_btn_row = ctk.CTkFrame(display_card, fg_color="transparent")
        display_btn_row.grid(
            row=6, column=0, columnspan=2, padx=14, pady=(10, 14), sticky="ew"
        )
        display_btn_row.grid_columnconfigure(0, weight=1)
        display_btn_row.grid_columnconfigure(1, weight=1)

        self.tablet_btn = ctk.CTkButton(
            display_btn_row,
            text="Apply Tablet Mode",
            fg_color="#0F766E",
            hover_color="#115E59",
            command=lambda: self._run_in_thread(
                self._apply_tablet_mode_worker, self.tablet_btn
            ),
        )
        self.tablet_btn.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        self.reset_display_btn = ctk.CTkButton(
            display_btn_row,
            text="Reset Display",
            fg_color="#334155",
            hover_color="#475569",
            command=lambda: self._run_in_thread(
                self._reset_display_worker, self.reset_display_btn
            ),
        )
        self.reset_display_btn.grid(row=0, column=1, padx=(6, 0), sticky="ew")

        # --- Card 3: Scrcpy Launcher Settings & Execution ---
        scrcpy_card = ctk.CTkFrame(self, corner_radius=10)
        scrcpy_card.grid(row=3, column=0, padx=16, pady=6, sticky="ew")
        scrcpy_card.grid_columnconfigure(5, weight=1)

        header_scrcpy = ctk.CTkFrame(scrcpy_card, fg_color="transparent")
        header_scrcpy.grid(row=0, column=0, columnspan=6, padx=14, pady=(12, 8), sticky="ew")
        header_scrcpy.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header_scrcpy,
            text="3. Scrcpy Launcher Settings",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(header_scrcpy, text="Stream Profile:").grid(
            row=0, column=1, padx=(12, 8), sticky="e"
        )
        self.profile_menu = ctk.CTkOptionMenu(
            header_scrcpy,
            variable=self.stream_profile_var,
            values=[
                "Auto (Dynamic USB / Wi-Fi)",
                "Wi-Fi Smooth (Old PC)",
                "Wi-Fi Low-Lag",
                "Wi-Fi Balanced",
                "USB High Quality",
                "Custom",
            ],
            width=210,
            command=self._on_profile_changed,
        )
        self.profile_menu.grid(row=0, column=2, sticky="e")

        ctk.CTkLabel(scrcpy_card, text="Video Bitrate:").grid(
            row=1, column=0, padx=(14, 8), pady=6, sticky="w"
        )
        self.bitrate_menu = ctk.CTkOptionMenu(
            scrcpy_card,
            variable=self.bitrate_var,
            values=["1M", "1500K", "2M", "4M", "8M", "12M", "16M", "24M"],
            width=100,
            command=lambda _: self._mark_custom_profile(),
        )
        self.bitrate_menu.grid(row=1, column=1, padx=(0, 18), pady=6, sticky="w")

        ctk.CTkLabel(scrcpy_card, text="Max FPS:").grid(
            row=1, column=2, padx=(0, 8), pady=6, sticky="w"
        )
        self.fps_menu = ctk.CTkOptionMenu(
            scrcpy_card,
            variable=self.fps_var,
            values=["24", "30", "60", "90", "120", "Unlimited"],
            width=110,
            command=lambda _: self._mark_custom_profile(),
        )
        self.fps_menu.grid(row=1, column=3, padx=(0, 18), pady=6, sticky="w")

        ctk.CTkLabel(scrcpy_card, text="Max Size:").grid(
            row=1, column=4, padx=(0, 8), pady=6, sticky="w"
        )
        self.max_size_menu = ctk.CTkOptionMenu(
            scrcpy_card,
            variable=self.max_size_var,
            values=["Native", "1920", "1600", "1280", "1024", "800"],
            width=110,
            command=lambda _: self._mark_custom_profile(),
        )
        self.max_size_menu.grid(row=1, column=5, padx=(0, 14), pady=6, sticky="w")

        tuning_frame = ctk.CTkFrame(scrcpy_card, fg_color="transparent")
        tuning_frame.grid(row=2, column=0, columnspan=6, padx=14, pady=(2, 6), sticky="w")

        ctk.CTkLabel(tuning_frame, text="Video Buffer (ms):").pack(side="left", padx=(0, 8))
        self.buffer_menu = ctk.CTkOptionMenu(
            tuning_frame,
            variable=self.video_buffer_var,
            values=["0", "30", "40", "50", "60", "80", "100", "150"],
            width=90,
            command=lambda _: self._mark_custom_profile(),
        )
        self.buffer_menu.pack(side="left", padx=(0, 20))

        ctk.CTkLabel(tuning_frame, text="Render Driver:").pack(side="left", padx=(0, 8))
        self.render_menu = ctk.CTkOptionMenu(
            tuning_frame,
            variable=self.render_driver_var,
            values=["auto", "direct3d", "opengl", "software"],
            width=110,
            command=lambda _: self._save_config(),
        )
        self.render_menu.pack(side="left")

        flags_frame = ctk.CTkFrame(scrcpy_card, fg_color="transparent")
        flags_frame.grid(row=3, column=0, columnspan=6, padx=14, pady=(4, 10), sticky="ew")

        self.screen_off_cb = ctk.CTkCheckBox(
            flags_frame,
            text="Turn Screen Off (--turn-screen-off)",
            variable=self.turn_screen_off_var,
            command=self._save_config,
        )
        self.screen_off_cb.pack(side="left", padx=(0, 18))

        self.stay_awake_cb = ctk.CTkCheckBox(
            flags_frame,
            text="Stay Awake (--stay-awake)",
            variable=self.stay_awake_var,
            command=self._save_config,
        )
        self.stay_awake_cb.pack(side="left", padx=(0, 18))

        self.no_audio_cb = ctk.CTkCheckBox(
            flags_frame,
            text="Disable Audio (--no-audio)",
            variable=self.no_audio_var,
            command=self._save_config,
        )
        self.no_audio_cb.pack(side="left")

        launch_row = ctk.CTkFrame(scrcpy_card, fg_color="transparent")
        launch_row.grid(row=4, column=0, columnspan=6, padx=14, pady=(4, 14), sticky="ew")
        launch_row.grid_columnconfigure(0, weight=3)
        launch_row.grid_columnconfigure(1, weight=1)

        self.start_btn = ctk.CTkButton(
            launch_row,
            text="Start Mirroring",
            height=42,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self.start_mirroring,
        )
        self.start_btn.grid(row=0, column=0, padx=(0, 8), sticky="ew")

        self.stop_btn = ctk.CTkButton(
            launch_row,
            text="Stop Mirroring",
            height=42,
            fg_color="#7F1D1D",
            hover_color="#991B1B",
            state="disabled",
            command=self.stop_mirroring,
        )
        self.stop_btn.grid(row=0, column=1, padx=(8, 0), sticky="ew")

        # --- Log Output ---
        log_frame = ctk.CTkFrame(self, corner_radius=10)
        log_frame.grid(row=4, column=0, padx=16, pady=(6, 16), sticky="nsew")
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)

        log_header = ctk.CTkFrame(log_frame, fg_color="transparent")
        log_header.grid(row=0, column=0, padx=14, pady=(10, 4), sticky="ew")
        log_header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            log_header,
            text="Activity Log",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            log_header,
            text="Clear",
            width=64,
            height=24,
            fg_color="#334155",
            hover_color="#475569",
            command=self._clear_log,
        ).grid(row=0, column=1, sticky="e")

        self.log_box = ctk.CTkTextbox(
            log_frame,
            font=ctk.CTkFont(family="Consolas", size=12),
            wrap="word",
            state="disabled",
        )
        self.log_box.grid(row=1, column=0, padx=14, pady=(0, 12), sticky="nsew")

    # ------------------------------------------------------------------
    # Favorites & Stream Profile Helpers
    # ------------------------------------------------------------------
    def _refresh_favorites_menu(self) -> None:
        names = [f["name"] for f in self.favorites]
        if not names:
            self.favorites = [dict(item) for item in DEFAULT_FAVORITES]
            names = [f["name"] for f in self.favorites]
        self.favorite_menu.configure(values=names)
        if self.selected_favorite_var.get() not in names:
            self.selected_favorite_var.set(names[0])

    def _on_favorite_selected(self, choice: str) -> None:
        match = next((f for f in self.favorites if f["name"] == choice), None)
        if not match:
            return
        if match["dpi"] == "reset" and match["size"] == "reset":
            self._run_in_thread(self._reset_display_worker, self.reset_display_btn)
        else:
            self.custom_dpi_var.set(match["dpi"])
            self.custom_size_var.set(match["size"])
            self.log(
                f"[PRESET] Loaded '{choice}' (DPI={match['dpi'] or 'keep'}, "
                f"Size={match['size'] or 'unchanged'})."
            )
        self._save_config()

    def _apply_quick_preset(self, dpi: str, size: str) -> None:
        if dpi == "reset" and size == "reset":
            self.selected_favorite_var.set("Default (Reset)")
            self._save_config()
            self._run_in_thread(self._reset_display_worker, self.reset_display_btn)
            return

        self.custom_dpi_var.set(dpi)
        self.custom_size_var.set(size)
        self._save_config()
        self._run_in_thread(self._apply_tablet_mode_worker, self.tablet_btn)

    def _save_current_as_favorite(self) -> None:
        dpi = self.custom_dpi_var.get().strip()
        size = self.custom_size_var.get().strip()

        if not dpi.isdigit() or not (100 <= int(dpi) <= 800):
            self.log(f"[ERROR] Invalid DPI '{dpi}'. Enter 100-800 before saving favorite.")
            return
        if size and not re.fullmatch(r"\d{3,4}x\d{3,4}", size):
            self.log(f"[ERROR] Invalid resolution '{size}'. Use WxH (e.g. 1920x1200).")
            return

        dialog = ctk.CTkInputDialog(
            text=f"Name this preset (DPI: {dpi}, Size: {size or 'unchanged'}):",
            title="Save Display Favorite",
        )
        name = dialog.get_input()
        if not name or not name.strip():
            return
        clean_name = name.strip()

        existing = next((f for f in self.favorites if f["name"] == clean_name), None)
        if existing:
            existing["dpi"] = dpi
            existing["size"] = size
        else:
            self.favorites.append({"name": clean_name, "dpi": dpi, "size": size})

        self.selected_favorite_var.set(clean_name)
        self._refresh_favorites_menu()
        self._save_config()
        self.log(f"[OK] Saved favorite '{clean_name}' to {CONFIG_FILENAME}.")

    def _delete_selected_favorite(self) -> None:
        choice = self.selected_favorite_var.get()
        if choice == "Default (Reset)":
            self.log("[WARN] 'Default (Reset)' cannot be deleted.")
            return

        self.favorites = [f for f in self.favorites if f["name"] != choice]
        self._refresh_favorites_menu()
        self._save_config()
        self.log(f"[INFO] Removed favorite '{choice}'.")

    def _on_profile_changed(self, profile: str) -> None:
        if profile in STREAM_PROFILES:
            preset = STREAM_PROFILES[profile]
            self._suppress_profile_sync = True
            self.bitrate_var.set(preset["bitrate"])
            self.fps_var.set(preset["fps"])
            self.max_size_var.set(preset["max_size"])
            self.video_buffer_var.set(preset.get("buffer", "0"))
            self._suppress_profile_sync = False
            self.log(
                f"[PROFILE] '{profile}' -> Bitrate {preset['bitrate']}, "
                f"{preset['fps']} FPS, Max Size {preset['max_size']}, "
                f"Buffer {preset.get('buffer', '0')}ms."
            )
        elif profile == "Auto (Dynamic USB / Wi-Fi)":
            self.log(
                "[PROFILE] Auto mode enabled: uses Wi-Fi Smooth (Old PC) "
                "(1500K, 30 FPS, 1024px, 60ms buffer) for wireless and High Quality over USB."
            )
        self._save_config()

    def _mark_custom_profile(self) -> None:
        if not self._suppress_profile_sync:
            self.stream_profile_var.set("Custom")
        self._save_config()

    # ------------------------------------------------------------------
    # Logging & Status Helpers (Thread-Safe)
    # ------------------------------------------------------------------
    def log(self, message: str) -> None:
        timestamp = time.strftime("%H:%M:%S")
        line = f"[{timestamp}] {message}\n"

        def append() -> None:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", line)
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.after(0, append)

    def _clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def _set_status(self, text: str, tone: str = "neutral") -> None:
        colors = {
            "ok": ("#14532D", "#86EFAC"),
            "warn": ("#78350F", "#FDE68A"),
            "error": ("#7F1D1D", "#FCA5A5"),
            "neutral": ("#1E293B", "#94A3B8"),
        }
        fg, txt = colors.get(tone, colors["neutral"])

        def update() -> None:
            self.connection_status.set(text)
            self.status_badge.configure(fg_color=fg, text_color=txt)

        self.after(0, update)

    # ------------------------------------------------------------------
    # Device & Network Info
    # ------------------------------------------------------------------
    def refresh_all(self) -> None:
        self._run_in_thread(self._refresh_all_worker, self.refresh_btn)

    def _refresh_all_worker(self) -> None:
        self.after(0, self._resolve_binaries)
        if not self.adb_path:
            self._set_status("ADB Missing", "error")
            return

        code, out, err = self._run_adb(["devices", "-l"])
        if code != 0:
            self._set_status("ADB Error", "error")
            self.log(f"[ERROR] adb devices failed: {err or out}")
            return

        parsed_devices: list[AdbDevice] = []
        for raw_line in out.splitlines()[1:]:
            line = raw_line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            serial, state = parts[0], parts[1]
            model_match = re.search(r"model:(\S+)", line)
            model = model_match.group(1) if model_match else ""
            transport = "Wi-Fi" if ":" in serial else "USB"
            parsed_devices.append(
                AdbDevice(serial=serial, state=state, model=model, transport=transport)
            )

        self.devices = parsed_devices

        def update_dropdown() -> None:
            if not self.devices:
                self.device_menu.configure(values=["No devices found"])
                self.selected_serial.set("No devices found")
            else:
                labels = [d.display_label for d in self.devices]
                self.device_menu.configure(values=labels)
                if self.selected_serial.get() not in labels:
                    self.selected_serial.set(labels[0])

        self.after(0, update_dropdown)

        online = [d for d in self.devices if d.state == "device"]
        unauthorized = [d for d in self.devices if d.state == "unauthorized"]

        if online:
            self._set_status(f"Connected ({len(online)})", "ok")
            self._refresh_device_details_worker()
        elif unauthorized:
            self._set_status("Unauthorized", "warn")
            self.log("[WARN] Device unauthorized. Accept the USB Debugging prompt on your phone.")
            self._clear_device_details()
        else:
            self._set_status("Disconnected", "warn")
            self._clear_device_details()

    def _clear_device_details(self) -> None:
        def reset() -> None:
            self.detected_ip.set("Not detected")
            self.physical_density_var.set("--")
            self.override_density_var.set("--")
            self.physical_size_var.set("--")
            self.override_size_var.set("--")

        self.after(0, reset)

    def _refresh_device_details_worker(self) -> None:
        serial = self._get_active_serial()
        if not serial:
            self._clear_device_details()
            return

        ip = self._detect_device_ip()
        self.after(0, lambda: self._update_ip_fields(ip))
        self._read_display_metrics_worker()

    def _update_ip_fields(self, ip: Optional[str]) -> None:
        if ip:
            self.detected_ip.set(ip)
            if not self.wireless_ip_var.get().strip():
                self.wireless_ip_var.set(ip)
        else:
            self.detected_ip.set("Unavailable (Wi-Fi off?)")

    def _detect_device_ip(self) -> Optional[str]:
        code, out, _ = self._run_adb(["shell", "ip", "route"], use_selected_serial=True)
        if code == 0 and out:
            match = re.search(r"src\s+(\d{1,3}(?:\.\d{1,3}){3})", out)
            if match:
                return match.group(1)

        code, out, _ = self._run_adb(
            ["shell", "ip", "addr", "show", "wlan0"], use_selected_serial=True
        )
        if code == 0 and out:
            match = re.search(r"inet\s+(\d{1,3}(?:\.\d{1,3}){3})/", out)
            if match:
                return match.group(1)

        return None

    # ------------------------------------------------------------------
    # Wireless ADB Switcher
    # ------------------------------------------------------------------
    def _enable_wireless_adb_worker(self) -> None:
        port = self.wireless_port_var.get().strip() or DEFAULT_TCP_PORT
        if not port.isdigit() or not (1 <= int(port) <= 65535):
            self.log(f"[ERROR] Invalid TCP/IP port: '{port}'. Must be 1-65535.")
            return

        serial = self._get_active_serial()
        target_ip = self.wireless_ip_var.get().strip()

        if serial and ":" not in serial:
            self.log(f"[INFO] Enabling TCP/IP mode on port {port} via USB ({serial})...")
            code, out, err = self._run_adb(["tcpip", port], use_selected_serial=True)
            if code != 0:
                self.log(f"[ERROR] adb tcpip {port} failed: {err or out}")
                return
            self.log(f"[OK] {out or f'restarting in TCP mode port: {port}'}")
            time.sleep(1.5)

            if not target_ip:
                target_ip = self._detect_device_ip() or ""
                if target_ip:
                    self.after(0, lambda: self.wireless_ip_var.set(target_ip))

        if not target_ip:
            self.log("[ERROR] No device IP address found. Connect to Wi-Fi or enter the IP manually.")
            return

        endpoint = f"{target_ip}:{port}"
        self.log(f"[INFO] Connecting wirelessly to {endpoint}...")
        code, out, err = self._run_adb(["connect", endpoint])
        combined = f"{out} {err}".strip()
        if code == 0 and ("connected" in combined.lower()):
            self.log(f"[OK] {combined}")
            self.after(0, self._save_config)
            self._refresh_all_worker()
        else:
            self.log(f"[ERROR] Wireless connect failed: {combined or 'Unknown error'}")

    def _pair_wireless_adb_worker(self) -> None:
        ip = self.wireless_ip_var.get().strip()
        pair_port = self.pair_port_var.get().strip()
        pair_code = self.pair_code_var.get().strip()

        if not ip:
            self.log("[ERROR] Enter the phone IP address shown under Wireless Debugging.")
            return
        if not pair_port.isdigit() or not (1 <= int(pair_port) <= 65535):
            self.log(f"[ERROR] Invalid pairing port: '{pair_port}'.")
            return
        if not re.fullmatch(r"\d{6}", pair_code):
            self.log("[ERROR] Pairing code must be the 6-digit code shown on the phone.")
            return

        endpoint = f"{ip}:{pair_port}"
        self.log(f"[INFO] Pairing wirelessly with {endpoint}...")
        code, out, err = self._run_adb(["pair", endpoint, pair_code], timeout=20)
        combined = f"{out} {err}".strip()
        if code == 0 and "successfully paired" in combined.lower():
            self.log(f"[OK] {combined}")
            self.after(0, lambda: self.pair_code_var.set(""))
            self.after(0, self._save_config)
            self._discover_mdns_worker()
        else:
            self.log(f"[ERROR] Pairing failed: {combined or 'Unknown error'}")

    def _discover_mdns_worker(self) -> None:
        self.log("[INFO] Scanning local network for Android Wireless Debugging (mDNS)...")
        code, out, err = self._run_adb(["mdns", "services"])
        if code != 0:
            self.log(f"[WARN] mDNS scan unavailable: {err or out}")
            return

        connect_match = re.search(
            r"_adb-tls-connect\._tcp\.?\s+(\d{1,3}(?:\.\d{1,3}){3}):(\d+)",
            out,
        )
        pairing_match = re.search(
            r"_adb-tls-pairing\._tcp\.?\s+(\d{1,3}(?:\.\d{1,3}){3}):(\d+)",
            out,
        )

        found = False
        if connect_match:
            ip, port = connect_match.group(1), connect_match.group(2)
            self.after(0, lambda: self.wireless_ip_var.set(ip))
            self.after(0, lambda: self.wireless_port_var.set(port))
            self.log(f"[OK] Found Wireless Debugging connect endpoint: {ip}:{port}")
            found = True
        if pairing_match:
            ip, port = pairing_match.group(1), pairing_match.group(2)
            self.after(0, lambda: self.wireless_ip_var.set(ip))
            self.after(0, lambda: self.pair_port_var.set(port))
            self.log(f"[OK] Found Wireless Debugging pairing endpoint: {ip}:{port}")
            found = True
        if not found:
            self.log(
                "[INFO] No mDNS Wireless Debugging services found. "
                "On Android 11+, enable Developer Options -> Wireless Debugging."
            )

    def _disconnect_wireless_worker(self) -> None:
        ip = self.wireless_ip_var.get().strip()
        port = self.wireless_port_var.get().strip() or DEFAULT_TCP_PORT
        args = ["disconnect", f"{ip}:{port}"] if ip else ["disconnect"]
        code, out, err = self._run_adb(args)
        if code == 0:
            self.log(f"[INFO] {out or 'Disconnected wireless ADB targets.'}")
            self._refresh_all_worker()
        else:
            self.log(f"[ERROR] Disconnect failed: {err or out}")

    # ------------------------------------------------------------------
    # Instant Tablet Mode (DPI & Resolution)
    # ------------------------------------------------------------------
    def _read_display_metrics_worker(self) -> None:
        if not self._get_active_serial():
            return

        _, density_out, _ = self._run_adb(
            ["shell", "wm", "density"], use_selected_serial=True
        )
        _, size_out, _ = self._run_adb(
            ["shell", "wm", "size"], use_selected_serial=True
        )

        phys_d = re.search(r"Physical density:\s*(\d+)", density_out)
        over_d = re.search(r"Override density:\s*(\d+)", density_out)
        phys_s = re.search(r"Physical size:\s*(\d+x\d+)", size_out)
        over_s = re.search(r"Override size:\s*(\d+x\d+)", size_out)

        def apply_labels() -> None:
            self.physical_density_var.set(f"{phys_d.group(1)} dpi" if phys_d else "--")
            self.override_density_var.set(
                f"{over_d.group(1)} dpi" if over_d else "Default"
            )
            self.physical_size_var.set(phys_s.group(1) if phys_s else "--")
            self.override_size_var.set(over_s.group(1) if over_s else "Default")

        self.after(0, apply_labels)

    def _apply_tablet_mode_worker(self) -> None:
        if not self._get_active_serial():
            self.log("[ERROR] No connected device selected for Tablet Mode.")
            return

        dpi = self.custom_dpi_var.get().strip()
        size = self.custom_size_var.get().strip()

        if not dpi.isdigit() or not (100 <= int(dpi) <= 800):
            self.log(f"[ERROR] Invalid DPI '{dpi}'. Enter a number between 100 and 800.")
            return

        if size and not re.fullmatch(r"\d{3,4}x\d{3,4}", size):
            self.log(f"[ERROR] Invalid resolution '{size}'. Use format WxH (e.g. 1920x1200).")
            return

        code, out, err = self._run_adb(
            ["shell", "wm", "density", dpi], use_selected_serial=True
        )
        if code != 0:
            self.log(f"[ERROR] Failed to set DPI: {err or out}")
            return
        self.log(f"[OK] Applied Tablet DPI: {dpi}")

        if size:
            code, out, err = self._run_adb(
                ["shell", "wm", "size", size], use_selected_serial=True
            )
            if code != 0:
                self.log(f"[ERROR] Failed to set resolution: {err or out}")
            else:
                self.log(f"[OK] Applied Resolution: {size}")

        self.after(0, self._save_config)
        self._read_display_metrics_worker()

    def _reset_display_worker(self) -> None:
        if not self._get_active_serial():
            self.log("[ERROR] No connected device selected to reset display.")
            return

        c1, o1, e1 = self._run_adb(
            ["shell", "wm", "density", "reset"], use_selected_serial=True
        )
        c2, o2, e2 = self._run_adb(
            ["shell", "wm", "size", "reset"], use_selected_serial=True
        )

        if c1 == 0 and c2 == 0:
            self.log("[OK] Display density and resolution reset to hardware defaults.")
        else:
            self.log(f"[WARN] Reset output: {e1 or o1} | {e2 or o2}")

        self._read_display_metrics_worker()

    # ------------------------------------------------------------------
    # Scrcpy Execution (with Wi-Fi Optimization)
    # ------------------------------------------------------------------
    def start_mirroring(self) -> None:
        if not self.scrcpy_path:
            self.log(
                f"[ERROR] scrcpy.exe not found in '{self.app_dir}' or system PATH."
            )
            return

        if self.scrcpy_process and self.scrcpy_process.poll() is None:
            self.log("[WARN] Scrcpy is already running.")
            return

        serial = self._get_active_serial()
        if not serial:
            self.log("[ERROR] No online device connected. Connect via USB or Wireless ADB first.")
            return

        is_wireless = ":" in serial
        profile = self.stream_profile_var.get()

        bitrate = self.bitrate_var.get()
        fps = self.fps_var.get()
        max_size = self.max_size_var.get()
        video_buffer = self.video_buffer_var.get()
        render_driver = self.render_driver_var.get()
        use_h264 = is_wireless
        short_iframe = is_wireless

        if profile == "Auto (Dynamic USB / Wi-Fi)":
            resolved_key = "Wi-Fi Smooth (Old PC)" if is_wireless else "USB High Quality"
            preset = STREAM_PROFILES[resolved_key]
            bitrate = preset["bitrate"]
            fps = preset["fps"]
            max_size = preset["max_size"]
            video_buffer = preset.get("buffer", "0")
            use_h264 = True
            short_iframe = preset.get("iframe") == "1"
            self.log(
                f"[INFO] Auto profile selected '{resolved_key}' for "
                f"{'Wi-Fi' if is_wireless else 'USB'} target ({serial})."
            )
        elif profile in STREAM_PROFILES:
            preset = STREAM_PROFILES[profile]
            bitrate = preset["bitrate"]
            fps = preset["fps"]
            max_size = preset["max_size"]
            video_buffer = preset.get("buffer", "0")
            use_h264 = True
            short_iframe = preset.get("iframe") == "1"

        cmd = [self.scrcpy_path, "--serial", serial, "--video-bit-rate", bitrate]

        if fps != "Unlimited":
            cmd.extend(["--max-fps", fps])
        if max_size != "Native":
            cmd.extend(["--max-size", max_size])
        if use_h264:
            cmd.extend(["--video-codec=h264"])
        if short_iframe:
            cmd.extend(["--video-codec-options=i-frame-interval=1"])
        if video_buffer and video_buffer.isdigit() and int(video_buffer) > 0:
            cmd.extend([f"--video-buffer={video_buffer}"])
        if render_driver and render_driver != "auto":
            cmd.extend([f"--render-driver={render_driver}"])

        if self.turn_screen_off_var.get():
            cmd.append("--turn-screen-off")
        if self.stay_awake_var.get():
            cmd.append("--stay-awake")
        if self.no_audio_var.get():
            cmd.append("--no-audio")

        self._save_config()
        self.log(f"[LAUNCH] {' '.join(cmd)}")

        def launch_and_watch() -> None:
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=self.app_dir,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=get_windows_creation_flags(),
                )
                self.scrcpy_process = proc
                self.after(0, lambda: self.start_btn.configure(state="disabled"))
                self.after(0, lambda: self.stop_btn.configure(state="normal"))

                _, stderr_output = proc.communicate()
                rc = proc.returncode

                if rc != 0 and stderr_output:
                    self.log(f"[SCRCPY EXIT {rc}] {stderr_output.strip()}")
                else:
                    self.log(f"[INFO] Scrcpy session ended (code {rc}).")
            except OSError as exc:
                self.log(f"[ERROR] Could not start scrcpy: {exc}")
            finally:
                self.scrcpy_process = None
                self.after(0, lambda: self.start_btn.configure(state="normal"))
                self.after(0, lambda: self.stop_btn.configure(state="disabled"))

        threading.Thread(target=launch_and_watch, daemon=True).start()

    def stop_mirroring(self) -> None:
        proc = self.scrcpy_process
        if proc and proc.poll() is None:
            self.log("[INFO] Terminating active Scrcpy session...")
            proc.terminate()


def main() -> None:
    app = ScrcpyControllerApp()
    app.mainloop()


if __name__ == "__main__":
    main()