import os
import threading
import time
import json
import tkinter as tk
import tempfile
from datetime import datetime
from tkinter import ttk, filedialog, messagebox
import webbrowser
from workspace_ui import Workspace, panel, tool_grid, file_row, log_panel, FONT, MUTED, LINK, OUTPUT_BG, OUTPUT_FG

from addSubtitle import burn_subtitles
from AssToTxt import extract_ass_text
from YTTxtReformat import reformat_text
from TimeStamps import ass_timestamps
from YTdownload import get_channel_videos, download_video, list_formats
from media_output import (AUDIO_CODECS, BITRATES, ENGINES, LOSSY_AUDIO, VIDEO_CODECS,
                          Profile, available_engines, clock, encoder_candidates, engine_choices, save_media)
from CookiesGain import get_bilibili_cookies, get_youtube_cookies
from whisperLocal import whisper_trans
from paths import get_app_dir, get_resource_dir

CONFIG_FILE = os.path.join(get_app_dir(), "config.json")

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_config(config, *, video_engines=None):
    if video_engines is None:
        video_engines = load_config().get("video_engines")
    if video_engines is not None:
        config = {**config, "video_engines": video_engines}
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4)
    except:
        pass

def addSubtitle_gui(parent, btn):
    var_input    = tk.StringVar()
    var_sub      = tk.StringVar()
    var_output   = tk.StringVar()
    config = load_config()
    default_workdir = config.get("work_dir", os.path.join(tempfile.gettempdir(), "subtitle_workdir"))
    var_workdir = tk.StringVar(value=default_workdir)
    var_crf      = tk.IntVar(value=23)
    var_abitrate = tk.StringVar(value="192k")


    parent.columnconfigure(0, weight=1)
    #文件与路径
    frame_files = panel(parent, "文件与路径", 0)

    def browse_input():
        path = filedialog.askopenfilename(
            title="选择输入视频",
            filetypes=[
                ("视频文件", "*.mp4 *.mkv *.avi *.mov *.flv *.wmv")
            ]
        )
        if path:
            var_input.set(path)

            #输出同步
            if not var_output.get():
                base, ext = os.path.splitext(path)
                var_output.set(base + "_STadded" + ext)

    def browse_sub():
        path = filedialog.askopenfilename(
            title="选择字幕文件",
            filetypes=[
                ("ASS/SSA 字幕", "*.ass *.ssa"),
                ("SRT 字幕",     "*.srt")
            ]
        )
        if path:
            var_sub.set(path)

    def browse_output():
        path = filedialog.asksaveasfilename(
            title="输出文件保存位置",
            defaultextension=".mp4",
            filetypes=[("MP4 文件", "*.mp4"), ("所有文件", "*.*")]
        )
        if path:
            var_output.set(path)

    def browse_workdir():
        path = filedialog.askdirectory(title="选择工作目录")
        if path:
            var_workdir.set(path)
            config["work_dir"] = path
            save_config(config)

    file_row(frame_files, 0, "输入视频", var_input,   browse_input)
    file_row(frame_files, 1, "字幕文件", var_sub,     browse_sub)
    file_row(frame_files, 2, "输出路径", var_output,  browse_output)
    file_row(frame_files, 3, "工作目录", var_workdir, browse_workdir)
    ttk.Label(frame_files, text="请使用纯英文工作目录，确保可用空间大于视频大小。",
              foreground=MUTED).grid(row=4, column=1, sticky="w", pady=(0,4))

    #编码参数
    frame_param = panel(parent, "编码参数", 1)

    ttk.Label(frame_param, text="画质 (CRF)").grid(
        row=0, column=0, sticky="w")
    ttk.Spinbox(frame_param, from_=0, to=51, textvariable=var_crf,
                width=6).grid(row=0, column=1, sticky="w", padx=8)

    ttk.Label(frame_param, text="音频码率").grid(
        row=0, column=2, sticky="w", padx=(20, 0))
    ttk.Combobox(frame_param, textvariable=var_abitrate,
                 values=["128k", "192k", "256k", "320k"],
                 width=7, state="readonly").grid(
        row=0, column=3, sticky="w", padx=8)

    ttk.Label(frame_param, text="CRF 越低，画质越高，文件越大。", foreground=MUTED).grid(
        row=0, column=4, padx=(12, 0))

    #日志输出
    _, append_log = log_panel(parent, 2)


    def start():
        inp = var_input.get().strip()
        sub = var_sub.get().strip()
        out = var_output.get().strip()

        if not inp or not sub or not out:
            messagebox.showwarning("缺少参数", "请填写输入视频、字幕文件和输出路径！")
            return
        if not os.path.isfile(inp):
            messagebox.showerror("文件不存在", f"找不到输入视频：\n{inp}")
            return
        if not os.path.isfile(sub):
            messagebox.showerror("文件不存在", f"找不到字幕文件：\n{sub}")
            return

        btn.configure(state="disabled", text="处理中…")

        def task():
            success = burn_subtitles(
                input_video=inp,
                subtitle_file=sub,
                output_video=out,
                work_dir=var_workdir.get().strip(),
                crf=var_crf.get(),
                audio_bitrate=var_abitrate.get(),
                log_callback=append_log
            )
            parent.after(0, on_done, success, out)

        threading.Thread(target=task, daemon=True).start()

    def on_done(success, out_path):
        btn.configure(state="normal", text="开始烧录")
        if success:
            if messagebox.askyesno("完成", f"烧录完成！\n\n{out_path}\n\n是否打开所在文件夹？"):
                os.startfile(os.path.dirname(os.path.abspath(out_path)))
        else:
            messagebox.showerror("失败", "烧录失败，请查看日志。")

    btn.configure(command=start)

