"""Download output profiles and FFmpeg progress for the Windows desktop app."""
import json
import subprocess
import tempfile
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from paths import ffmpeg_bin


VIDEO_CODECS = {"h264": "H.264", "hevc": "H.265", "av1": "AV1", "vp9": "VP9", "copy": "保持原始"}
AUDIO_CODECS = {"aac": "AAC", "opus": "Opus", "mp3": "MP3", "flac": "FLAC",
                "copy": "保持原始", "none": "无音频"}
AUDIO_ENCODERS = {"aac": "aac", "opus": "libopus", "mp3": "libmp3lame", "flac": "flac"}
LOSSY_AUDIO = ("aac", "opus", "mp3")
BITRATES = (None, 64, 96, 128, 160, 192, 256, 320)
ENGINES = {"cpu": "CPU", "auto": "自动 · 优先 GPU", "nvenc": "NVIDIA NVENC",
           "qsv": "Intel QSV", "amf": "AMD AMF"}
CPU_ENCODERS = {"h264": "libx264", "hevc": "libx265", "av1": "libsvtav1", "vp9": "libvpx-vp9"}
PRESETS = {
    "cpu": ("veryfast", "fast", "medium", "slow"),
    "qsv": ("veryfast", "fast", "medium", "slow"),
    "nvenc": ("p2", "p3", "p5", "p6"),
    "amf": ("speed", "speed", "balanced", "quality"),
}


def container_extension(video, audio):
    if video in ("h264", "hevc", "av1") and audio in ("aac", None):
        return ".mp4"
    if video in ("av1", "vp9") and audio in ("opus", "vorbis", None):
        return ".webm"
    return ".mkv"


@dataclass(frozen=True)
class Profile:
    video: str = "h264"
    audio: str = "aac"
    bitrate: int | None = None
    engines: tuple[str, ...] = ("cpu",)
    quality: int = 18
    speed: int = 1

    @property
    def original(self):
        return self.video == self.audio == "copy"

    def suggested_extension(self):
        # A copied stream's codec is only known after probing the downloaded file.
        if "copy" in (self.video, self.audio):
            return ""
        return container_extension(self.video, None if self.audio == "none" else self.audio)

    def video_args(self, engine):
        preset = PRESETS[engine][self.speed]
        q = str(self.quality)
        if engine == "cpu":
            args = ["-c:v", CPU_ENCODERS[self.video], "-crf", q, "-pix_fmt", "yuv420p"]
            if self.video == "vp9":
                return args + ["-b:v", "0", "-cpu-used", ("5", "4", "2", "1")[self.speed]]
            if self.video == "av1":
                preset = ("10", "8", "6", "4")[self.speed]
            return args + ["-preset", preset]
        args = ["-c:v", f"{self.video}_{engine}", "-pix_fmt", "nv12"]
        if engine == "nvenc":
            return args + ["-preset", preset, "-rc", "vbr", "-cq", q, "-b:v", "0"]
        if engine == "qsv":
            return args + ["-preset", preset, "-global_quality", q]
        return args + ["-quality", preset, "-rc", "cqp", "-qp_i", q, "-qp_p", q]


def encoder_candidates(video):
    if video == "copy":
        return ()
    return ("qsv", "cpu") if video == "vp9" else ("nvenc", "qsv", "amf", "cpu")


