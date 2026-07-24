#!/usr/bin/env python3
"""将 CodexWindow Pet 安装为 Linux 桌面应用并启用开机自启动。"""

import argparse
from pathlib import Path
import shutil
import stat
import subprocess


APP_ID = "codexwindow-pet"
APP_NAME = "CodexWindow Pet"
APP_NAME_ZH = "Codex 桌宠"


def desktop_dir() -> Path:
    """兼容中文和英文桌面目录名称。"""

    home = Path.home()
    for name in ("桌面", "Desktop"):
        candidate = home / name
        if candidate.exists():
            return candidate
    return home / "Desktop"


def write_file(path: Path, content: str, executable: bool = False) -> None:
    """写入桌面入口，并按需补充可执行权限。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    if executable:
        mode = path.stat().st_mode
        path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def trust_desktop_shortcut(path: Path) -> None:
    """在支持 gio 的桌面环境中将快捷方式标记为可信。"""

    gio = shutil.which("gio")
    if not gio:
        return

    subprocess.run(
        [gio, "set", str(path), "metadata::trusted", "true"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def launcher_path(project_root: Path) -> Path:
    """优先启动成品程序，不存在时回退到源码兼容启动脚本。"""

    packaged = project_root / "CodexWindowPet"
    if packaged.exists() and packaged.stat().st_mode & stat.S_IXUSR:
        return packaged
    return project_root / "scripts" / "start_pet.sh"


def active_icon_path(project_root: Path) -> Path:
    return project_root / "assets" / "icons" / "codexwindow-pet.png"


def resolve_icon_source(project_root: Path, requested_icon: str = "") -> Path:
    """解析用户指定图标，并把它同步为项目当前生效图标。"""

    active_icon = active_icon_path(project_root)
    if requested_icon:
        source = Path(requested_icon).expanduser()
        if not source.is_absolute():
            source = project_root / source
        if not source.exists():
            raise SystemExit(f"Icon does not exist: {source}")
        if source.resolve() != active_icon.resolve():
            active_icon.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, active_icon)
        return active_icon

    if active_icon.exists():
        return active_icon

    fallback = project_root / "assets" / "sprites" / "cute-pet.png"
    if fallback.exists():
        return fallback

    raise SystemExit("Missing icon. Expected assets/icons/codexwindow-pet.png")


def desktop_entry(project_root: Path, icon_path: Path, autostart: bool = False) -> str:
    """生成 freedesktop 标准的 .desktop 文件内容。"""

    launcher = launcher_path(project_root)
    lines = [
        "[Desktop Entry]",
        "Version=1.0",
        "Type=Application",
        f"Name={APP_NAME}",
        f"Name[zh_CN]={APP_NAME_ZH}",
        "Comment=A tiny animated desktop companion",
        "Comment[zh_CN]=一个会动的透明桌面宠物",
        f"Exec={launcher}",
        f"Icon={icon_path}",
        "Terminal=false",
        "Categories=Utility;",
        "StartupNotify=false",
    ]
    if autostart:
        lines.extend(
            [
                "X-GNOME-Autostart-enabled=true",
                "Hidden=false",
            ]
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    """安装图标、应用入口、桌面快捷方式和自启动项。"""

    parser = argparse.ArgumentParser(description="Install CodexWindow Pet desktop integration.")
    parser.add_argument(
        "--icon",
        default="",
        help="PNG icon to activate before installing, for example assets/icons/codexwindow-pet-v1.png",
    )
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent.parent
    start_script = project_root / "scripts" / "start_pet.sh"
    if not start_script.exists():
        raise SystemExit(f"Missing start script: {start_script}")
    start_script.chmod(start_script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    icon_source = resolve_icon_source(project_root, args.icon)

    icon_target = Path.home() / ".local" / "share" / "icons" / f"{APP_ID}.png"
    icon_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(icon_source, icon_target)

    app_entry = Path.home() / ".local" / "share" / "applications" / f"{APP_ID}.desktop"
    autostart_entry = Path.home() / ".config" / "autostart" / f"{APP_ID}.desktop"
    desktop_shortcut = desktop_dir() / f"{APP_NAME}.desktop"

    write_file(app_entry, desktop_entry(project_root, icon_target), executable=False)
    write_file(autostart_entry, desktop_entry(project_root, icon_target, autostart=True), executable=False)
    write_file(desktop_shortcut, desktop_entry(project_root, icon_target), executable=True)
    trust_desktop_shortcut(desktop_shortcut)

    print("Installed CodexWindow Pet desktop app:")
    print(f"- Application entry: {app_entry}")
    print(f"- Autostart entry:   {autostart_entry}")
    print(f"- Desktop shortcut:  {desktop_shortcut}")
    print(f"- Active icon:       {icon_source}")
    print(f"- Installed icon:    {icon_target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
