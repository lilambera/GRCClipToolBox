import yt_dlp
import os
import re
import time
import random
import tempfile
import threading
import shutil
from pathlib import Path
import traceback
import winreg
from datetime import datetime

from bilibili_download import (is_bilibili_url, bilibili_options, download_bilibili_video,
                                _output_paths, _take_downloaded_file)
from media_output import FFmpegProgress, Profile, save_media
from paths import deno_bin, ffmpeg_bin

DELAY_MIN = 1.0
DELAY_MAX = 3.0

def _get_system_proxy():
    """从 Windows 注册表读取系统代理设置，返回 http://host:port 或 None"""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        )
        enable, _ = winreg.QueryValueEx(key, "ProxyEnable")
        if not enable:
            return None
        server, _ = winreg.QueryValueEx(key, "ProxyServer")
        winreg.CloseKey(key)
        if not server:
            return None
        # 格式可能是 "host:port" 或 "http=host:port;https=host:port;..."
        if "=" in server:
            # 多协议格式，优先取 https，其次 http
            parts = dict(p.split("=", 1) for p in server.split(";") if "=" in p)
            addr = parts.get("https") or parts.get("http")
            if addr:
                return f"http://{addr}" if not addr.startswith("http") else addr
            return None
        else:
            return f"http://{server}" if not server.startswith("http") else server
    except (OSError, FileNotFoundError, ValueError):
        return None


def _resolve_proxy():
    """按优先级获取代理：环境变量 > 系统代理 > 默认值"""
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
    if proxy:
        return proxy
    sys_proxy = _get_system_proxy()
    if sys_proxy:
        return sys_proxy
    return "http://127.0.0.1:1829"

def _hms_to_sec(t):
    parts = t.strip().split(":")
    parts = [float(p) for p in parts]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0]

_DENO_PATH = deno_bin()
_FFMPEG_PATH = ffmpeg_bin()
_FFMPEG_DIR = os.path.dirname(_FFMPEG_PATH)


def _setup_ytdlp_ffmpeg():
    """CLI 会自动设置；Python API 必须手动设置，否则分段下载/合并检测不到 ffmpeg。"""
    from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor

    FFmpegPostProcessor._ffmpeg_location.set(_FFMPEG_PATH)


def _ytdlp_ffmpeg_status():
    from yt_dlp.downloader.external import FFmpegFD
    from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor

    pp = FFmpegPostProcessor()
    return pp.available, FFmpegFD.available()


def _common_ydl_opts(log, **extra):
    _setup_ytdlp_ffmpeg()
    opts = {
        "ffmpeg_location": _FFMPEG_PATH,
        "js_runtimes": {"deno": {"path": _DENO_PATH}},
    }
    opts.update(extra)
    return opts

def ensure_ejs():
    try:
        _setup_ytdlp_ffmpeg()
        with yt_dlp.YoutubeDL({
            "quiet": True,
            "no_warnings": True,
            "remote_components": ["ejs:github"],
            "js_runtimes": [f"deno:{_DENO_PATH}"],
            "ffmpeg_location": _FFMPEG_PATH,
        }) as ydl:
            pass
    except Exception:
        pass

ensure_ejs()

#Cookie设定
def _apply_cookie(ydl_opts, cookie_path):
    if not cookie_path or not os.path.isfile(cookie_path):
        return dict(ydl_opts), None
    temp = tempfile.NamedTemporaryFile(delete=False, suffix=".txt")
    temp.close()
    try:
        shutil.copy2(cookie_path, temp.name)
    except OSError:
        _cleanup(temp.name)
        raise
    ydl_opts = dict(ydl_opts)
    ydl_opts["cookiefile"] = temp.name
    return ydl_opts, temp.name

#删除临时文件用的
def _cleanup(path):
    if path:
        try:
            os.remove(path)
        except Exception:
            pass


