"""Shared Windows desktop layout and Tk theme for ClipBox."""
import tkinter as tk
from tkinter import font, ttk

FONT = "微软雅黑"
INK = "#291F34"
MUTED = "#6F6079"
ROSE = "#CD498F"
VIOLET = "#BF69F4"
LINK = "#8A3371"
OUTPUT_BG = "#FAF8FC"
OUTPUT_FG = "#51425E"
BG = "#F7F4FA"
NAV = "#21182D"
NAV_WIDTH = 202
MAIN_PAD_X = (30, 18)
MAIN_PAD_Y = (24, 6)
SCREEN_MARGIN = (50, 90)


def install_theme(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    field = "#FEFCFF"
    field_hover = "#F8F0FC"
    field_focus = "#F4EAF9"
    edge = "#E4DAEC"
    edge_hover = "#D5C4E4"
    edge_focus = VIOLET
    list_select = "#EFE0F8"

    def clear_combo_highlight(event):
        """Readonly boxes highlight their whole label while focused. Drop that flash."""
        widget = event.widget
        if not widget.instate(["readonly"]):
            return

        def settle():
            if widget.winfo_exists():
                widget.selection_clear()
                widget.icursor("end")

        widget.after_idle(settle)

    def release_combo(event):
        """Leave the box once a value is chosen so the focus chrome does not stick."""
        widget = event.widget
        if not widget.instate(["readonly"]):
            return

        def settle():
            if not widget.winfo_exists():
                return
            widget.selection_clear()
            widget.icursor("end")
            if widget.focus_get() is widget:
                widget.winfo_toplevel().focus_set()

        widget.after_idle(settle)

    root.bind_class("TCombobox", "<<ComboboxSelected>>", release_combo, add="+")
    root.bind_class("TCombobox", "<FocusIn>", clear_combo_highlight, add="+")
    root.bind_class("TCombobox", "<FocusOut>", clear_combo_highlight, add="+")
    root.option_add("*TCombobox.Font", (FONT, 10))
    root.option_add("*TSpinbox.Font", (FONT, 10))
    root.option_add("*TEntry.Font", (FONT, 10))
    root.option_add("*TCombobox*Listbox.Font", (FONT, 10))
    root.option_add("*TCombobox*Listbox.background", field)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", list_select)
    root.option_add("*TCombobox*Listbox.selectForeground", INK)
    root.option_add("*TCombobox*Listbox.activeBackground", list_select)
    root.option_add("*TCombobox*Listbox.activeForeground", INK)
    root.option_add("*TCombobox*Listbox.relief", "flat")
    root.option_add("*TCombobox*Listbox.highlightThickness", 0)
    root.option_add("*TCombobox*Listbox.borderWidth", 0)
    root.option_add("*TCombobox*Listbox.activestyle", "none")
    root.option_add("*TButton.Cursor", "hand2")
    root.option_add("*TCombobox.Cursor", "hand2")
    for name in ("TkDefaultFont", "TkTextFont", "TkFixedFont", "TkMenuFont",
                 "TkHeadingFont", "TkCaptionFont", "TkSmallCaptionFont",
                 "TkIconFont", "TkTooltipFont"):
        font.nametofont(name).configure(family=FONT, weight="normal")
    style.configure(".", background="white", foreground=INK, font=(FONT, 10),
                    bordercolor=edge, focuscolor=VIOLET, arrowsize=13)
    style.map("TEntry", selectbackground=[("focus", LINK)], selectforeground=[("focus", "white")])
    style.configure("Page.TFrame", background=BG)
    style.configure("Title.TLabel", background=BG, font=(FONT, 19, "bold"))
    style.configure("Intro.TLabel", background=BG, foreground=MUTED)
    style.configure("Section.TLabel", font=(FONT, 11, "bold"))
    style.configure("Vertical.TScrollbar", troughcolor=BG, background="#D8CBE2",
                    arrowcolor=MUTED, borderwidth=0, arrowsize=11, relief="flat")
    style.configure("Horizontal.TProgressbar", background=VIOLET, lightcolor=VIOLET,
                    darkcolor=VIOLET, bordercolor=VIOLET)
    for name in ("TCheckbutton", "TRadiobutton"):
        style.map(name, background=[("active", "white")],
                  indicatorbackground=[("selected", VIOLET), ("!selected", "white")])
    for name in ("TEntry", "TSpinbox"):
        style.configure(name, padding=(7, 6), fieldbackground=field,
                        lightcolor="white", darkcolor="white", arrowcolor=MUTED)
        style.map(name, bordercolor=[("focus", VIOLET)],
                  fieldbackground=[("disabled", BG), ("readonly", field)],
                  background=[("readonly", "white"), ("active", "#F6EAFB")])

    # Tk repeats the centre pixels. Keep a wide centre to limit GDI drawing calls.
    root.tiles = []

    def tile(fill, edge, radius):
        size = radius * 2 + 66
        image = tk.PhotoImage(master=root, width=size, height=size)
        for y in range(size):
            dy = max(0, radius - min(y, size - y - 1))
            inset = radius - round((radius**2 - dy**2)**0.5)
            image.put(edge, to=(inset, y, size - inset, y + 1))
            if 0 < y < size - 1:
                inner = radius - round(((radius-1)**2 - dy**2)**0.5)
                image.put(fill, to=(inner, y, size - inner, y + 1))
        root.tiles.append(image)
        return image

    # Rounded select boxes: clam's readonly+focus uses white text on a dark field,
    # which becomes invisible once the field stays light. Keep ink text always.
    # border matches the corner radius; height/width keep the box at the old 33px.
    style.element_create(
        "Rounded.Combobox.field", "image",
        tile(field, edge, 6),
        ("disabled", tile(BG, "#E8E2ED", 6)),
        ("pressed", tile(field_focus, edge_focus, 6)),
        ("focus", tile(field_focus, edge_focus, 6)),
        ("active", tile(field_hover, edge_hover, 6)),
        ("readonly", tile(field, edge, 6)),
        border=6, width=18, height=18, sticky="ewns")
    style.layout("TCombobox", [
        ("Rounded.Combobox.field", {"sticky": "nswe", "children": [
            ("Combobox.downarrow", {"side": "right", "sticky": "ns"}),
            ("Combobox.padding", {"expand": "1", "sticky": "nswe", "children": [
                ("Combobox.textarea", {"sticky": "nswe"})]})]})])
    style.configure("TCombobox", padding=(7, 1), foreground=INK, arrowcolor=MUTED,
                    fieldbackground=field, background=field, lightcolor=field,
                    darkcolor=field, bordercolor=edge, insertwidth=0,
                    selectbackground=field, selectforeground=INK)
    style.map("TCombobox",
              # clam turns readonly+focus text white; keep the normal ink color instead.
              foreground=[("disabled", MUTED)],
              arrowcolor=[("disabled", "#C4B8CE"), ("pressed", VIOLET),
                          ("active", LINK), ("focus", LINK)],
              fieldbackground=[("disabled", BG), ("readonly", field),
                               ("focus", field_focus), ("active", field_hover)],
              selectbackground=[("disabled", BG)],
              selectforeground=[("disabled", MUTED)],
              background=[("disabled", BG), ("readonly", field),
                          ("pressed", field_focus), ("active", field_hover)])
    style.layout("Source.TCombobox", style.layout("TCombobox"))
    style.configure("Source.TCombobox", padding=(7, 1), foreground=INK,
                    selectbackground=field, selectforeground=INK)
    style.map("Source.TCombobox",
              foreground=[("disabled", MUTED)],
              arrowcolor=[("disabled", "#C4B8CE"), ("pressed", VIOLET),
                          ("active", LINK), ("focus", LINK)],
              selectbackground=[("disabled", BG)],
              selectforeground=[("disabled", MUTED)])
    def cookie_indicator(selected):
        image = tk.PhotoImage(master=root, width=20, height=14)
        image.put(VIOLET, to=(0, 0, 14, 14))
        if not selected:
            image.put("white", to=(1, 1, 13, 13))
        root.tiles.append(image)
        return image

    style.element_create("Cookie.indicator", "image", cookie_indicator(False),
                         ("selected", cookie_indicator(True)))
    style.layout("Cookie.TCheckbutton", [
        ("Checkbutton.padding", {"sticky": "nsew", "children": [
            ("Cookie.indicator", {"side": "left", "sticky": "w"}),
            ("Checkbutton.focus", {"side": "left", "children": [
                ("Checkbutton.label", {"sticky": "nswe"})]})]})])

    style.element_create("Panel", "image", tile("white", "#E9DFEE", 11), border=12, width=26, height=26)
    style.configure("Panel.TFrame", background=BG)
    style.layout("Panel.TFrame", [("Panel", {"sticky": "nsew"})])
    for name, normal, hover, pressed, disabled, fg, padding in (
        ("TButton", "#F3E8FB", "#EAD5F8", "#DDBAF3", BG, "#69338B", (4, 0)),
        ("Primary.TButton", ROSE, "#B8347B", "#982765", "#96748B", "white", (16, 4)),
    ):
        style.element_create(name + ".surface", "image", tile(normal, normal, 7),
                             ("disabled", tile(disabled, disabled, 7)),
                             ("pressed", tile(pressed, pressed, 7)),
                             ("active", tile(hover, hover, 7)),
                             ("focus", tile(normal, VIOLET, 7)), border=8, width=18, height=18)
        style.layout(name, [(name + ".surface", {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [
                ("Button.label", {"sticky": "nsew"})]})]})])
        style.configure(name, background=BG if name.startswith("Primary") else "white",
                        padding=padding, foreground=fg, anchor="center",
                        font=(FONT, 12) if name.startswith("Primary") else (FONT, 10))
        style.map(name, foreground=[("disabled", "white" if fg == "white" else MUTED)])
    style.configure("Tool.Primary.TButton", background="white", font=(FONT, 10),
                    padding=(7, 1))


