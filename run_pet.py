"""源码和 PyInstaller 共用的最小启动入口。"""

from codex_pet.main import main


if __name__ == "__main__":
    raise SystemExit(main())
