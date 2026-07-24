#!/usr/bin/env python3
"""删除安装脚本创建的 Linux 桌面集成文件。"""

from pathlib import Path


APP_ID = "codexwindow-pet"
APP_NAME = "CodexWindow Pet"


def desktop_dir() -> Path:
    """返回当前用户使用的桌面目录。"""

    home = Path.home()
    for name in ("桌面", "Desktop"):
        candidate = home / name
        if candidate.exists():
            return candidate
    return home / "Desktop"


def main() -> int:
    """仅移除快捷方式和图标，不删除项目与用户配置。"""

    targets = [
        Path.home() / ".local" / "share" / "applications" / f"{APP_ID}.desktop",
        Path.home() / ".config" / "autostart" / f"{APP_ID}.desktop",
        desktop_dir() / f"{APP_NAME}.desktop",
        Path.home() / ".local" / "share" / "icons" / f"{APP_ID}.png",
    ]

    for target in targets:
        if target.exists():
            target.unlink()
            print(f"Removed {target}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
