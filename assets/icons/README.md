# Icons

当前生效图标：

- `codexwindow-pet.png`

预设图标：

- `codexwindow-pet-v1.png`：上一版图标。
- `codexwindow-pet-v2.png`：当前新版图标备份。

切换图标：

```bash
python3 scripts/install_linux_app.py --icon assets/icons/codexwindow-pet-v1.png
```

使用自定义图标：

```bash
python3 scripts/install_linux_app.py --icon /path/to/my-icon.png
```

建议使用透明背景 PNG，推荐尺寸 `512 x 512`。脚本会把指定图片复制成当前生效图标，再刷新桌面应用入口。