def assExtract_gui(parent, btn):
    parent.columnconfigure(1, weight=1)
    var_input  = tk.StringVar()
    var_output = tk.StringVar()

    def browse_input():
        path = filedialog.askopenfilename(
            title="选择 ASS 字幕文件",
            filetypes=[("ASS/SSA 字幕", "*.ass *.ssa"), ("所有文件", "*.*")]
        )
        if path:
            var_input.set(path)
            if not var_output.get():
                base, _ = os.path.splitext(path)
                var_output.set(base + "_text.txt")

    def browse_output():
        path = filedialog.asksaveasfilename(
            title="输出文件保存位置",
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")]
        )
        if path:
            var_output.set(path)

    file_row(parent, 0, "ASS 文件", var_input,  browse_input)
    file_row(parent, 1, "输出路径", var_output, browse_output)


    def start():
        inp = var_input.get().strip()
        out = var_output.get().strip() or None

        if not inp or not os.path.isfile(inp):
            messagebox.showerror("文件不存在", "请选择有效的ass文件")
            return

        btn.configure(state="disabled", text="处理中…")

        def on_done(out_path, count):
            btn.configure(state="normal", text="开始提取")
            if messagebox.askyesno("完成", f"提取完成，共 {count} 行\n\n{out_path}\n\n是否打开所在文件夹？"):
                os.startfile(os.path.dirname(os.path.abspath(out_path)))

        def task():
            try:
                out_path, count = extract_ass_text(inp, out)
                parent.after(0, on_done, out_path, count)
            except Exception as e:
                parent.after(0, lambda: btn.configure(state="normal", text="开始提取"))
                parent.after(0, messagebox.showerror, "错误", f"提取失败：{e}")
        threading.Thread(target=task, daemon=True).start()

    btn.configure(command=start)

def txtTransform_gui(parent, btn):
    var_input  = tk.StringVar()
    var_output = tk.StringVar()

    parent.columnconfigure(1, weight=1)

    def browse_input():
        path = filedialog.askopenfilename(
            title="选择文本文件",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")]
        )
        if path:
            var_input.set(path)

    def browse_output():
        path = filedialog.asksaveasfilename(
            title="输出文件保存位置",
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")]
        )
        if path:
            var_output.set(path)

    file_row(parent, 0, "输入文件", var_input,  browse_input)
    file_row(parent, 1, "输出路径", var_output, browse_output)


    def start():
        inp = var_input.get().strip()
        out = var_output.get().strip() or None

        if not inp:
            messagebox.showwarning("缺少参数", "请选择输入文件！")
            return
        if not os.path.isfile(inp):
            messagebox.showerror("文件不存在", f"找不到文件：\n{inp}")
            return

        btn.configure(state="disabled", text="处理中…")

        def on_done(out_path, count):
            btn.configure(state="normal", text="开始转换")
            if messagebox.askyesno("完成", f"转换完成，共 {count} 行\n\n{out_path}\n\n是否打开所在文件夹？"):
                os.startfile(os.path.dirname(os.path.abspath(out_path)))

        def task():
            out_path, count = reformat_text(inp, out)
            parent.after(0, on_done, out_path, count)

        threading.Thread(target=task, daemon=True).start()

    btn.configure(command=start)

def timestamps_gui(parent, btn):
    var_input       = tk.StringVar()
    var_start_after = tk.StringVar()

    parent.columnconfigure(1, weight=1)

    # 文件与路径行
    ttk.Label(parent, text="ASS 文件", width=10, anchor="w").grid(
        row=0, column=0, sticky="e", padx=(0, 6))
    ttk.Entry(parent, textvariable=var_input, width=24).grid(
        row=0, column=1, sticky="ew")
    ttk.Button(parent, text="浏览", width=7,
               command=lambda: var_input.set(
                   filedialog.askopenfilename(
                       title="选择 ASS 字幕文件",
                       filetypes=[("ASS/SSA 字幕", "*.ass *.ssa"), ("所有文件", "*.*")]
                   ) or var_input.get()
               )).grid(row=0, column=2, padx=(6, 0))

    # 起始过滤行
    ttk.Label(parent, text="起始过滤", width=10, anchor="w").grid(
        row=1, column=0, sticky="e", padx=(0, 6))
    ttk.Entry(parent, textvariable=var_start_after, width=16).grid(
        row=1, column=1, sticky="w", pady=10)
    ttk.Label(parent, text="例如 00:01:30.0，留空提取全部",
              foreground=MUTED).grid(row=2, column=1, columnspan=2, sticky="w", pady=(0, 8))


    # 结果文本框 + 复制按钮
    result_frame = ttk.Frame(parent)
    parent.rowconfigure(4, weight=1)
    result_frame.grid(row=4, column=0, columnspan=3, sticky="nsew")
    result_frame.rowconfigure(0, weight=1)
    result_frame.columnconfigure(0, weight=1)

    result_text = tk.Text(result_frame, width=1, height=6, wrap="word", bg=OUTPUT_BG, fg=OUTPUT_FG,
                          relief="flat", padx=12, pady=9,
                          font=(FONT, 7), state="disabled")
    result_text.grid(row=0, column=0, sticky="nsew")
    scroll = ttk.Scrollbar(result_frame, command=result_text.yview)
    scroll.grid(row=0, column=1, sticky="ns")
    result_text.configure(yscrollcommand=scroll.set)

    def copy_result():
        content = result_text.get("1.0", "end").strip()
        if content:
            parent.clipboard_clear()
            parent.clipboard_append(content)

    ttk.Button(result_frame, text="复制", width=6,
               command=copy_result).grid(row=0, column=2, padx=(6, 0), sticky="n")

    def start():
        inp = var_input.get().strip()
        start_after = var_start_after.get().strip() or None

        if not inp:
            messagebox.showwarning("缺少参数", "请选择 ASS 字幕文件！")
            return
        if not os.path.isfile(inp):
            messagebox.showerror("文件不存在", f"找不到字幕文件：\n{inp}")
            return

        btn.configure(state="disabled", text="处理中…")

        def on_done(result, count):
            btn.configure(state="normal", text="开始提取")
            result_text.configure(state="normal")
            result_text.delete("1.0", "end")
            result_text.insert("end", result)
            result_text.configure(state="disabled")

        def task():
            result, count = ass_timestamps(inp, start_after)
            parent.after(0, on_done, result, count)

        threading.Thread(target=task, daemon=True).start()

    btn.configure(command=start)