def panel(parent, title, row, *, expand=False):
    box = ttk.Frame(parent, style="Panel.TFrame", padding=(18, 12, 18, 14))
    box.grid(row=row, column=0, sticky="nsew", pady=(0, 12))
    ttk.Label(box, text=title, style="Section.TLabel").pack(anchor="w", pady=(0, 7))
    body = ttk.Frame(box)
    body.pack(fill="both", expand=True)
    if expand:
        parent.rowconfigure(row, weight=1)
    return body


def file_row(parent, row, label, var, browse):
    parent.columnconfigure(1, weight=1)
    ttk.Label(parent, text=label, width=10).grid(row=row, column=0, sticky="w")
    ttk.Entry(parent, textvariable=var, width=24).grid(row=row, column=1, sticky="ew", pady=4)
    ttk.Button(parent, text="浏览", command=browse, width=7).grid(
        row=row, column=2, padx=(10, 0))


def log_panel(parent, row):
    body = panel(parent, "运行日志", row, expand=True)
    body.columnconfigure(0, weight=1)
    body.rowconfigure(0, weight=1)
    output = tk.Text(body, width=1, height=5, wrap="word", bg=OUTPUT_BG, fg=OUTPUT_FG,
                     relief="flat", padx=12, pady=9, spacing3=3,
                     font=(FONT, 8), state="disabled")
    scroll = ttk.Scrollbar(body, command=output.yview)
    output.configure(yscrollcommand=scroll.set)
    output.grid(row=0, column=0, sticky="nsew")
    scroll.grid(row=0, column=1, sticky="ns")
    hint = ttk.Label(output, text="等待任务开始", background=OUTPUT_BG, foreground=MUTED)
    hint.place(relx=.5, rely=.5, anchor="center")

    def append(msg):
        hint.place_forget()
        output.configure(state="normal")
        output.insert("end", msg + "\n")
        output.see("end")
        output.configure(state="disabled")

    return body, lambda msg: parent.after(0, append, msg)


