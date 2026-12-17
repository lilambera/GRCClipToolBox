from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse


def is_bilibili_url(url):
    if not isinstance(url, str):
        return False
    raw = url.strip()
    if not raw:
        return False
    parsed = urlparse(raw if "://" in raw else "https://" + raw)
    host = (parsed.hostname or "").lower().rstrip(".")
    return host == "bilibili.com" or host.endswith(".bilibili.com")


def _proxy_for_url(video_url):
    """B 站直连。空字符串让 yt-dlp 忽略环境变量和系统代理。"""
    if is_bilibili_url(video_url):
        return ""
    return None


def _output_paths(output_dir, title, upload_date):
    path = Path(output_dir).absolute()
    if path.suffix and not path.is_dir():
        return path.parent, path.stem
    name = "".join(c if c.isalnum() or c in " -_" else "_" for c in (title or "video"))
    if upload_date and len(upload_date) == 8:
        name = datetime.strptime(upload_date, "%Y%m%d").strftime("%m_%d_") + name
    return path, name


def _take_downloaded_file(info, folder):
    for item in [*(info.get("requested_downloads") or []), info]:
        if item.get("filepath"):
            path = Path(item["filepath"])
            if path.is_file() and path.resolve().parent == folder.resolve():
                return path
    raise FileNotFoundError("下载结束但未找到合并后的视频文件")


def bilibili_options(url):
    return dict(proxy=_proxy_for_url(url), http_headers={"Referer": "https://www.bilibili.com/"})


def download_bilibili_video(video_url, output_dir, time_start=None, time_end=None,
                            cookie_path=None, log=print, progress_hook=None,
                            selection=None, profile=None):
    """B 站直连，沿用单视频的格式选择、保存和错误处理。"""
    from YTdownload import _download_single
    if not is_bilibili_url(video_url):
        log("❌ 不是 B 站视频链接")
        return False, ""
    log("  B 站链接，不使用代理")
    return _download_single(video_url, output_dir, time_start, time_end, cookie_path,
                            log, progress_hook, selection, profile, bili=True)