def ytDownload_gui(parent, btn):
    config = load_config()

    parent.columnconfigure(0, weight=1)

    #下载模式
    frame_mode = panel(parent, "下载模式", 0)
    var_mode = tk.StringVar(value="single")

    def on_mode_change():
        is_single = var_mode.get() == "single"
        if is_single:
            frame_date.master.grid_remove()
            url_label.configure(text="视频链接")
        else:
            frame_date.master.grid()
            url_label.configure(text="列表链接")
        parent.event_generate("<<ContentChanged>>", when="tail")

    ttk.Radiobutton(frame_mode, text="单个视频",
                    variable=var_mode, value="single",
                    command=on_mode_change).grid(row=0, column=0, sticky="w", padx=(0, 30))
    ttk.Radiobutton(frame_mode, text="YouTube 频道批量下载",
                    variable=var_mode, value="channel",
                    command=on_mode_change).grid(row=0, column=1, sticky="w",padx=(0, 0))

    # URL
    frame_url = ttk.Frame(frame_mode)
    frame_url.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(10, 0))
    frame_mode.columnconfigure(2, weight=1)
    frame_url.columnconfigure(1, weight=1)

    var_url = tk.StringVar()
    url_label = ttk.Label(frame_url, text="视频链接", width=10)
    url_label.grid(row=0, column=0, sticky="w")
    ttk.Entry(frame_url, textvariable=var_url, width=24).grid(
        row=0, column=1, sticky="ew")

    #时间区间切片
    frame_time = panel(parent, "截取片段", 1)

    def make_hms(parent):
        vars_ = [tk.StringVar(value="0") for _ in range(3)]
        frm = ttk.Frame(parent)
        for i, (var, mx) in enumerate(zip(vars_, (99, 59, 59))):
            if i:
                ttk.Label(frm, text=":").pack(side="left")
            ttk.Spinbox(frm, from_=0, to=mx, textvariable=var, width=3).pack(side="left")
        return frm, vars_

    def hms_str(vars_):
        values = [v.get().strip() for v in vars_]
        if not all(value.isdecimal() for value in values):
            raise ValueError
        h, m, s = map(int, values)
        if not (0 <= h <= 99 and 0 <= m < 60 and 0 <= s < 60):
            raise ValueError
        if h == m == s == 0:
            return None
        return f"{h:02d}:{m:02d}:{s:02d}"

    ttk.Label(frame_time, text="开始时间", width=8, anchor="w").grid(
        row=0, column=0, sticky="e", padx=(0, 6))
    frm_t_start, var_t_start = make_hms(frame_time)
    frm_t_start.grid(row=0, column=1, sticky="w")

    ttk.Label(frame_time, text="结束时间", width=8, anchor="w").grid(
        row=0, column=2, sticky="e", padx=(24, 6))
    frm_t_end, var_t_end = make_hms(frame_time)
    frm_t_end.grid(row=0, column=3, sticky="w")
    ttk.Label(frame_time, text="时分秒", foreground=MUTED).grid(
        row=0, column=4, sticky="w", padx=(8, 0))

    #频道日期区间
    frame_date = panel(parent, "频道日期范围", 2)

    var_d_start = tk.StringVar()
    var_d_end   = tk.StringVar()

    ttk.Label(frame_date, text="开始日期", width=8, anchor="w").grid(
        row=0, column=0, sticky="e", padx=(0, 6))
    ent_d_start = ttk.Entry(frame_date, textvariable=var_d_start, width=12)
    ent_d_start.grid(row=0, column=1, sticky="w")
    ttk.Label(frame_date, text="YYYY-MM-DD", foreground=MUTED).grid(
        row=0, column=2, sticky="w", padx=(6, 24))

    ttk.Label(frame_date, text="结束日期", width=8, anchor="w").grid(
        row=0, column=3, sticky="e", padx=(0, 6))
    ent_d_end = ttk.Entry(frame_date, textvariable=var_d_end, width=12)
    ent_d_end.grid(row=0, column=4, sticky="w")
    ttk.Label(frame_date, text="默认今天", foreground=MUTED).grid(
        row=0, column=5, sticky="w", padx=(6, 0))

    ttk.Label(frame_date, text="请使用频道的视频或直播列表链接。", foreground=MUTED).grid(
        row=1, column=0, columnspan=6, sticky="w", pady=(8, 0))

    pair = ttk.Frame(parent, style="Page.TFrame")
    pair.grid(row=3, column=0, sticky="ew")
    pair.columnconfigure((0, 1), weight=1, uniform="download")
    settings = panel(pair, "下载格式与输出", 0)
    settings.master.grid_configure(padx=(0, 6))

    #保存位置
    frame_path = panel(pair, "保存位置", 0)
    frame_path.master.grid_configure(column=1, padx=(6, 0))
    frame_path.columnconfigure(1, weight=1)

    var_save_dir = tk.StringVar(value=config.get("yt_save_dir", ""))

    def browse_save():
        if var_mode.get() == "single":
            ext = get_profile().suggested_extension() or ".mp4"
            path = filedialog.asksaveasfilename(
                title="保存视频文件（实际扩展名按输出格式确定，同名自动编号）", defaultextension=ext,
                filetypes=[("视频文件", "*" + ext), ("所有文件", "*.*")])
        else:
            path = filedialog.askdirectory(title="选择保存目录")
        if path:
            var_save_dir.set(path)
            config["yt_save_dir"] = path
            save_config(config)

    file_row(frame_path, 0, "输出路径", var_save_dir, browse_save)

    #Cookie
    frame_cookie = ttk.Frame(frame_path)
    frame_cookie.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(10, 0))
    frame_cookie.columnconfigure(1, weight=1)

    def cookie_key(site):
        return "bili_cookie_path" if site == "bilibili" else "yt_cookie_path"

    # 旧配置只有一条路径。文件名像 B 站 Cookie 时归到 bilibili，避免占着 youtube 的位置。
    if "bili_cookie_path" not in config and "bilibili" in os.path.basename(config.get("yt_cookie_path", "")).lower():
        config["bili_cookie_path"] = config.get("yt_cookie_path", "")
        config["yt_cookie_path"] = ""
        config["cookie_site"] = "bilibili"
        save_config(config)

    cookie_site = config.get("cookie_site", "youtube")
    if cookie_site not in ("youtube", "bilibili"):
        cookie_site = "youtube"
    active_cookie_path = config.get(cookie_key(cookie_site), "")

    var_use_cookie  = tk.BooleanVar(value=config.get("use_cookie", bool(active_cookie_path)))
    var_cookie_site = tk.StringVar(value=cookie_site)
    var_cookie_path = tk.StringVar(value=active_cookie_path)
    shown_cookie_site = [cookie_site]

    def set_cookie_controls():
        enabled = "normal" if var_use_cookie.get() else "disabled"
        ent_cookie.configure(state=enabled)
        btn_cookie.configure(state=enabled)

    def on_cookie_toggle():
        config["use_cookie"] = var_use_cookie.get()
        save_config(config)
        set_cookie_controls()

    def on_cookie_site(_event=None):
        new_site = var_cookie_site.get()
        if new_site not in ("youtube", "bilibili"):
            return
        old_site = shown_cookie_site[0]
        if new_site == old_site:
            return
        config[cookie_key(old_site)] = var_cookie_path.get().strip()
        shown_cookie_site[0] = new_site
        config["cookie_site"] = new_site
        var_cookie_path.set(config.get(cookie_key(new_site), ""))
        save_config(config)

    def browse_cookie():
        path = filedialog.askopenfilename(
            title="选择 Cookie 文件",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")]
        )
        if path:
            var_cookie_path.set(path)
            site = var_cookie_site.get()
            config[cookie_key(site)] = path
            config["cookie_site"] = site
            save_config(config)

    ttk.Checkbutton(frame_cookie, text="使用 Cookie 文件", style="Cookie.TCheckbutton",
                    variable=var_use_cookie,
                    command=on_cookie_toggle).grid(
        row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(frame_cookie, text="站点", width=10).grid(row=1, column=0, sticky="w")
    cmb_cookie_site = ttk.Combobox(
        frame_cookie, textvariable=var_cookie_site,
        values=["youtube", "bilibili"], width=10, state="readonly",
    )
    cmb_cookie_site.grid(row=1, column=1, columnspan=2, sticky="ew", pady=7)
    cmb_cookie_site.bind("<<ComboboxSelected>>", on_cookie_site)
    ttk.Label(frame_cookie, text="Cookie 路径", width=10).grid(row=2, column=0, sticky="w")
    ent_cookie = ttk.Entry(frame_cookie, textvariable=var_cookie_path, width=15,
                           state="normal" if var_use_cookie.get() else "disabled")
    ent_cookie.grid(row=2, column=1, sticky="ew")
    btn_cookie = ttk.Button(frame_cookie, text="浏览", command=browse_cookie, width=7,
                            state="normal" if var_use_cookie.get() else "disabled")
    btn_cookie.grid(row=2, column=2, padx=(10, 0))

    # 下载格式与输出
    settings.columnconfigure(1, weight=1)
    auto = ("自动选择画质与音轨", None)
    choices = [auto]

    def size_source_menu():
        # 展开的列表可覆盖两张卡片，显示编码、分辨率和格式 ID。
        extra = pair.winfo_rootx() + pair.winfo_width() - source.winfo_rootx() - source.winfo_width()
        ttk.Style(source).configure("Source.TCombobox", postoffset=(0, 0, max(0, extra), 0))

    source = ttk.Combobox(settings, state="readonly", width=20, values=[auto[0]],
                          style="Source.TCombobox", postcommand=size_source_menu)
    source.current(0)
    ttk.Label(settings, text="视频源", width=6).grid(row=0, column=0, sticky="w")
    source.grid(row=0, column=1, sticky="ew")
    inspect = ttk.Button(settings, text="解析格式", width=10)
    inspect.grid(row=0, column=2, padx=(8, 0))
    local = ttk.Button(settings, text="本地转码", width=10)
    local.grid(row=3, column=2, sticky="e", pady=(8, 0))

    def option_row(row, fields):
        frame = ttk.Frame(settings)
        frame.grid(row=row, column=0, columnspan=3, sticky="ew", pady=(7, 0))
        controls = []
        for col, (title, values, width) in enumerate(fields):
            gap = (8 if col else 0, 0)
            frame.columnconfigure(col, weight=1)
            ttk.Label(frame, text=title).grid(row=0, column=col, sticky="w", padx=gap, pady=(0, 3))
            box = ttk.Combobox(frame, values=values, state="readonly", width=width)
            box.grid(row=1, column=col, sticky="ew", padx=gap)
            if values:
                box.current(0)
            controls.append(box)
        return controls

    video, audio, bitrate = option_row(1, [
        ("视频编码", list(VIDEO_CODECS.values()), 8),
        ("音频编码", list(AUDIO_CODECS.values()), 8),
        ("音频码率 (kbps)", ["自动", *BITRATES[1:]], 8)])
    engine, quality, speed = option_row(2, [
        ("编码器", [], 15), ("画质值", list(range(14, 33)), 4),
        ("速度", ["很快", "快速", "均衡", "慢速"], 6)])
    quality.set("18")
    speed.current(1)
    engine_keys = ()
    detected = {}
    scan = None
    preferred = config.get("video_engines")
    if not isinstance(preferred, dict):
        preferred = {}

    def video_key():
        return tuple(VIDEO_CODECS)[video.current()]

    def audio_key():
        return tuple(AUDIO_CODECS)[audio.current()]

    def get_profile():
        codec = video_key()
        if codec == "copy":
            engines = ()
        else:
            selected = engine_keys[engine.current()]
            engines = (detected.get(codec) or encoder_candidates(codec)) if selected == "auto" else (selected,)
        return Profile(video=codec, audio=audio_key(), bitrate=BITRATES[bitrate.current()],
                       engines=engines, quality=int(quality.get()), speed=speed.current())

    def remember_engine(event):
        preferred[video_key()] = engine_keys[engine.current()]
        save_config(load_config(), video_engines=preferred)

    locked = []

    def sync_actions():
        btn.configure(state="disabled" if busy else "normal")
        if not busy:
            for widget in locked:
                widget.state(["!disabled"])
            locked.clear()
            return
        if scan is not None:
            scan.set()
        pending = [frame_mode, frame_time, frame_date, settings, frame_path]
        while pending:
            widget = pending.pop()
            pending.extend(widget.winfo_children())
            if isinstance(widget, (ttk.Button, ttk.Entry, ttk.Checkbutton, ttk.Radiobutton)):
                if widget.instate(["!disabled"]):
                    widget.state(["disabled"])
                    locked.append(widget)

    def refresh_output(event=None):
        nonlocal engine_keys
        codec = video_key()
        copy = codec == "copy"
        for box in (quality, speed):
            box.configure(state="disabled" if copy else "readonly")
        choice = preferred.get(codec, "auto")
        saved = (choice,) if choice in encoder_candidates(codec) else ()
        engine_keys = () if copy else engine_choices(detected.get(codec, saved))
        engine.configure(values=[ENGINES[key] for key in engine_keys])
        if copy:
            engine.configure(state="disabled")
            engine.set("无需编码")
        else:
            engine.configure(state="readonly")
            engine.current(engine_keys.index(choice) if choice in engine_keys else 0)

    def detect_engines():
        nonlocal scan
        if scan is not None:
            scan.set()
        scan = cancelled = threading.Event()
        codec = video_key()

        def receive(found, error):
            if cancelled.is_set():
                return
            if error:
                append_log(error)
                return
            detected[codec] = found
            if codec != video_key():
                return
            if engine_keys == engine_choices(found):
                return
            previous = engine_keys
            refresh_output()
            # Tk snapshots the values when posting the list. Refresh only a still-open popup.
            call = engine.tk.call
            popup = call("ttk::combobox::PopdownWindow", engine)
            if call("winfo", "ismapped", popup):
                listing = f"{popup}.f.l"
                rows = call(listing, "curselection")
                highlighted = previous[int(rows[0])] if rows else None
                call("ttk::combobox::ConfigureListbox", engine)
                if highlighted is not None:
                    call(listing, "selection", "clear", 0, "end")
                    if highlighted in engine_keys:
                        index = engine_keys.index(highlighted)
                        call(listing, "selection", "set", index)
                        call(listing, "activate", index)
                        call(listing, "see", index)
                engine.after_idle(call, "ttk::combobox::PlacePopdown", engine, popup)

        def detect():
            try:
                found = available_engines(codec, cancelled)
            except OSError as exc:
                parent.after(0, receive, (), str(exc))
            else:
                parent.after(0, receive, found, "")

        threading.Thread(target=detect, daemon=True).start()

    def refresh_bitrate(event):
        enabled = audio_key() in LOSSY_AUDIO
        if not enabled:
            bitrate.current(0)
        bitrate.configure(state="readonly" if enabled else "disabled")

    engine.configure(postcommand=detect_engines)
    engine.bind("<<ComboboxSelected>>", remember_engine)
    video.bind("<<ComboboxSelected>>", refresh_output)
    audio.bind("<<ComboboxSelected>>", refresh_bitrate)

    #运行日志
    frame_log, append_log = log_panel(parent, 4)
    # 运行日志卡片内，标题下方、日志正文上方。
    monitor = ttk.Frame(frame_log.master)
    monitor.pack(before=frame_log, fill="x", pady=(0, 8))
    bar = ttk.Progressbar(monitor, maximum=100)
    bar.pack(fill="x")
    status = ttk.Label(monitor, text="等待任务开始", foreground=LINK, wraplength=595)
    status.pack(anchor="w", pady=(3, 0))
    timer = ttk.Label(monitor, foreground=MUTED)
    timer.pack(anchor="w")
    started = last_change = 0
    last_position = tick_id = None
    busy = False

    def progress(text, percent=None, position=None):
        nonlocal last_change, last_position
        if position != last_position:
            last_change = time.monotonic()
            last_position = position
        status.configure(text=text)
        if percent is None:
            if str(bar["mode"]) != "indeterminate":
                bar.configure(mode="indeterminate")
                bar.start()
        else:
            bar.stop()
            bar.configure(mode="determinate", value=min(100, percent))

    def tick():
        nonlocal tick_id
        now = time.monotonic()
        warning = "   ⚠ 60 秒无进展，仍在等待 FFmpeg" if (
            last_position is not None and now - last_change >= 60) else ""
        timer.configure(text=f"已用时 {clock(now - started)}{warning}")
        tick_id = parent.after(1000, tick)

    def query_key():
        cookie = var_cookie_path.get().strip() if var_use_cookie.get() else None
        return var_url.get().strip(), cookie, var_mode.get()

    active_query = query_key()

    def reset_formats():
        choices[:] = [auto]
        source.configure(values=[auto[0]])
        source.current(0)
        single = var_mode.get() == "single"
        source.configure(state="readonly" if single else "disabled")
        inspect.configure(state="normal" if single and not busy else "disabled")

    def inputs_changed(*_):
        nonlocal active_query
        key = query_key()
        if key != active_query:
            active_query = key
            reset_formats()

    for var in (var_url, var_mode, var_cookie_path, var_use_cookie):
        var.trace_add("write", inputs_changed)

    def set_busy(active, text, percent=0):
        nonlocal busy, started
        busy = active
        btn.configure(text="处理中…" if active else "开始下载")
        sync_actions()
        progress(text, None if active else percent)
        if active:
            started = time.monotonic()
            tick()
        else:
            parent.after_cancel(tick_id)
            timer.configure(text=f"已用时 {clock(time.monotonic() - started)}")

    def query():
        key = query_key()
        if not key[0]:
            messagebox.showwarning("缺少参数", "请粘贴视频链接")
            return
        index = source.current()
        selected = choices[index][1] if index >= 0 else None
        set_busy(True, "正在解析可用格式")

        def finish(rows, error):
            if key != query_key():
                set_busy(False, "链接或 Cookie 已变更，请重新解析")
            elif error:
                append_log(error)
                set_busy(False, "解析失败，请查看日志")
            else:
                choices[:] = [auto, *rows]
                source.configure(values=[label for label, _ in choices])
                match = next((i for i, (_, value) in enumerate(choices) if value == selected), None)
                if index < 0 or match is None:
                    source.set("请重新选择视频源")
                    set_busy(False, "原视频源已不可用，请重新选择视频源。")
                else:
                    source.current(match)
                    set_busy(False, f"找到 {len(rows)} 个视频源，展开「视频源」选择。大小仅表示所列流。")

        def task():
            try:
                rows = list_formats(key[0], key[1], append_log)
                parent.after(0, finish, rows, "")
            except Exception as exc:
                parent.after(0, finish, [], str(exc) or "解析失败")

        threading.Thread(target=task, daemon=True).start()

    inspect.configure(command=query)

    def make_progress_hook():
        last_update = 0
        last_log_pct = 0

        def hook(d):
            nonlocal last_update, last_log_pct
            if d["status"] == "downloading":
                now = time.monotonic()
                if now - last_update < 0.2:
                    return
                last_update = now
                info = d.get("info_dict") or {}
                stream = "音频" if info.get("vcodec") == "none" else "视频"
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                pct = 100 * (d.get("downloaded_bytes") or 0) / total if total else None
                rate = (d.get("speed") or 0) / 1048576
                label = f"{pct:.1f}%" if pct is not None else ""
                text = f"下载{stream}  {label}   {rate:.2f} MiB/s   剩余 {clock(d.get('eta'))}"
                parent.after(0, progress, text, pct)
                # 每隔 10% 在日志中输出一次进度
                if pct is not None and pct - last_log_pct >= 10:
                    last_log_pct = pct
                    append_log(text)
            elif d["status"] == "finished":
                last_update = last_log_pct = 0
                append_log(f"文件下载完成，大小 {d.get('_total_bytes_str', '未知')}")
                parent.after(0, progress, "下载流完成，等待后续处理")
            elif d["status"] in ("processing", "stage"):
                parent.after(0, progress, d["text"], d.get("percent"), d.get("position"))
        return hook

    def convert_local():
        profile = get_profile()
        if profile.original:
            messagebox.showinfo("本地转码", "视频和音频均保持原始，无需处理。")
            return
        filename = filedialog.askopenfilename(title="选择已下载的源文件（保留原件）")
        if not filename:
            return
        ext = profile.suggested_extension() or os.path.splitext(filename)[1] or ".mp4"
        dest = filedialog.asksaveasfilename(title="另存为（实际扩展名按音视频编码确定）", defaultextension=ext,
                                           initialdir=os.path.dirname(filename),
                                           filetypes=[("视频文件", "*" + ext)])
        if not dest:
            return
        set_busy(True, "准备处理本地视频")

        def task():
            try:
                path = save_media(filename, os.path.splitext(dest)[0], profile, append_log, make_progress_hook())
                parent.after(0, on_done_single, True, path)
            except Exception as exc:
                append_log(f"处理失败，已保留原件。{exc}")
                parent.after(0, on_done_single, False, "")

        threading.Thread(target=task, daemon=True).start()

    local.configure(command=convert_local)

    def start():
        url         = var_url.get().strip()
        save_dir    = var_save_dir.get().strip()
        cookie_path = var_cookie_path.get().strip() if var_use_cookie.get() else None
        if var_use_cookie.get():
            config[cookie_key(var_cookie_site.get())] = cookie_path or ""
            config["cookie_site"] = var_cookie_site.get()
            config["use_cookie"] = True
            save_config(config)
        try:
            t_start = hms_str(var_t_start)
            t_end = hms_str(var_t_end)
        except ValueError:
            messagebox.showwarning("截取片段", "小时请输入 0–99 的整数，分钟和秒请输入 0–59 的整数。")
            return
        if t_start and t_end and t_end <= t_start:
            messagebox.showwarning("截取片段", "结束时间必须晚于开始时间。")
            return

        if not url:
            messagebox.showwarning("缺少参数", "请粘贴视频或频道 URL！")
            return
        if not save_dir:
            messagebox.showwarning("缺少参数", "请选择保存位置！")
            return
        single = var_mode.get() == "single"
        if single and source.current() < 0:
            messagebox.showwarning("视频源", "请重新选择视频源。")
            return
        if not single and not os.path.isdir(save_dir) and os.path.splitext(save_dir)[1]:
            save_dir = os.path.dirname(os.path.abspath(save_dir)) or "."
        options = dict(output_dir=save_dir, time_start=t_start, time_end=t_end,
                       cookie_path=cookie_path, log=append_log, profile=get_profile(),
                       selection=choices[source.current()][1] if single else None)
        if single:
            set_busy(True, "正在准备下载")

            def task():
                result = download_video(url, progress_hook=make_progress_hook(), **options)
                parent.after(0, on_done_single, *result)

        else:  # channel
            d_start_str = var_d_start.get().strip()
            d_end_str   = var_d_end.get().strip()

            if not d_start_str:
                messagebox.showwarning("缺少参数", "批量模式请填写开始日期！")
                return

            try:
                start_date = datetime.strptime(d_start_str, "%Y-%m-%d")
            except ValueError:
                messagebox.showerror("日期格式错误", "开始日期格式应为 YYYY-MM-DD")
                return

            try:
                end_date = datetime.strptime(d_end_str, "%Y-%m-%d") if d_end_str else None
            except ValueError:
                messagebox.showerror("日期格式错误", "结束日期格式应为 YYYY-MM-DD")
                return

            set_busy(True, "正在获取频道列表")

            def task():
                append_log(f"▶ 开始抓取频道: {url}")
                try:
                    videos = get_channel_videos(url, start_date, end_date, cookie_path=cookie_path, log=append_log)
                except Exception as exc:
                    append_log(str(exc))
                    parent.after(0, set_busy, False, "频道查询失败")
                    return

                if not videos:
                    append_log("未找到符合条件的视频。")
                    parent.after(0, set_busy, False, "没有可下载的视频")
                    return

                append_log(f"共找到 {len(videos)} 个视频，开始依次下载…")
                ok = 0
                for i, v in enumerate(videos, 1):
                    append_log(f"\n[{i}/{len(videos)}] {v['title']}")
                    success, _ = download_video(v["url"], progress_hook=make_progress_hook(), **options)
                    if success:
                        ok += 1

                append_log(f"\n✅ 全部完成：{ok}/{len(videos)} 个视频下载成功。")
                parent.after(0, on_done_channel, ok, len(videos), save_dir)

        threading.Thread(target=task, daemon=True).start()

    def on_done_single(success, out_path):
        set_busy(False, "处理完成" if success else "处理失败，请查看日志", 100 if success else 0)
        if success:
            if messagebox.askyesno("完成", f"处理完成！\n\n{out_path}\n\n是否打开所在文件夹？"):
                os.startfile(os.path.dirname(os.path.abspath(out_path)))
        else:
            messagebox.showerror("失败", "处理失败，请查看日志。")

    def on_done_channel(ok, total, save_dir):
        set_busy(False, f"批量任务结束，成功 {ok}/{total}", 100)
        if messagebox.askyesno("完成", f"批量处理完成！\n成功 {ok}/{total} 个\n\n是否打开保存目录？"):
            os.startfile(os.path.abspath(save_dir))

    btn.configure(command=start)
    frame_date.master.grid_remove()
    refresh_output()

def cookiesGain_gui(parent, btn):
    config = load_config()
    if "bili_cookie_path" not in config and "bilibili" in os.path.basename(config.get("yt_cookie_path", "")).lower():
        config["bili_cookie_path"] = config.get("yt_cookie_path", "")
        config["yt_cookie_path"] = ""
        config["cookie_site"] = "bilibili"
        save_config(config)

    def cookie_key(site):
        return "bili_cookie_path" if site == "bilibili" else "yt_cookie_path"

    def default_cookie_path(site):
        saved = config.get(cookie_key(site), "")
        if saved:
            return saved
        return "bilibili_cookies.txt" if site == "bilibili" else "youtube_cookies.txt"

    cookie_site = config.get("cookie_site", "youtube")
    if cookie_site not in ("youtube", "bilibili"):
        cookie_site = "youtube"

    var_site = tk.StringVar(value=cookie_site)
    var_output = tk.StringVar(value=default_cookie_path(cookie_site))
    shown_site = [cookie_site]

    parent.columnconfigure(1, weight=1)

    ttk.Label(parent, text="站点", width=10, anchor="w").grid(row=0, column=0, sticky="e", padx=(0, 6))
    cmb_site = ttk.Combobox(
        parent, textvariable=var_site,
        values=["youtube", "bilibili"], width=12, state="readonly",
    )
    cmb_site.grid(row=0, column=1, sticky="w", pady=(0, 10))

    ttk.Label(parent, text="输出路径", width=10, anchor="w").grid(row=1, column=0, sticky="e", padx=(0, 6))
    ttk.Entry(parent, textvariable=var_output, width=24).grid(row=1, column=1, columnspan=2, sticky="ew")

    def refresh_cookie_hint():
        if var_site.get() == "bilibili":
            lbl_hint.configure(text="将新开一个不走代理的 Edge 窗口，请在 60 秒内登录。Cookie 保存后窗口会立即关闭。")
        else:
            lbl_hint.configure(text="请在 60 秒内完成登录，Cookie 保存后窗口会立即关闭")

    def on_site(_event=None):
        new_site = var_site.get()
        if new_site not in ("youtube", "bilibili"):
            return
        old_site = shown_site[0]
        if new_site == old_site:
            refresh_cookie_hint()
            return
        config[cookie_key(old_site)] = var_output.get().strip()
        shown_site[0] = new_site
        config["cookie_site"] = new_site
        var_output.set(default_cookie_path(new_site))
        save_config(config)
        refresh_cookie_hint()

    def browse_output():
        path = filedialog.asksaveasfilename(
            title="保存 Cookie 文件", defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if path:
            var_output.set(path)
            site = var_site.get()
            config[cookie_key(site)] = path
            config["cookie_site"] = site
            save_config(config)

    cmb_site.bind("<<ComboboxSelected>>", on_site)
    ttk.Button(parent, text="浏览", width=7, command=browse_output).grid(row=1, column=3, padx=(6, 0))
    lbl_hint = ttk.Label(parent, text="", foreground=MUTED, wraplength=330, justify="left")
    parent.rowconfigure(2, minsize=54)
    lbl_hint.grid(row=2, column=0, columnspan=4, sticky="nw", pady=(10, 0))
    refresh_cookie_hint()


    def start():
        out = var_output.get().strip()
        if not out:
            messagebox.showwarning("缺少参数", "请填写输出路径！")
            return
        site = var_site.get()
        config[cookie_key(site)] = out
        config["cookie_site"] = site
        save_config(config)
        btn.configure(state="disabled", text="处理中…")

        def task():
            try:
                if site == "bilibili":
                    out_path = get_bilibili_cookies(out)
                else:
                    out_path = get_youtube_cookies(out)
            except Exception as e:
                parent.after(0, on_fail, str(e))
                return
            parent.after(0, on_done, out_path)

        def on_done(out_path):
            btn.configure(state="normal", text="获取 Cookie")
            if messagebox.askyesno("完成", f"Cookie 已保存！\n\n{out_path}\n\n是否打开所在文件夹？"):
                os.startfile(os.path.dirname(os.path.abspath(out_path)))

        def on_fail(message):
            btn.configure(state="normal", text="获取 Cookie")
            messagebox.showerror("失败", message)

        threading.Thread(target=task, daemon=True).start()

    btn.configure(command=start)

def whisper_gui(parent, btn_run):
    config = load_config()

    parent.columnconfigure(0, weight=1)

    #模型选择
    model_select = panel(parent, "Whisper 模型", 0)
    model_select.columnconfigure(1, weight=1)

    var_model_path = tk.StringVar(value=config.get("whisper_model", ""))

    def browse_model():
        path = filedialog.askdirectory(title="选择模型")
        if path:
            var_model_path.set(path)
            config["whisper_model"] = path
            save_config(config)

    file_row(model_select, 0, "模型地址", var_model_path, browse_model)
    ttk.Label(model_select, text="选择包含 model.bin 的文件夹",
              foreground=MUTED).grid(row=1, column=1, sticky="w", pady=(0,4))
    ttk.Label(model_select, text="模型下载", width=10, anchor="w").grid(
        row=2, column=0, sticky="e", padx=(0, 6))
    link = tk.Label(model_select, text="faster-whisper 模型", bg="white", fg=LINK,
                    cursor="hand2", font=(FONT, 9, "underline"))
    link.grid(row=2, column=1, sticky="w")
    link.bind("<Button-1>", lambda e: webbrowser.open("https://huggingface.co/Systran"))

    #输入文件
    frame_input = panel(parent, "输入文件", 1)
    frame_input.columnconfigure(1, weight=1)

    var_audio_path = tk.StringVar()
    var_output = tk.StringVar()

    def browse_audio():
        path = filedialog.askopenfilename(
            title="选择音频/视频文件",
            filetypes=[
                ("音频/视频文件", "*.mp3 *.wav *.m4a *.flac *.ogg *.mp4 *.mkv *.mov *.avi"),
                ("所有文件", "*.*")
            ]
        )
        if path:
            var_audio_path.set(path)
            if not var_output.get():
                var_output.set(os.path.splitext(os.path.abspath(path))[0] + ".srt")

    def browse_output():
        path = filedialog.asksaveasfilename(
            title="保存字幕文件", defaultextension=".srt",
            filetypes=[("SRT 字幕", "*.srt"), ("所有文件", "*.*")])
        if path:
            var_output.set(path)

    file_row(frame_input, 0, "音频/视频", var_audio_path, browse_audio)
    file_row(frame_input, 1, "输出路径",  var_output, browse_output)

    #转录参数
    frame_param = panel(parent, "转录参数", 2)


    ttk.Label(frame_param, text="引擎:").grid(row=0, column=0, sticky="e", padx=(0, 4))
    var_engine = tk.StringVar(value=config.get("whisper_engine", "auto"))
    ttk.Combobox(
        frame_param, textvariable=var_engine,
        values=["cpu", "cuda", "auto"],
        width=6, state="readonly"
    ).grid(row=0, column=1, sticky="w", padx=(0, 20))

    ttk.Label(frame_param, text="线程数:").grid(row=0, column=2, sticky="e", padx=(0, 4))
    var_threads = tk.IntVar(value=config.get("whisper_threads", 4))
    ttk.Spinbox(frame_param, from_=1, to=32, textvariable=var_threads, width=5).grid(
        row=0, column=3, sticky="w", padx=(0, 20))

    ttk.Label(frame_param, text="并发数:").grid(row=0, column=4, sticky="e", padx=(0, 4))
    var_workers = tk.IntVar(value=config.get("whisper_workers", 1))
    ttk.Spinbox(frame_param, from_=1, to=16, textvariable=var_workers, width=5).grid(
        row=0, column=5, sticky="w")


    ttk.Label(frame_param, text="音频语言:").grid(row=1, column=0, sticky="e", padx=(0, 4), pady=(8, 0))
    var_language = tk.StringVar(value=config.get("whisper_language", "auto"))
    ttk.Combobox(
        frame_param, textvariable=var_language,
        values=["auto", "ja", "zh", "en"],
        width=8, state="readonly"
    ).grid(row=1, column=1, sticky="w", padx=(0, 20), pady=(8, 0))

    ttk.Label(frame_param, text="计算精度:").grid(row=1, column=2, sticky="e", padx=(0, 4))
    var_compute_type = tk.StringVar(value=config.get("whisper_compute_type", "float16"))
    ttk.Combobox(
        frame_param, textvariable=var_compute_type,
        values=["int8", "int8_float16", "int8_bfloat16","int16",
                "float16","float32","bfloat16"],
        width=10, state="readonly"
    ).grid(row=1, column=3, sticky="w", padx=(0, 20))

    var_vad = tk.BooleanVar(value=config.get("whisper_vad", True))
    ttk.Checkbutton(frame_param, text="启用语音活动检测 (VAD)，跳过静音片段",
                    variable=var_vad).grid(
        row=2, column=0, columnspan=6, sticky="w", pady=(8, 0))
    #运行日志
    _, append_log = log_panel(parent, 3)


    def save_whisper_config():
        config["whisper_engine"]       = var_engine.get()
        config["whisper_threads"]      = var_threads.get()
        config["whisper_workers"]      = var_workers.get()
        config["whisper_language"]     = var_language.get()
        config["whisper_vad"]          = var_vad.get()
        config["whisper_compute_type"] =var_compute_type.get()
        save_config(config)

    def start():
        model_path = var_model_path.get().strip()
        audio_path = var_audio_path.get().strip()
        output_file = var_output.get().strip()

        if not model_path:
            messagebox.showwarning("缺少参数", "请选择 Whisper 模型路径")
            return
        if not audio_path:
            messagebox.showwarning("缺少参数", "请选择音频/视频文件")
            return
        if not output_file:
            messagebox.showwarning("缺少参数", "请填写输出路径")
            return
        if not os.path.isfile(audio_path):
            messagebox.showerror("文件不存在", f"找不到音频文件：\n{audio_path}")
            return

        save_whisper_config()
        btn_run.configure(state="disabled", text="转录中…")

        engine   = var_engine.get()
        compute_type = var_compute_type.get()
        threads  = var_threads.get()
        workers  = var_workers.get()
        language = var_language.get() if var_language.get() != "auto" else None
        vad      = var_vad.get()

        def task():
            try:
                success, out, msg =whisper_trans(
                    model_path   = model_path,
                    audio_path   = audio_path,
                    output_file  = output_file,
                    engine       = engine,
                    compute_type = compute_type,
                    threads      = threads,
                    workers      = workers,
                    language     = language,
                    vad          = vad,
                    log_callback = append_log
                )
                if not success:
                    append_log(f"❌ 错误: {msg}")
                parent.after(0, on_done, success, out)
            except Exception as e:
                append_log(f"❌ 异常: {e}")
                parent.after(0, on_done, False, output_file)

        threading.Thread(target=task, daemon=True).start()

    def on_done(success, out_path):
        btn_run.configure(state="normal", text="开始转录")
        if success:
            if messagebox.askyesno("完成", f"转录完成！\n\n{out_path}\n\n是否打开所在文件夹？"):
                os.startfile(os.path.dirname(os.path.abspath(out_path)))
        else:
            messagebox.showerror("失败", "转录过程中发生错误，请查看日志。")

    btn_run.configure(command=start)


def toolbox_gui(parent, _button):
    tool_grid(parent, [
        ("提取字幕文本", "从 ASS 或 SSA 字幕导出纯文本。", "开始提取", assExtract_gui),
        ("字幕断句", "重新整理 YouTube 字幕文本中的断行。", "开始转换", txtTransform_gui),
        ("提取时间戳", "从 ASS 字幕提取时间点，支持复制结果。", "开始提取", timestamps_gui),
        ("获取 Cookie", "登录所选站点后保存文件，请妥善保管。", "获取 Cookie", cookiesGain_gui),
    ])


def create_window():
    root = tk.Tk()
    root.title("ClipBox · 视频与字幕工具")
    icon_path = os.path.join(get_resource_dir(), "icon.ico")
    if os.path.exists(icon_path):
        root.iconbitmap(icon_path)
    app = Workspace(root, os.path.join(get_resource_dir(), "clipbox-logo.png"))
    app.add("视频工具", "\ue8b3", "字幕烧录", "将 ASS、SSA 或 SRT 字幕嵌入视频画面。",
            "开始烧录", addSubtitle_gui)
    app.add(None, "\ue896", "视频下载", "支持 YouTube 和哔哩哔哩。起止时间全为 0 时下载完整视频。",
            "开始下载", ytDownload_gui)
    app.add(None, "\ue720", "语音转录", "使用本地 Whisper 模型将音频或视频转为 SRT 字幕。",
            "开始转录", whisper_gui)
    app.add("更多工具", "\ue80a", "工具箱", "提取字幕、整理文本或获取下载所需的 Cookie。",
            None, toolbox_gui)
    app.fit_window()
    app.show(0)
    root.deiconify()
    return app


def gui():
    create_window().root.mainloop()
