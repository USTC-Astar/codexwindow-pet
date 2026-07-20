# Requirements

## Runtime

- Python 3.8 or newer.
- PyQt5 5.14 to 5.15, installed from `requirements.txt`.
- A desktop session with GUI support.
- Pillow is only needed when regenerating image assets or icons; the checked-in app can run without it.
- The packaged Linux executable `CodexWindowPet` can run without installing Python packages on a compatible Linux x86_64 desktop.

## Operating System Notes

- Linux: X11 gives the most reliable transparent always-on-top behavior. Wayland support depends on the compositor.
- Linux app integration uses standard `.desktop` files under `~/.local/share/applications` and `~/.config/autostart`.
- Windows: transparent frameless window and tray icon are supported by Qt.
- macOS: transparent frameless window is supported; first launch may require allowing the app from system privacy/security settings when packaged.

## Optional Packaging Tools

For a single executable build, install PyInstaller separately:

```bash
python -m pip install pyinstaller
```

Then build from the project root:

```bash
pyinstaller --noconsole --onefile --name CodexWindowPet --add-data assets:assets run_pet.py
```

Build artifacts are intentionally ignored by `.gitignore`.