#频道视频列表抓取
def get_channel_videos(channel_url, start_date, end_date=None,
                       cookie_path=None, log=print):
    date_start_str = start_date.strftime("%Y%m%d")
    date_end_str = end_date.strftime("%Y%m%d") if end_date else None

    ydl_opts = _common_ydl_opts(
        log,
        quiet=True,
        no_warnings=True,
        extract_flat=True,
        logger=_YtdlpLogger(log, filter_tab=True),
    )
    ydl_opts, tmp = _apply_cookie(ydl_opts, cookie_path)
    tmp2 = None

    videos = []
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            log(f"正在获取频道列表（{date_start_str} ~ {date_end_str or '今天'}）: {channel_url}")
            result = ydl.extract_info(channel_url, download=False)

            if not result or "entries" not in result:
                log("未找到视频列表")
                return videos

            entries = list(result["entries"])
            detail_opts = _common_ydl_opts(log, quiet=True, no_warnings=True)
            detail_opts, tmp2 = _apply_cookie(detail_opts, cookie_path)

            with yt_dlp.YoutubeDL(detail_opts) as ydl2:
                for entry in entries:
                    if not entry or not entry.get("id"):
                        continue
                    try:
                        vid_url = f"https://www.youtube.com/watch?v={entry['id']}"
                        info = ydl2.extract_info(vid_url, download=False)
                        time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))

                        # 日期解析
                        upload_date = info.get("upload_date")
                        if not upload_date:
                            log(f"无法确定日期，跳过: {info.get('title', entry['id'])}")
                            continue

                        video_date = datetime.strptime(upload_date, "%Y%m%d")
                        if video_date < start_date:
                            log("已到达起始日期之前，停止搜索。")
                            break
                        if end_date and video_date > end_date:
                            log(f"跳过（超过结束日期）: {info.get('title')}")
                            continue

                        videos.append({
                            "id":          entry["id"],
                            "title":       info.get("title", "Unknown"),
                            "url":         vid_url,
                            "upload_date": upload_date,
                            "processed":   False,
                        })
                        log(f"找到: {info.get('title')} ({video_date.strftime('%Y-%m-%d')})")


                    except Exception as e:
                        err = str(e)
                        if "This live event will begin" in err or "Premiere will begin" in err:
                            log(f"跳过（预定/首播未开始）: {entry.get('id', '?')}")
                        else:
                            log(f"处理条目 {entry.get('id', '?')} 时出错，跳过: {e}")

    except Exception as e:
        log(f"获取频道信息出错: {e}")
        log(traceback.format_exc())
    finally:
        _cleanup(tmp2)
        _cleanup(tmp)

    return videos

class _SingleVideoDL(yt_dlp.YoutubeDL):
    def __init__(self, opts, hook=None):
        super().__init__(opts)
        self.hook = hook
        self.finish_monitor = None
        if hook:
            self.add_progress_hook(self.forward_progress)

    def forward_progress(self, event):
        if event["status"] == "finished" and self.finish_monitor:
            self.finish_monitor()
        self.hook(event)

    def dl(self, name, info, subtitle=False, test=False):
        from yt_dlp.downloader import FFmpegFD, get_suitable_downloader

        if (not self.hook or subtitle or test or
                get_suitable_downloader(info.copy(), self.params, to_stdout=name == "-") is not FFmpegFD):
            return super().dl(name, info, subtitle, test)

        start = info.get("section_start") or 0
        end = info.get("section_end") or info.get("duration") or 0
        stage = "下载片段" if start or info.get("section_end") else "下载视频"
        progress = FFmpegProgress(stage, max(0, end - start), self.hook)
        progress.update()
        with tempfile.TemporaryDirectory(prefix="clipbox-progress-") as folder:
            path = Path(folder) / "progress.txt"
            path.touch()
            options = dict(info.get("downloader_options") or {})
            options["ffmpeg_args_out"] = [*(options.get("ffmpeg_args_out") or []),
                                          "-nostats", "-progress", str(path)]
            stop = threading.Event()

            def monitor():
                # Only deliver complete lines, including the final block before finished.
                with path.open("rb") as stream:
                    pending = b""
                    while True:
                        done = stop.wait(0.25)
                        lines = (pending + stream.read()).split(b"\n")
                        pending = lines.pop()
                        for line in lines:
                            progress.feed(line.decode("utf-8", errors="replace"))
                        if done:
                            return

            reader = threading.Thread(target=monitor, daemon=True)

            def finish():
                stop.set()
                reader.join()
                self.finish_monitor = None

            reader.start()
            self.finish_monitor = finish
            try:
                return super().dl(name, dict(info, downloader_options=options), subtitle, test)
            finally:
                if self.finish_monitor:
                    finish()

    def process_ie_result(self, ie_result, download=True, extra_info=None):
        if ie_result.get("_type") in ("playlist", "multi_video"):
            raise ValueError("请使用单个视频链接，频道请切换到批量下载")
        return super().process_ie_result(ie_result, download, extra_info)


