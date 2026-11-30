# Scrcpy & ADB Control Panel

A lightweight Windows desktop GUI wrapper for `adb.exe` and `scrcpy.exe`, built with Python and CustomTkinter, with automated Windows `.exe` builds via GitHub Actions.

## Features

- **Device & Network Detection:** Inspects `adb devices -l`, handles multi-device selection, and automatically detects the Android device's local Wi-Fi IP via `adb shell ip route` (with `wlan0` fallback).
- **Wireless ADB Switcher:** Enables TCP/IP mode (`adb tcpip <port>`) and connects wirelessly (`adb connect <IP>:<port>`).
- **Instant Tablet Mode & Favorites:** Reads `wm density` and `wm size`, provides quick-select presets (`Default`, `Tablet 280`, `Compact 320`), lets you save custom DPI/resolution favorites in `config.json`, and resets back to hardware defaults with one click.
- **Scrcpy Launcher & Wi-Fi Profiles:** Includes `Auto (Dynamic USB / Wi-Fi)`, `Wi-Fi Balanced`, `Wi-Fi Low-Lag`, and `USB High Quality` profiles alongside manual bitrate (`2M`–`24M`), max FPS, `--max-size`, `--turn-screen-off`, `--stay-awake`, and `--no-audio`, running `scrcpy.exe` asynchronously without freezing the GUI.

## Local Usage

1. Install Python 3.11+ and dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Place `adb.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll`, and `scrcpy.exe` (from the official Scrcpy Windows release) in the same directory as `main.py` or `ScrcpyController.exe`.
3. Run:
   ```bash
   python main.py
   ```

## Automated Windows Build (GitHub Actions)

Pushing to `main` triggers `.github/workflows/build.yml` on `windows-latest` using 32-bit Python 3.11 (`architecture: 'x86'`), compiling `main.py` into a standalone 32-bit `ScrcpyController.exe` artifact (`ScrcpyController-Windows-x86`) via PyInstaller (`--onefile --windowed --collect-all customtkinter`). This ensures compatibility with both 32-bit and 64-bit Windows PCs.