def tool_grid(parent, tools):
    """Keep each form alive while the toolbox switches between one and two columns."""
    cards = []
    for title, description, action, build in tools:
        card = ttk.Frame(parent, style="Panel.TFrame", padding=(16, 15))
        cards.append(card)
        header = ttk.Frame(card)
        header.pack(fill="x")
        button = ttk.Button(header, text=action, style="Tool.Primary.TButton")
        button.pack(side="right")
        ttk.Label(header, text=title, style="Section.TLabel").pack(side="left")
        ttk.Label(card, text=description, foreground=MUTED).pack(anchor="w", pady=(6, 12))
        form = ttk.Frame(card)
        form.pack(fill="both", expand=True)
        build(form, button)

    columns = 0

    def arrange(count):
        nonlocal columns
        if count == columns:
            return
        columns = count
        parent.columnconfigure(0, weight=1, uniform="tools")
        parent.columnconfigure(1, weight=count-1, uniform="tools" if count == 2 else "")
        for row in range(len(cards)):
            paired = count == 2 and row < (len(cards) + 1) // 2
            parent.rowconfigure(row, weight=int(paired), uniform="tools" if paired else "")
        for i, card in enumerate(cards):
            row, col = divmod(i, count)
            gap = (0, 6) if col == 0 else (6, 0)
            card.grid(row=row, column=col, sticky="nsew", pady=(0, 12),
                      padx=gap if count == 2 else 0)
        parent.event_generate("<<ContentChanged>>", when="tail")

    # 先测量工具箱双列布局。保留原有双列宽度，内容较短时允许更窄。
    arrange(2)
    parent.update_idletasks()
    two_columns = min(810, parent.winfo_reqwidth())
    available = parent.winfo_screenwidth() - SCREEN_MARGIN[0] - NAV_WIDTH - sum(MAIN_PAD_X)
    if available < two_columns:
        arrange(1)
    parent.bind("<Configure>", lambda event: arrange(2 if event.width >= two_columns else 1))