def _video_options(url, log, bili):
    site = bilibili_options(url) if bili else dict(proxy=_resolve_proxy(), remote_components=["ejs:github"])
    return _common_ydl_opts(log, noplaylist=True, logger=_YtdlpLogger(log), **site)


def _stream_key(f):
    return tuple(f.get(k) for k in ("format_id", "ext", "width", "height", "fps", "vcodec", "acodec"))


def list_formats(url, cookie_path=None, log=print):
    opts, tmp = _apply_cookie(_video_options(url, log, is_bilibili_url(url)), cookie_path)
    try:
        with _SingleVideoDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        formats = info.get("formats") or [info]
        audio = any(f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")
                    and not f.get("has_drm") for f in formats)
        rows = []
        for f in reversed(formats):
            fid = str(f.get("format_id") or "")
            codec = f.get("vcodec")
            if codec == "none" or f.get("has_drm") or not fid:
                continue
            ext = f.get("ext", "?")
            selector = "bv*"
            sound = f.get("acodec") or "音轨未知"
            if sound == "none":
                sound = "无音频"
                if audio:
                    preferred = {"mp4": "m4a", "webm": "webm"}.get(ext)
                    selector += f"+(ba[ext={preferred}]/ba)" if preferred else "+ba"
                    sound = "自动配音轨"
            size = f.get("filesize") or f.get("filesize_approx")
            resolution = f.get("resolution") or str(f.get("height") or "?") + "p"
            label = f"{resolution}  {f.get('fps') or '?'}fps  {ext}  {codec or '?'}  {sound}  #{fid}"
            if size:
                label += f"  ≈{size / 1048576:.0f} MiB"
            rows.append((label, (_stream_key(f), selector)))
        if not rows:
            raise ValueError("没有可用视频格式，请检查链接或 Cookie")
        return rows
    finally:
        _cleanup(tmp)


# 单个视频下载
def download_video(video_url, output_dir, time_start=None, time_end=None,
                   cookie_path=None, log=print, progress_hook=None,
                   selection=None, profile=None):
    download = download_bilibili_video if is_bilibili_url(video_url) else _download_single
    return download(video_url, output_dir, time_start, time_end, cookie_path,
                    log, progress_hook, selection, profile)


def _download_single(video_url, output_dir, time_start, time_end, cookie_path,
                     log, progress_hook, selection, profile, bili=False):
    hook = progress_hook or (lambda event: None)
    profile = profile or Profile()
    work = tmp = source = None
    try:
        hook(dict(status="stage", text="正在解析视频"))
        opts = _video_options(video_url, log, bili)
        # 启动时打印路径信息，方便排查
        log(f"[调试] DENO路径  = {_DENO_PATH}  存在={os.path.isfile(_DENO_PATH)}")
        log(f"[调试] FFMPEG路径= {_FFMPEG_PATH}  存在={os.path.isfile(_FFMPEG_PATH)}")
        pp_ok, fd_ok = _ytdlp_ffmpeg_status()
        log(f"[调试] yt-dlp识别ffmpeg={pp_ok}, 分段下载可用={fd_ok}")
        if (time_start or time_end) and not fd_ok:
            raise RuntimeError("yt-dlp 未识别到 ffmpeg，无法使用时间段下载")

        folder, _ = _output_paths(output_dir, None, None)
        folder.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix="clipbox-", dir=folder))
        if bili or "nicovideo.jp" in video_url or "nico.ms" in video_url:
            fmt = "bestvideo+bestaudio/best"
        else:
            fmt = "bestvideo[ext=mp4][protocol!*=m3u8]+bestaudio[ext=m4a][protocol!*=m3u8]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"

        def postprocess(event):
            if event["status"] == "started" and event["postprocessor"] == "Merger":
                hook(dict(status="stage", text="正在合并音视频"))

        if selection:
            key, spec = selection

            def select_format(ctx):
                available = [f for f in ctx["formats"] if not f.get("has_drm") and
                             (f.get("vcodec") == "none" or _stream_key(f) == key)]
                selected = list(ydl.build_format_selector(spec)(dict(ctx, formats=available)))
                if not selected:
                    raise ValueError("所选格式或配套音轨已不可用，请重新解析格式")
                return selected

            fmt = select_format
        opts.update(format=fmt, noprogress=True,
                    postprocessor_hooks=[postprocess],
                    outtmpl=str(work).replace("%", "%%") + "/source.%(ext)s")
        # 时间区间裁剪：使用 yt-dlp 原生的 download_ranges，保持最高画质
        if time_start or time_end:
            from yt_dlp.utils import download_range_func
            start_sec = _hms_to_sec(time_start) if time_start else 0
            end_sec = _hms_to_sec(time_end) if time_end else float("inf")
            if end_sec <= start_sec:
                raise ValueError("结束时间必须晚于开始时间")
            opts["download_ranges"] = download_range_func(None, [(start_sec, end_sec)])
            # 分段下载只复制，避免 yt-dlp 在进度监控外先做一次转码。
            opts["force_keyframes_at_cuts"] = False
            if not bili:
                # ffmpeg 下载分段时需要代理和 UA 才能连接 Google 视频服务器
                ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                opts["external_downloader_args"] = {
                    "ffmpeg_i": ["-user_agent", ua, "-http_proxy", opts["proxy"]],
                }
            log(f"  时间区间: {time_start or '开头'} → {time_end or '结尾'}")
            hook(dict(status="stage", text="正在下载片段"))

        opts, tmp = _apply_cookie(opts, cookie_path)
        with _SingleVideoDL(opts, hook) as ydl:
            info = ydl.extract_info(video_url, download=True)
        source = _take_downloaded_file(info, work)
        _, name = _output_paths(output_dir, info.get("title"), info.get("upload_date"))
        final = save_media(source, folder / name, profile, log, hook, cut=bool(time_start or time_end))
        _cleanup(source)
        return True, final
    except Exception as exc:
        log(f"❌ 下载或处理失败 {exc}")
        if source:
            log(f"已保留源文件，可用「本地转码」直接重试：{source}")
        elif work and any(work.iterdir()):
            log(f"下载未完成，文件位于 {work}")
        return False, ""
    finally:
        _cleanup(tmp)
        if work:
            try:
                work.rmdir()
            except OSError:
                pass


