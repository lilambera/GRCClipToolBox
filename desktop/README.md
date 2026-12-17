# ClipBox 桌面端（Windows）

Python 桌面工具：YouTube 下载、Whisper 字幕生成、字幕烧录等。

## 环境要求

- Windows 10/11
- Python 3.10+
- （可选）NVIDIA GPU + CUDA，用于 Whisper GPU 加速

## 快速开始

```powershell
cd desktop
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy config.json.example config.json
python main.py
```

## 更新 Python 依赖

在运行或打包桌面端的同一个 Python 环境中执行：

```powershell
cd desktop
python -m pip install --upgrade -r requirements.txt
python -m pip check
```

`yt-dlp[default]` 包含 YouTube 下载所需的 EJS 等默认组件。Python 3.10
可用的最新 yt-dlp 是 `2026.10.21`；更新版本需要 Python 3.11+，建议新建环境时使用
Python 3.11 或更高版本。pip 会根据当前 Python 版本选择兼容的发行版。

更新 Python 包或本地 `ffmpeg/`、`deno/` 后，已有 exe 需要重新打包才能使用新依赖。

## 准备 ffmpeg 与 deno

体积较大，未纳入 Git。可手动放置，或运行：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_deps.ps1
```

目录结构：

```
desktop/
  ffmpeg/bin/ffmpeg.exe
  ffmpeg/bin/ffprobe.exe
  deno/deno.exe
```

## 打包为 exe

`main.spec` 里入口是相对路径 `main.py`，PyInstaller 必须在 `desktop/` 下执行。可在仓库根目录用这一条，跑完会回到原目录：

```powershell
conda activate fuwayear
Push-Location desktop; python -m PyInstaller main.spec --noconfirm; Pop-Location
```

输出在 `desktop/dist/clipbox/clipbox.exe`。

## 不应提交的文件

`config.json`、`cookies.txt`、`dist/`、`build/`、`ffmpeg/`、`deno/` 已在仓库根目录 `.gitignore` 中排除。