class Workspace:
    def __init__(self, root, logo_path):
        self.root = root
        root.withdraw()
        install_theme(root)
        root.configure(bg=BG)
        self.pages = []
        self.active = None
        self.nav = tk.Frame(root, bg=NAV, width=NAV_WIDTH)
        self.nav.pack(side="left", fill="y")
        self.nav.pack_propagate(False)
        brand = tk.Frame(self.nav, bg=NAV)
        brand.pack(anchor="w", padx=16, pady=(16, 10))
        self.brand_font = font.Font(root=root, family=FONT, size=17, weight="bold")
        size = self.brand_font.metrics("linespace")
        logo = tk.PhotoImage(master=root, file=logo_path)
        self.logo = logo.subsample(max(1, round(logo.height() / size)))
        self.logo.configure(width=size, height=size)
        tk.Label(brand, image=self.logo, bg=NAV, borderwidth=0).pack(side="left", padx=(0, 8))
        tk.Label(brand, text="ClipBox", font=self.brand_font,
                 bg=NAV, fg="white").pack(side="left")
        self.main = ttk.Frame(root, style="Page.TFrame")
        self.main.pack(fill="both", expand=True, padx=MAIN_PAD_X, pady=MAIN_PAD_Y)
        root.bind("<MouseWheel>", self._wheel)

    def fit_window(self):
        """Apply the preferred client size once, constrained by the screen."""
        root = self.root
        limit_w = root.winfo_screenwidth() - SCREEN_MARGIN[0]
        limit_h = root.winfo_screenheight() - SCREEN_MARGIN[1]
        root.minsize(min(900, limit_w), min(540, limit_h))
        root.geometry(f"{min(1125, limit_w)}x{min(827, limit_h)}")

    def _wheel(self, event):
        if isinstance(event.widget, (tk.Text, ttk.Combobox, ttk.Spinbox)):
            return
        canvas = self.pages[self.active][2]
        if canvas.yview() != (0., 1.):
            canvas.yview_scroll(-int(event.delta / 3), "units")

    def add(self, group, icon, title, description, action, build):
        index = len(self.pages)
        if group:
            tk.Label(self.nav, text=group, font=(FONT, 9), fg="#B6A6C6",
                     bg=NAV).pack(anchor="w", padx=25, pady=(15, 8))
        nav = tk.Frame(self.nav, bg=NAV, takefocus=True, cursor="hand2",
                       highlightthickness=1, highlightbackground=NAV, highlightcolor=VIOLET)
        nav.pack(fill="x", padx=12, pady=2)
        tk.Label(nav, text=icon, font=("Segoe MDL2 Assets", 13), bg=NAV,
                 fg="#E1D6EB").pack(side="left", padx=(14, 12), pady=10)
        tk.Label(nav, text=title, font=(FONT, 11), bg=NAV,
                 fg="#E1D6EB").pack(side="left")
        for item in [nav, *nav.winfo_children()]:
            item.bind("<Button-1>", lambda e: self.show(index))
        nav.bind("<Return>", lambda e: self.show(index))
        nav.bind("<space>", lambda e: self.show(index))
        nav.bind("<Enter>", lambda e: self._paint(index, True))
        nav.bind("<Leave>", lambda e: self._paint(index))
        self.root.bind(f"<Control-Key-{index+1}>", lambda e: self.show(index))

        page = ttk.Frame(self.main, style="Page.TFrame")
        header = ttk.Frame(page, style="Page.TFrame")
        header.pack(fill="x", padx=(0, 12), pady=(0, 19))
        button = None
        if action:
            button = ttk.Button(header, text=action, style="Primary.TButton")
            button.pack(side="right")
        ttk.Label(header, text=title, style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text=description, style="Intro.TLabel").pack(anchor="w", pady=(4, 0))

        canvas = tk.Canvas(page, bg=BG, highlightthickness=0, yscrollincrement=1)
        bar = ttk.Scrollbar(page, command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)

        canvas.pack(side="left", fill="both", expand=True)
        body = ttk.Frame(canvas, style="Page.TFrame", padding=(0, 0, 12, 0))
        body.columnconfigure(0, weight=1)
        window = canvas.create_window(0, 0, window=body, anchor="nw")
        build(body, button)

        def resize(event):
            height = body.winfo_reqheight()
            visible = canvas.winfo_height()
            canvas.itemconfigure(window, width=canvas.winfo_width(), height=max(height, visible))
            canvas.configure(scrollregion=(0, 0, canvas.winfo_width(), max(height, visible)))
            if height > visible:
                bar.pack(side="right", fill="y")
            else:
                bar.pack_forget()
                canvas.yview_moveto(0)

        canvas.bind("<Configure>", resize)
        body.bind("<<ContentChanged>>", lambda e: body.after_idle(resize, e))
        self.pages.append((nav, page, canvas))

    def _paint(self, index, hover=False):
        nav = self.pages[index][0]
        selected = self.active == index
        bg = "#392447" if selected else "#30213F" if hover else NAV
        nav.configure(bg=bg, highlightbackground=bg)
        icon, label = nav.winfo_children()
        icon.configure(bg=bg, fg=VIOLET if selected else "#E1D6EB")
        label.configure(bg=bg, fg="#E5B6FF" if selected else "#E1D6EB")

    def show(self, index):
        if self.active == index:
            return
        old = self.active
        self.active = index
        if old is not None:
            self.pages[old][1].pack_forget()
            self._paint(old)
        self.pages[index][1].pack(fill="both", expand=True)
        self._paint(index)