def available_engines(video, cancelled):
    """Probe the selected codec when its encoder list opens."""
    profile = Profile(video=video)
    found = []
    for engine in encoder_candidates(video):
        if cancelled.is_set():
            return ()
        # Probe the actual driver, not just the list of compiled encoders.
        try:
            probe = subprocess.run(
                [ffmpeg_bin(), "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                 "color=size=640x360", "-frames:v", "1", *profile.video_args(engine),
                 "-f", "null", "-"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired:
            continue
        if probe.returncode == 0:
            found.append(engine)
    return tuple(found)


def engine_choices(found):
    return ("auto", *found)


def clock(seconds):
    if seconds is None:
        return "--:--:--"
    minutes, secs = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{secs:02}"


def _probe(source):
    result = subprocess.run(
        [ffmpeg_bin("ffprobe.exe"), "-v", "error", "-show_entries",
         "stream=codec_type,codec_name:format=duration", "-of", "json", str(source)],
        capture_output=True, encoding="utf-8", errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError(result.stderr)
    info = json.loads(result.stdout)
    codecs = {}
    for stream in info["streams"]:
        codecs.setdefault(stream["codec_type"], stream.get("codec_name"))
    if not codecs.get("video"):
        raise ValueError("未找到视频轨道")
    try:
        duration = float(info["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        duration = 0
    return codecs, duration


class _StartupError(RuntimeError):
    """No output timestamp was produced before FFmpeg failed."""


class FFmpegProgress:
    def __init__(self, stage, duration, hook):
        self.stage = stage
        self.duration = duration
        self.hook = hook
        self.position = 0
        self.fields = {}

    def feed(self, line):
        key, sep, value = line.strip().partition("=")
        if not sep or key.startswith("["):
            return False
        value = value.strip()
        if key == "out_time_us" and value.isdigit():
            self.position = int(value) / 1e6
        if key == "progress":
            self.update()
            self.fields.clear()
        elif key in ("frame", "fps", "stream_0_0_q", "total_size", "out_time", "bitrate", "speed"):
            self.fields[key] = value
        return True

    def update(self):
        duration, position = self.duration, self.position
        stats = self.fields
        pct = min(99.9, 100 * position / duration) if duration > 0 else None
        try:
            speed = float(stats.get("speed", "").rstrip("x"))
        except ValueError:
            speed = 0
        eta = (duration - position) / speed if speed > 0 and duration else None
        label = f"{self.stage}  {pct:.1f}%" if pct is not None else self.stage
        text = f"{label}   {clock(position)} / {clock(duration or None)}   剩余 {clock(eta)}"
        self.hook(dict(status="processing", percent=pct, position=position, text=text))


def _encode(args, stage, duration, hook):
    errors = deque(maxlen=12)
    progress = FFmpegProgress(stage, duration, hook)
    progress.update()
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding="utf-8", errors="replace",
                          creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        for line in proc.stdout:
            if not progress.feed(line):
                errors.append(line.strip())
        if proc.wait():
            error = RuntimeError if progress.position else _StartupError
            raise error("FFmpeg 处理失败 " + "\n".join(errors))


def _convert(source, folder, profile, log, hook, cut):
    hook(dict(status="stage", text="检测音视频编码"))
    codecs, duration = _probe(source)
    video = codecs["video"] if profile.video == "copy" else profile.video
    audio = (codecs["audio"] or "unknown") if "audio" in codecs else None
    if profile.audio == "none":
        audio = None
    elif "audio" in codecs and profile.audio != "copy":
        audio = profile.audio

    encode_video = profile.video != "copy" and (cut or video != codecs["video"])
    explicit_rate = profile.audio in LOSSY_AUDIO and profile.bitrate is not None
    encode_audio = audio and profile.audio != "copy" and (cut or audio != codecs.get("audio") or explicit_rate)
    target = folder / ("output" + container_extension(video, audio))
    stage = "视频转码" if encode_video else "音频转码" if encode_audio else "重新封装"
    log(f"{stage} · 输入 {codecs['video']} / {codecs.get('audio', '无音频')} · 时长 {clock(duration or None)}")
    log(f"输出 {target.suffix} · {video} / {audio or '无音频'}")
    args = [ffmpeg_bin(), "-nostdin", "-hide_banner", "-nostats", "-loglevel", "error",
            "-progress", "pipe:1", "-i", str(source), "-map", "0:v:0"]
    if cut and encode_video:
        # Decode the range preroll and start the new stream at the cut.
        args += ["-ss", "0"]
    if not audio:
        args += ["-an"]
    else:
        args += ["-map", "0:a:0", "-c:a", AUDIO_ENCODERS[audio] if encode_audio else "copy"]
        if encode_audio and audio in LOSSY_AUDIO:
            rate = profile.bitrate or 192
            args += ["-b:a", f"{rate}k"]
            log(f"音频目标码率 {rate} kbps")
    if target.suffix == ".mp4":
        args += ["-movflags", "+faststart"]
        if video == "hevc":
            args += ["-tag:v", "hvc1"]
    if not encode_video:
        _encode(args + ["-c:v", "copy", str(target)], stage, duration, hook)
        return target

    engines = profile.engines
    if not engines:
        raise RuntimeError(f"未检测到可用的 {VIDEO_CODECS[video]} 编码器")
    for engine in engines:
        options = profile.video_args(engine)
        log("编码参数 " + " ".join(options))
        try:
            _encode(args + options + [str(target)], stage + " · " + engine, duration, hook)
            return target
        except _StartupError as exc:
            if engine == engines[-1]:
                raise
            log(f"{exc}\n硬件转码失败，尝试下一编码器")
            target.unlink(missing_ok=True)


def save_media(source, base, profile, log, hook, *, cut=False):
    """Publish only complete files. The caller owns and cleans the downloaded source."""
    source, base = Path(source), Path(base)
    with tempfile.TemporaryDirectory(dir=base.parent, prefix="clipbox-output-") as folder:
        ready = source if profile.original else _convert(source, Path(folder), profile, log, hook, cut)
        ext = ready.suffix
        index = 0
        while True:
            suffix = f" ({index})" if index else ""
            final = base.parent / (base.name + suffix + ext)
            try:
                # Windows rename fails if another job has already published this name.
                ready.rename(final)
                break
            except FileExistsError:
                index += 1
    log(f"✅ 完成 {final}")
    return str(final)