class _YtdlpLogger:
    """把 yt-dlp 内部日志转发到 log 回调，同时解析进度信息"""
    _ANSI_RE = re.compile(r'\x1b\[[0-9;]*m')
    # 匹配多种 yt-dlp 进度格式：
    # [download]  45.2% of ~  50.00MiB at    5.00MiB/s ETA 00:05
    # [download]  45.2% of 50.00MiB at 5.00MiB/s ETA 00:05
    # [download] 100% of 50.00MiB
    _PROGRESS_RE = re.compile(
        r'\[download\]\s+([\d.]+)%'
        r'(?:\s+of\s+~?\s*([\d.]+\S+))?'
        r'(?:\s+at\s+([\d.]+\S+))?'
        r'(?:\s+ETA\s+(\S+))?'
    )

    def __init__(self, log_fn, filter_tab=False, progress_callback=None):
        self._log = log_fn
        self._filter_tab = filter_tab
        self._progress_callback = progress_callback

    def _clean(self, msg):
        """去除 ANSI 转义码，确保纯文本输出"""
        return self._ANSI_RE.sub('', msg)

    def _try_parse_progress(self, msg):
        """尝试解析 yt-dlp 输出的下载进度行并通知 GUI"""
        if not self._progress_callback:
            return False
        m = self._PROGRESS_RE.search(msg)
        if m:
            pct = m.group(1)
            size = m.group(2) or "N/A"
            speed = m.group(3) or "N/A"
            eta = m.group(4) or "N/A"
            self._progress_callback({
                "status": "downloading",
                "_percent_str": f"{pct}%",
                "_speed_str": speed,
                "_eta_str": eta,
                "_total_bytes_str": size,
            })
            # 100% 时额外发一个 finished
            try:
                if float(pct) >= 100:
                    self._progress_callback({
                        "status": "finished",
                        "_total_bytes_str": size,
                    })
            except ValueError:
                pass
            return True
        return False

    def debug(self, msg):
        msg = self._clean(msg)
        if msg.startswith("[debug]"):
            return
        if self._filter_tab and "[youtube:tab]" in msg:
            return
        # 进度行只通知 GUI，不重复写入日志（避免刷屏）
        if self._try_parse_progress(msg):
            return
        self._log(msg)

    def info(self, msg):
        msg = self._clean(msg)
        if self._filter_tab and "[youtube:tab]" in msg:
            return
        if self._try_parse_progress(msg):
            return
        self._log(msg)

    def warning(self, msg):
        msg = self._clean(msg)
        self._log(f"[警告] {msg}")

    def error(self, msg):
        msg = self._clean(msg)
        self._log(f"[错误] {msg}")