# -*- coding: utf-8 -*-
"""
文件命名悬浮窗 · 精简版
拖文件进来 → 自动加日期前缀（可手改）→ 选目标夹 → 移动 / 复制 / 仅命名；支持撤销。

保留：拖放（可多选）、自动加日期、快捷夹（可自定义）、目标夹下拉/浏览、
      移动/复制/仅命名、撤销上一次、置顶/拖动/隐藏面板/记忆位置、操作日志、Alt+V 全局显隐。
不做：读文件内容/OCR、小模型、词条库、五段规则。

日期规则：
  - 默认始终加在文件名前面：YYYYMMDD_原文件名
  - 文件名已经以 8 位日期开头（如 20260612_xxx）就不再重复加
  - 日期默认取「文件修改时间」的年月日；右键菜单可切换为「今天」
  - 主界面「日期 ✓」按钮可临时开关，右键菜单可把日期改放文件名后面
数据文件沿用 _数据\\config.json / undo_log.jsonl / 操作日志.csv（与原版通用）。
"""
import os, re, sys, csv, json, shutil, datetime, threading

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    BASE = TkinterDnD.Tk
except ImportError:
    print("缺少 tkinterdnd2：请用 Python312 运行  python -m pip install tkinterdnd2")
    sys.exit(1)

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter import font as tkfont

# ---------------- 路径与配置 ----------------
# 打包成 exe 后 __file__ 指向临时解压目录，配置/日志/撤销记录必须锚定在 exe 同级，
# 否则每次重启数据都丢；这样整个目录拷到别的电脑也能直接用（绿色版）。
APP_DIR   = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
             else os.path.dirname(os.path.abspath(__file__)))
DATA_DIR  = os.path.join(APP_DIR, "_数据")
CONF_PATH = os.path.join(DATA_DIR, "config.json")
UNDO_PATH = os.path.join(DATA_DIR, "undo_log.jsonl")
LOG_PATH  = os.path.join(DATA_DIR, "操作日志.csv")

# 无控制台 exe 里 stdout/stderr 可能是 None，兜住任何 print / 异常打印
if getattr(sys, "frozen", False):
    for _n in ("stdout", "stderr"):
        if getattr(sys, _n, None) is None:
            setattr(sys, _n, open(os.devnull, "w"))

TOP_DIR = r"D:\windy823\OneDrive\文档\案牍"

DEFAULT_FOLDERS = [
    r"D:\windy823\OneDrive\文档\案牍\校服文件总库\按年份\2026",
    r"D:\windy823\OneDrive\文档\案牍\校服文件总库\按年份\2025",
    r"D:\windy823\OneDrive\文档\案牍\2026十大工程",
    TOP_DIR,
]

MAX_SHORTCUTS = 6          # 快捷文件夹按钮上限
DEFAULT_SHORTCUT_NAMES = ["校服26", "校服25", "十大工程", "案牍"]

# ---------------- 配色：中性底 + 单点强调绿（微信式） ----------------
TRANS       = "#FF00FF"   # Windows 透明色（只作窗口/画布底色，绝不当可见色用）
BG          = "#F6F7F8"   # 卡片底（偏冷浅灰）
SURFACE     = "#FFFFFF"   # 输入框 / 拖放区 / 普通按钮 / 下拉框
LINE        = "#E4E6E8"   # 1px 描边 / 分隔线
LINE_HOV    = "#D3D7DC"   # 悬停描边、虚线框
TEXT        = "#1A1A1A"   # 正文
SUB         = "#8A8F96"   # 次要文字 / 弱化按钮
ACCENT      = "#07C160"   # 微信绿：主操作、选中态、置顶开启
ACCENT_HOV  = "#06AD56"   # 悬停
ACCENT_PRS  = "#059E4D"   # 按下
ACCENT_SOFT = "#E9F8EF"   # 淡绿底
CLOSE_RED   = "#C42B1C"   # 关闭按钮悬停（Windows 11 官方值）
WHITE       = "#FFFFFF"

PANEL_W  = 436
PANEL_H  = 420           # 初始高度；显示后 _fit_panel() 按内容收紧

# ---------------- 圆角与间距（Fluent 几何规范） ----------------
CARD_R   = 10            # 面板外轮廓圆角
CTRL_R   = 8             # 卡片内控件（按钮 / 输入框 / 拖放区）
CAP_R    = 5             # 标题栏「关闭」小方块
CARD_PAD = 10            # 卡片内容距窗口边缘的留白（唯一内边距，子控件不再额外加）
ROW_GAP  = 8             # 行与行之间的槽

# Alt+V 全局热键
HK_ID   = 0x4E54
HK_MOD  = 0x0001 | 0x4000      # MOD_ALT | MOD_NOREPEAT
HK_VK   = 0x56                 # 'V'

DEFAULT_ON_TOP = True
WIN_MARGIN     = 24


def short_name(path):
    return os.path.basename(os.path.normpath(path)) or path


# =====================================================================
# 圆角绘制 / 圆角按钮 / 圆角输入框（原样沿用原版，保证界面一致）
# =====================================================================
def round_rect(canvas, x1, y1, x2, y2, r, fill, tags="cardbg"):
    """canvas 圆角矩形（4 个扇形 + 2 个矩形拼出，边缘干净）"""
    canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline="", tags=tags)
    canvas.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline="", tags=tags)
    for cx, cy, start in ((x1, y1, 90), (x2 - 2*r, y1, 0),
                          (x1, y2 - 2*r, 180), (x2 - 2*r, y2 - 2*r, 270)):
        canvas.create_arc(cx, cy, cx + 2*r, cy + 2*r, start=start, extent=90,
                          style="pieslice", fill=fill, outline="", tags=tags)


def dash_round_rect(canvas, x1, y1, x2, y2, r, tags="dash", outline=None, dash=(5, 4)):
    """圆角虚线框：用一条闭合折线（四角各 8 段近似圆弧）描边，虚线连续走。"""
    import math
    pts = []
    for cx, cy, start in ((x2 - r, y1 + r, -90), (x2 - r, y2 - r, 0),
                          (x1 + r, y2 - r, 90), (x1 + r, y1 + r, 180)):
        for i in range(9):
            ang = math.radians(start + 90 * i / 8)
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    canvas.create_polygon(pts, fill="", outline=outline or LINE_HOV,
                          width=1, dash=dash, tags=tags)


try:
    from PIL import Image as _PILImage, ImageDraw as _PILDraw, ImageTk as _PILTk
    _ROUND_OK = True
    _LANCZOS = getattr(getattr(_PILImage, "Resampling", _PILImage), "LANCZOS", 1)
except Exception:
    _ROUND_OK = False


def _hx(c):
    c = str(c).lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    x, y = _hx(a), _hx(b)
    return "#%02X%02X%02X" % tuple(int(round(x[i] + (y[i] - x[i]) * t)) for i in range(3))


BTN_STYLES = {
    "normal":  dict(fill=SURFACE, fg=TEXT, hover="#F2F2F2", hover_fg=TEXT,
                    press="#EAEAEA", rim=LINE),
    "primary": dict(fill=ACCENT, fg=WHITE, hover=ACCENT_HOV, hover_fg=WHITE,
                    press=ACCENT_PRS, rim=None),
    "plain":   dict(fill="#FAFAFA", fg=SUB, hover="#F2F2F2", hover_fg=TEXT,
                    press="#EAEAEA", rim=LINE),
    "head":    dict(fill=SURFACE, fg=TEXT, hover="#F2F2F2", hover_fg=TEXT,
                    press="#EAEAEA", rim=LINE),
    "chip":    dict(fill=SURFACE, fg=TEXT, hover="#F2F2F2", hover_fg=TEXT,
                    press="#EAEAEA", rim=LINE),
    # 弱化按钮（撤销/跳过/恢复拟名/打开目标夹/浏览）：无描边灰字，悬停才出色块
    "ghost":   dict(fill=BG, fg="#6F757C", hover="#ECEEF0", hover_fg=TEXT,
                    press="#E2E5E8", rim=None),
    "win":     dict(fill=BG, fg=SUB, hover="#EAEAEA", hover_fg=TEXT,
                    press="#DEDEDE", rim=None),
    "winclose": dict(fill=BG, fg=SUB, hover=CLOSE_RED, hover_fg=WHITE,
                     press="#A6261A", rim=None),
}


_UI_FONTS = {}


def _ui_font(size):
    """同字号复用同一个 tkfont.Font（启动时少建十几次 Tcl 字体对象）"""
    f = _UI_FONTS.get(size)
    if f is None:
        f = tkfont.Font(family="Microsoft YaHei UI", size=size)
        _UI_FONTS[size] = f
    return f


class _RoundButton:
    """对外伪装成 tk.Button：支持 pack/bind/cget/config(state,text,bg,fg,…)"""

    SS = 4

    def __init__(self, master, text="", command=None, pal=None, size=10,
                 padx=12, pady=4, parent_bg=BG, radius=CTRL_R,
                 state="normal", width=None, stretch=False, align="center",
                 glyph=None, box=None):
        self.pal = dict(pal or BTN_STYLES["normal"])
        self._text = str(text)
        self._glyph = glyph
        self._command = command
        self._state = str(state)
        self._size = size
        self._padx, self._pady = padx, pady
        self._parent_bg = parent_bg
        self._radius = radius
        self._align = align
        self._stretch = stretch
        self._visual = "normal"
        self._inside = False
        self._pressed = False
        self._photo = None
        self._cache = {}

        f = _ui_font(size)
        self._fnt = f                       # 必须留引用，否则 Font 被回收
        tw = f.measure(self._text)
        if width:
            tw = max(tw, f.measure("0") * int(width))
        self._w = max(24, int(tw) + 2 * padx)
        self._h = max(22, int(f.metrics("linespace")) + 2 * pady + 2)
        if box:                             # 标题栏小方块：尺寸写死，符号才落得正
            bw, bh = box
            self._w = int(bw or self._w)
            self._h = int(bh or self._h)

        self.canvas = tk.Canvas(master, width=self._w, height=self._h,
                                bg=parent_bg, highlightthickness=0, bd=0,
                                cursor="hand2" if self._state == "normal" else "arrow")
        for ev, fn in (("<Enter>", self._enter), ("<Leave>", self._leave),
                       ("<Button-1>", self._press), ("<ButtonRelease-1>", self._release)):
            self.canvas.bind(ev, fn)
        if stretch:
            self.canvas.bind("<Configure>", self._on_config)
        self._draw(self._w, self._h)

    def _enter(self, e):
        self._inside = True
        if self._state == "normal":
            self._visual = "press" if self._pressed else "hover"
            self._draw(self._w, self._h)

    def _leave(self, e):
        self._inside, self._pressed = False, False
        if self._state == "normal":
            self._visual = "normal"
            self._draw(self._w, self._h)

    def _press(self, e):
        if self._state != "normal":
            return
        self._pressed, self._visual = True, "press"
        self._draw(self._w, self._h)

    def _release(self, e):
        if self._state != "normal":
            return
        fired = self._pressed and self._command is not None
        self._pressed = False
        self._visual = "hover" if self._inside else "normal"
        self._draw(self._w, self._h)
        if fired:
            self._command()

    def _on_config(self, e):
        if e.width > 1 and e.width != self._w:
            self._w = e.width
            self._draw(self._w, self._h)

    def _colors(self):
        p = self.pal
        if self._state != "normal":
            fill = _mix(p["fill"], self._parent_bg, 0.55)
            rim = _mix(p["rim"], self._parent_bg, 0.6) if p.get("rim") else None
            return fill, fill, "#BDBDBD", rim
        if self._visual == "press":
            fill, fg = p["press"], p["fg"]
        elif self._visual == "hover":
            fill, fg = p["hover"], p.get("hover_fg", p["fg"])
        else:
            fill, fg = p["fill"], p["fg"]
        return fill, fill, fg, p.get("rim")

    def _draw(self, w, h):
        w, h = max(1, int(w)), max(1, int(h))
        fill, fill2, fg, rim = self._colors()
        key = (w, h, fill, fill2, fg, rim, self._text, self._glyph)
        if key in self._cache:
            self._photo = self._cache[key]
        else:
            ss = self.SS
            W, H = max(8, w * ss), max(8, h * ss)
            img = _PILImage.new("RGB", (W, H), _hx(self._parent_bg))
            r = max(2, min(self._radius * ss, H // 2, W // 2))
            mask = _PILImage.new("L", (W, H), 0)
            _PILDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1],
                                                   radius=r, fill=255)
            a, b = _hx(fill), _hx(fill2)
            grad = _PILImage.new("RGB", (W, H))
            gd = _PILDraw.Draw(grad)
            for y in range(H):
                t = y / max(1, H - 1)
                gd.line([(0, y), (W, y)],
                        fill=tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
            img.paste(grad, (0, 0), mask)
            if rim:
                rc = _hx(rim)
                inset = max(1, ss // 2)
                _PILDraw.Draw(img, "RGBA").rounded_rectangle(
                    [inset, inset, W - 1 - inset, H - 1 - inset],
                    radius=max(2, r - inset),
                    outline=(rc[0], rc[1], rc[2], 190), width=max(1, ss))
            self._photo = _PILTk.PhotoImage(img.resize((w, h), _LANCZOS))
            if len(self._cache) > 24:
                self._cache.clear()
            self._cache[key] = self._photo

        c = self.canvas
        c.delete("all")
        c.create_image(0, 0, anchor="nw", image=self._photo)
        if self._glyph:
            self._draw_glyph(c, w, h, fg)
            return
        kw = dict(text=self._text, font=("Microsoft YaHei UI", self._size), fill=fg)
        if self._align == "left":
            c.create_text(self._padx + 2, h / 2, anchor="w", **kw)
        else:
            c.create_text(w / 2, h / 2, anchor="center", **kw)

    def _draw_glyph(self, c, w, h, fg):
        """标题栏符号用矢量线画，线段以中心对称铺开，跟字体基线无关。"""
        cx, cy = w / 2.0, h / 2.0
        if self._glyph == "close":
            a = 4.5
            for sx, sy in ((-1, -1), (-1, 1)):
                c.create_line(cx + sx * a, cy + sy * a,
                              cx - sx * a, cy - sy * a,
                              fill=fg, width=2, capstyle="round")
        elif self._glyph == "min":
            a = 5.0
            c.create_line(cx - a, cy + 0.5, cx + a, cy + 0.5,
                          fill=fg, width=2, capstyle="round")

    def configure(self, **kw):
        redraw = False
        if "text" in kw:
            self._text = str(kw.pop("text")); redraw = True
        if "state" in kw:
            self._state = str(kw.pop("state"))
            self.canvas.configure(cursor="hand2" if self._state == "normal" else "arrow")
            if self._state != "normal":
                self._visual, self._pressed = "normal", False
            redraw = True
        if "command" in kw:
            self._command = kw.pop("command")
        if "bg" in kw or "background" in kw:
            c = kw.pop("bg", None) or kw.pop("background", None)
            if c:
                self.pal["fill"] = c
                self.pal["press"] = _mix(c, "#000000", 0.12)
                redraw = True
        if "fg" in kw or "foreground" in kw:
            c = kw.pop("fg", None) or kw.pop("foreground", None)
            if c:
                self.pal["fg"] = c; redraw = True
        if "activebackground" in kw:
            self.pal["hover"] = kw.pop("activebackground"); redraw = True
        if "activeforeground" in kw:
            self.pal["hover_fg"] = kw.pop("activeforeground"); redraw = True
        if "disabledforeground" in kw:
            kw.pop("disabledforeground")
        for k in ("relief", "bd", "padx", "pady", "font", "anchor", "image",
                  "compound", "activeborderwidth", "overrelief"):
            kw.pop(k, None)
        if "cursor" in kw:
            self.canvas.configure(cursor=kw.pop("cursor"))
        if kw:
            self.canvas.configure(**kw)
        if redraw:
            self._draw(self._w, self._h)

    config = configure

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        if key in ("bg", "background"):
            return self.pal["fill"]
        if key in ("fg", "foreground"):
            return self.pal["fg"]
        return self.canvas.cget(key)

    def __getattr__(self, name):
        c = self.__dict__.get("canvas")
        if c is None:
            raise AttributeError(name)
        return getattr(c, name)


def RoundButton(master, text="", command=None, style="normal", size=10,
                padx=12, pady=4, parent_bg=BG, radius=CTRL_R,
                state="normal", width=None, stretch=False, align="center",
                glyph=None, box=None):
    """统一入口；Pillow 不可用时退回原生方角按钮（功能完整，只是不圆）"""
    pal = dict(BTN_STYLES.get(style, BTN_STYLES["normal"]))
    if not _ROUND_OK:
        b = tk.Button(master, text=("—" if glyph == "min" else "✕" if glyph == "close" else text),
                      command=command, relief="flat", bd=0,
                      bg=pal["fill"], fg=pal["fg"], activebackground=pal["hover"],
                      activeforeground=pal.get("hover_fg", pal["fg"]),
                      disabledforeground="#BDBDBD", cursor="hand2",
                      font=("Microsoft YaHei UI", size), padx=padx, pady=pady,
                      state=state)
        if width:
            b.configure(width=width)
        return b
    return _RoundButton(master, text=text, command=command, pal=pal, size=size,
                        padx=padx, pady=pady, parent_bg=parent_bg, radius=radius,
                        state=state, width=width, stretch=stretch, align=align,
                        glyph=glyph, box=box)


class RoundBox:
    """圆角托盘：给 Combobox 之类画不出圆角的原生控件垫一块圆角白底。"""

    def __init__(self, master, height=30, radius=CTRL_R, bg=BG,
                 fill=WHITE, rim=LINE, inset=4):
        self.radius, self.fill, self.rim, self.inset = radius, fill, rim, inset
        self.canvas = tk.Canvas(master, height=height, width=1, bg=bg,
                                highlightthickness=0, bd=0)
        self._win = None
        self._redraw()
        self.canvas.bind("<Configure>", lambda e: self._redraw())

    def attach(self, widget):
        self._win = self.canvas.create_window(self.inset, self.inset, anchor="nw",
                                              window=widget)
        self._redraw()
        return widget

    def _redraw(self):
        c, w, h = self.canvas, self.canvas.winfo_width(), self.canvas.winfo_height()
        if w <= 1:
            w = PANEL_W - 2 * CARD_PAD
        if h <= 1:
            h = int(c.cget("height"))
        c.delete("field")
        round_rect(c, 0, 0, w, h, self.radius, self.rim, tags="field")
        round_rect(c, 1, 1, w - 1, h - 1, self.radius - 1, self.fill, tags="field")
        c.tag_lower("field")
        if self._win is not None:
            c.coords(self._win, self.inset, self.inset)
            c.itemconfigure(self._win, width=max(20, w - 2 * self.inset),
                            height=max(16, h - 2 * self.inset))

    def __getattr__(self, name):
        cnv = self.__dict__.get("canvas")
        if cnv is None:
            raise AttributeError(name)
        return getattr(cnv, name)


class RoundTextField:
    """圆角输入框：Canvas 自绘圆角底 + 白底，把 Text 内缩放进去。"""

    def __init__(self, master, height=56, radius=CTRL_R,
                 bg=BG, fill=WHITE, rim=LINE, rim_focus=ACCENT,
                 inset=6, font_size=11):
        self.radius, self.bg, self.fill = radius, bg, fill
        self.rim, self.rim_focus, self.inset = rim, rim_focus, inset
        self.canvas = tk.Canvas(master, height=height, bg=bg,
                                highlightthickness=0, bd=0)
        self.widget = tk.Text(self.canvas, height=2, wrap="char",
                              font=("Microsoft YaHei UI", font_size), relief="flat", bd=0,
                              bg=fill, fg=TEXT, insertbackground=TEXT,
                              highlightthickness=0, padx=2, pady=2)
        self._win = self.canvas.create_window(inset, inset, anchor="nw",
                                              window=self.widget)
        self._focused = False
        self.canvas.bind("<Configure>", self._redraw)
        self.widget.bind("<FocusIn>", lambda e: self._focus(True), add="+")
        self.widget.bind("<FocusOut>", lambda e: self._focus(False), add="+")
        self.canvas.after(30, self._redraw)

    def _focus(self, on):
        if self._focused != on:
            self._focused = on
            self._redraw()

    def _redraw(self, _e=None):
        c, w, h = self.canvas, self.canvas.winfo_width(), self.canvas.winfo_height()
        if w <= 1:
            w = PANEL_W - 2 * CARD_PAD
        if h <= 1:
            h = int(c.cget("height"))
        c.delete("field")
        edge = self.rim_focus if self._focused else self.rim
        round_rect(c, 0, 0, w, h, self.radius, edge, tags="field")
        round_rect(c, 1, 1, w - 1, h - 1, self.radius - 1, self.fill, tags="field")
        c.tag_lower("field")
        c.coords(self._win, self.inset, self.inset)
        c.itemconfigure(self._win, width=max(20, w - 2 * self.inset),
                        height=max(20, h - 2 * self.inset))

    def __getattr__(self, name):
        cnv = self.__dict__.get("canvas")
        if cnv is None:
            raise AttributeError(name)
        return getattr(cnv, name)


# =====================================================================
# 配置 / 日志
# =====================================================================
def load_config():
    try:
        with open(CONF_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(CONF_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def log_action(action, detail, src="", dst=""):
    """操作日志：_数据\\操作日志.csv（utf-8-sig，Excel 直接可开）"""
    try:
        new_file = not os.path.exists(LOG_PATH)
        with open(LOG_PATH, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new_file:
                w.writerow(["时间", "操作", "说明", "源文件", "归档后路径"])
            w.writerow([datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        action, detail, src, dst])
    except Exception:
        pass


# =====================================================================
# 拟名：只有「加日期」这一条规则
# =====================================================================
LEAD_DATE_RE = re.compile(r"^(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])")


def date_str(mtime, mode="mtime"):
    """取日期：mtime = 文件修改时间；today = 当天"""
    if mode == "today":
        return datetime.date.today().strftime("%Y%m%d")
    try:
        return datetime.datetime.fromtimestamp(mtime).strftime("%Y%m%d")
    except Exception:
        return datetime.date.today().strftime("%Y%m%d")


def suggest_name(orig, mtime, date_on=True, date_sep="_",
                 date_pos="prefix", date_mode="mtime"):
    """拟名：日期 + 原文件名（不含扩展名）。已有 8 位日期开头就不重复加。"""
    stem = os.path.splitext(orig or "")[0].strip()
    if not stem:
        return ""
    if not date_on:
        return stem
    if LEAD_DATE_RE.match(stem):
        return stem
    d = date_str(mtime, date_mode)
    if date_pos == "suffix":
        return f"{stem}{date_sep}{d}"
    return f"{d}{date_sep}{stem}"


# =====================================================================
# 主程序
# =====================================================================
class App:
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.folders = list(self.cfg.get("folders") or DEFAULT_FOLDERS)
        raw_sc = self.cfg.get("shortcuts")
        if raw_sc is None:
            self.shortcuts = [
                {"name": (DEFAULT_SHORTCUT_NAMES[i]
                          if i < len(DEFAULT_SHORTCUT_NAMES) else short_name(p)),
                 "path": p}
                for i, p in enumerate(DEFAULT_FOLDERS[:MAX_SHORTCUTS])
            ]
        else:
            self.shortcuts = [s for s in raw_sc
                              if isinstance(s, dict) and s.get("path")][:MAX_SHORTCUTS]

        self.queue, self.qi = [], 0
        self._orig_name, self._ext, self._mtime = "", "", 0.0
        self._auto = ""
        self.on_top = bool(self.cfg.get("always_on_top", DEFAULT_ON_TOP))
        # 日期设置（默认：始终加、放前面、取文件修改时间、下划线连接）
        self.date_on   = bool(self.cfg.get("date_enabled", True))
        self.date_sep  = str(self.cfg.get("date_sep") or "_")[:3] or "_"
        self.date_pos  = self.cfg.get("date_pos", "prefix")
        self.date_mode = self.cfg.get("date_mode", "mtime")

        root.title("文件命名")
        self._win_icons = []
        try:
            _ico = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "icon.ico")
            if not os.path.isfile(_ico):
                _ico = os.path.join(APP_DIR, "icon.ico")
            if os.path.isfile(_ico):
                import ctypes
                from ctypes import wintypes
                _u = ctypes.windll.user32
                _u.LoadImageW.restype = ctypes.c_void_p
                _u.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR,
                                          wintypes.UINT, ctypes.c_int,
                                          ctypes.c_int, wintypes.UINT]
                _u.GetAncestor.restype = ctypes.c_void_p
                _u.GetAncestor.argtypes = [ctypes.c_void_p, wintypes.UINT]
                _u.SendMessageW.argtypes = [ctypes.c_void_p, wintypes.UINT,
                                            ctypes.c_void_p, ctypes.c_void_p]
                root.update_idletasks()
                _hwnd = _u.GetAncestor(ctypes.c_void_p(root.winfo_id()), 2)   # GA_ROOT
                for _size, _kind in ((32, 1), (16, 0)):
                    _h = _u.LoadImageW(None, _ico, 1, _size, _size, 0x10)
                    if _h:
                        _u.SendMessageW(_hwnd, 0x0080, _kind, _h)
                        self._win_icons.append(_h)
        except Exception:
            try:
                root.iconbitmap(_ico)
            except Exception:
                pass

        root.overrideredirect(True)
        root.attributes("-topmost", self.on_top)
        self.trans = TRANS
        try:
            root.attributes("-transparentcolor", TRANS)
        except Exception:
            self.trans = BG
        root.configure(bg=self.trans)
        root.withdraw()

        self.var_name = tk.StringVar()
        self.var_dest = tk.StringVar(value=self.folders[0] if self.folders else "")
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        xy = self.cfg.get("win_xy")
        if (isinstance(xy, list) and len(xy) == 2
                and all(isinstance(v, int) for v in xy)):
            self._home_xy = (max(0, min(xy[0], sw - PANEL_W)),
                             max(0, min(xy[1], sh - PANEL_H)))
        else:
            self._home_xy = (sw - PANEL_W - WIN_MARGIN,
                             max(WIN_MARGIN, (sh - PANEL_H) // 2))

        def btn(parent, text, command, primary=False, ghost=False,
                size=10, padx=12, pady=4, **kw):
            style = "primary" if primary else ("ghost" if ghost else "normal")
            b = RoundButton(parent, text=text, command=command, style=style,
                            size=size, padx=padx, pady=pady, parent_bg=BG,
                            radius=CTRL_R, **kw)
            try:                       # 文件拖到按钮上也接得住
                w = getattr(b, "canvas", b)
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self.on_drop)
            except Exception:
                pass
            return b

        # ===== 展开面板：圆角卡片 =====
        self.panel = tk.Frame(root, bg=self.trans)
        self.panel.pack(fill="both", expand=True)
        self.card = tk.Canvas(self.panel, bg=self.trans, highlightthickness=0, bd=0)
        self.card.pack(fill="both", expand=True)
        self.body = tk.Frame(self.card, bg=BG)
        self.card.create_window(CARD_PAD, CARD_PAD, anchor="nw", window=self.body,
                                width=PANEL_W - 2 * CARD_PAD, tags="body")

        # ===== 标题栏：清空 / 置顶 …… Alt+V 提示 / 关闭（只隐藏） =====
        head = tk.Frame(self.body, bg=BG, height=28)
        head.pack(fill="x", pady=(0, ROW_GAP))
        head.pack_propagate(False)
        RoundButton(head, text="清空", command=self.clear_current,
                    style="head", size=9, padx=10, pady=0,
                    parent_bg=BG, radius=CTRL_R, box=(0, 28)).pack(side="left")
        self.btn_top = RoundButton(head, text="已置顶", command=self.toggle_top,
                                   style="head", size=9, padx=10, pady=0,
                                   parent_bg=BG, radius=CTRL_R, box=(0, 28))
        self.btn_top.pack(side="left", padx=(6, 0))
        RoundButton(head, glyph="close", command=self.hide_panel, style="winclose",
                    size=10, padx=0, pady=0, parent_bg=BG,
                    radius=CAP_R, box=(28, 28)).pack(side="right")
        tk.Label(head, text="Alt+V 显隐", bg=BG, fg="#B9BDC3",
                 font=("Microsoft YaHei UI", 8)).pack(side="right", padx=(0, 10))

        # ===== 拟名文本框：白底圆角，日期段绿色加粗 =====
        self.field = RoundTextField(self.body, height=64, radius=CTRL_R,
                                    font_size=11, inset=8)
        self.ent_name = self.field.widget
        self.field.pack(fill="x", pady=(0, ROW_GAP))
        self.ent_name.bind("<Return>", lambda e: "break")
        self.ent_name.tag_configure("date", foreground=ACCENT_PRS,
                                    font=("Microsoft YaHei UI", 11, "bold"))
        self._name_syncing = False

        def _paint_name():
            t = self.ent_name
            t.tag_remove("date", "1.0", "end")
            txt = t.get("1.0", "end-1c")
            m = re.match(r"^\d{8}[_\-]?", txt)
            if m:
                t.tag_add("date", "1.0", f"1.{m.end()}")

        def _var_to_text(*_):
            if self._name_syncing:
                return
            v = self.var_name.get()
            if self.ent_name.get("1.0", "end-1c") != v:
                self._name_syncing = True
                self.ent_name.delete("1.0", "end")
                self.ent_name.insert("1.0", v)
                self.ent_name.mark_set("insert", "end")
                self._name_syncing = False
            _paint_name()

        def _text_to_var(_e=None):
            if self._name_syncing:
                return
            raw = self.ent_name.get("1.0", "end-1c")
            v = raw.replace("\n", "").replace("\r", "")
            self._name_syncing = True
            if v != raw:
                self.ent_name.delete("1.0", "end")
                self.ent_name.insert("1.0", v)
                self.ent_name.mark_set("insert", "end")
            if self.var_name.get() != v:
                self.var_name.set(v)
            self._name_syncing = False
            _paint_name()

        self.var_name.trace_add("write", _var_to_text)
        self.ent_name.bind("<KeyRelease>", _text_to_var)
        self.ent_name.bind("<<Paste>>", lambda e: self.root.after(1, _text_to_var))
        self.ent_name.bind("<ButtonRelease-1>", _text_to_var)
        _var_to_text()

        # ===== 文件拖放区 =====
        self._dz_file = ""
        self._dz_ext = ""
        self._dz_rec = ""
        self.drop_zone = tk.Canvas(self.body, height=92, bg=BG,
                                   highlightthickness=0, bd=0, cursor="hand2")
        self.drop_zone.pack(fill="x", pady=(0, ROW_GAP))
        self.drop_zone.bind("<Configure>", self._draw_drop_zone)
        self.drop_zone.bind("<Button-1>", lambda e: self.pick_files())
        self._draw_drop_zone()

        # ===== 次要操作行：撤销 / 跳过 / 日期开关 / 恢复拟名 …… 状态 =====
        rowbtn = tk.Frame(self.body, bg=BG)
        rowbtn.pack(fill="x", pady=(0, ROW_GAP))
        btn(rowbtn, "\u21a9 撤销", self.undo_last, ghost=True,
            size=9, padx=8, pady=3).pack(side="left")
        self.btn_skip = btn(rowbtn, "跳过", self.skip_current, ghost=True,
                            size=9, padx=8, pady=3, state="disabled")
        self.btn_skip.pack(side="left", padx=(2, 0))
        self.btn_date = btn(rowbtn, "日期 \u2713", self.toggle_date,
                            size=9, padx=9, pady=3)
        self.btn_date.pack(side="left", padx=(6, 0))
        self.btn_restore = btn(rowbtn, "恢复拟名", self.apply_auto, ghost=True,
                               size=9, padx=8, pady=3, state="disabled")
        self.btn_restore.pack(side="left", padx=(2, 0))
        self.lbl_status = tk.Label(rowbtn, text="", bg=BG, fg=SUB,
                                   font=("Microsoft YaHei UI", 8), anchor="e",
                                   wraplength=180, justify="right")
        self.lbl_status.pack(side="right", fill="x", expand=True)
        self._style_date_btn()

        # ===== 快捷夹：标签 + 胶囊按钮 …… 自定义 =====
        sc_head = tk.Frame(self.body, bg=BG)
        sc_head.pack(fill="x", pady=(0, ROW_GAP))
        tk.Label(sc_head, text="快捷夹", bg=BG, fg=SUB,
                 font=("Microsoft YaHei UI", 9)).pack(side="left", padx=(0, 6))
        btn(sc_head, "自定义", self.edit_shortcuts, ghost=True, size=8,
            padx=7, pady=2).pack(side="right")
        self.sc_row = tk.Frame(sc_head, bg=BG)
        self.sc_row.pack(side="left")
        self._rebuild_shortcut_buttons()

        # ===== 目标夹：下拉 + 浏览 =====
        row = tk.Frame(self.body, bg=BG)
        row.pack(fill="x", pady=(0, ROW_GAP))
        try:
            st = ttk.Style()
            st.theme_use("clam")
            st.configure("TCombobox", fieldbackground=WHITE, background=WHITE,
                         foreground=TEXT, bordercolor=WHITE,
                         arrowcolor=SUB, lightcolor=WHITE, darkcolor=WHITE,
                         borderwidth=0, relief="flat", padding=(4, 0))
            st.map("TCombobox",
                   fieldbackground=[("readonly", WHITE)],
                   background=[("readonly", WHITE)],
                   bordercolor=[("focus", WHITE), ("readonly", WHITE)],
                   lightcolor=[("focus", WHITE), ("readonly", WHITE)],
                   darkcolor=[("focus", WHITE), ("readonly", WHITE)])
        except Exception:
            pass
        self.cmb_box = RoundBox(row, height=32, radius=CTRL_R, inset=4)
        self.cmb_box.canvas.pack(side="left", fill="x", expand=True)
        self.cmb_dest = ttk.Combobox(self.cmb_box.canvas, textvariable=self.var_dest,
                                     values=self.folders, width=12,
                                     font=("Microsoft YaHei UI", 9))
        self.cmb_box.attach(self.cmb_dest)
        self.cmb_dest.bind("<<ComboboxSelected>>",
                           lambda e: self._mark_shortcut(self.var_dest.get()))
        btn(row, "浏览\u2026", self.browse, ghost=True, size=9, padx=8, pady=3,
            box=(0, 32)).pack(side="left", padx=(4, 0))

        # ===== 动作行：移动 / 复制 / 仅命名 …… 打开目标夹 =====
        btns = tk.Frame(self.body, bg=BG)
        btns.pack(fill="x", pady=(0, 2))
        self.btn_move = btn(btns, "移动", self.do_move_file, primary=True,
                            state="disabled", size=10, padx=16, pady=6,
                            stretch=True)
        self.btn_move.pack(side="left", fill="x", expand=True)
        self.btn_copy = btn(btns, "复制", self.do_copy_file, state="disabled",
                            size=10, padx=16, pady=6, stretch=True)
        self.btn_copy.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.btn_ren = btn(btns, "仅命名", self.do_rename_only, state="disabled",
                           size=10, padx=12, pady=6, stretch=True)
        self.btn_ren.pack(side="left", fill="x", expand=True, padx=(6, 0))
        btn(btns, "打开目标夹", self.open_dest, ghost=True, size=9,
            padx=8, pady=6).pack(side="left", padx=(4, 0))

        try:                                   # 面板里任意空白处都能接住拖入的文件
            for w in (self.panel, self.card, self.body, head,
                      self.ent_name, self.drop_zone):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self.on_drop)
        except Exception:
            pass

        # 无边框窗口：点空白处即可拖动
        for w in (head, self.body, self.card, self.panel,
                  self.lbl_status, self.drop_zone):
            w.bind("<Button-1>", self.start_move)
            w.bind("<B1-Motion>", self.do_move)
        root.bind("<Button-1>", self._bring_front)
        root.bind("<FocusIn>", self._bring_front)
        root.bind("<Button-3>", self.popup_menu)
        root.bind("<Map>", self._on_map)

        # ===== 右键菜单 =====
        self.var_top = tk.BooleanVar(value=self.on_top)
        self.var_today = tk.BooleanVar(value=(self.date_mode == "today"))
        self.var_suffix = tk.BooleanVar(value=(self.date_pos == "suffix"))
        self.menu = tk.Menu(root, tearoff=0, bg=WHITE, fg=TEXT,
                            activebackground="#F2F2F2", activeforeground=TEXT,
                            relief="flat", bd=0, font=("Microsoft YaHei UI", 9))
        self.menu_sc = tk.Menu(self.menu, tearoff=0, bg=WHITE, fg=TEXT,
                               activebackground="#F2F2F2", activeforeground=TEXT,
                               relief="flat", bd=0, font=("Microsoft YaHei UI", 9))
        self.menu.add_checkbutton(label="窗口置顶", variable=self.var_top,
                                  command=self._top_from_menu)
        self.menu.add_checkbutton(label="日期取今天（不勾 = 文件修改时间）",
                                  variable=self.var_today, command=self._date_mode_from_menu)
        self.menu.add_checkbutton(label="日期放文件名后面",
                                  variable=self.var_suffix, command=self._date_pos_from_menu)
        self.menu.add_command(label="清空", command=self.clear_current)
        self.menu.add_command(label="隐藏面板（Alt+V 呼出）", command=self.hide_panel)
        self.menu.add_command(label="窗口回到默认位置", command=self.reset_position)
        self.menu.add_cascade(label="快捷文件夹", menu=self.menu_sc)
        self.menu.add_command(label="打开当前目标夹", command=self.open_dest)
        self.menu.add_command(label="自定义快捷夹…", command=self.edit_shortcuts)
        self.menu.add_separator()
        self.menu.add_command(label="撤销上一次", command=self.undo_last)
        self.menu.add_command(label="查看操作日志", command=self.open_log)
        self.menu.add_command(label="退出程序", command=self.quit_app)

        self.show_panel()
        if not _SMOKE:
            self._start_hotkey()
            log_action("启动", "程序启动（精简版）")

    # ---------------- 全局热键 Alt+V：隐藏 / 呼出并聚焦 ----------------
    def _start_hotkey(self):
        """后台线程 RegisterHotKey + GetMessage 收 WM_HOTKEY，主线程轮询。
        注册失败（被其它程序占用）就静默降级，不影响其余功能。"""
        self._hk_hit = False
        self._hk_tid = None
        self._hk_ok = False

        def loop():
            try:
                import ctypes
                from ctypes import wintypes
                u = ctypes.windll.user32
                k = ctypes.windll.kernel32
                u.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int,
                                             wintypes.UINT, wintypes.UINT]
                u.RegisterHotKey.restype = wintypes.BOOL
                u.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
                u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG),
                                          wintypes.HWND, wintypes.UINT, wintypes.UINT]
                u.GetMessageW.restype = ctypes.c_int
                self._hk_tid = k.GetCurrentThreadId()
                if not u.RegisterHotKey(None, HK_ID, HK_MOD, HK_VK):
                    return
                self._hk_ok = True
                msg = wintypes.MSG()
                while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    if msg.message == 0x0312 and msg.wParam == HK_ID:   # WM_HOTKEY
                        self._hk_hit = True
                u.UnregisterHotKey(None, HK_ID)
            except Exception:
                return

        self._hk_thread = threading.Thread(target=loop, daemon=True)
        self._hk_thread.start()
        self.root.after(80, self._poll_hotkey)
        self.root.after(500, self._check_hotkey)

    def _check_hotkey(self):
        if not self._hk_ok:
            self._set_status("Alt+V 被其它程序占用，热键未生效")

    def _poll_hotkey(self):
        if self._hk_hit:
            self._hk_hit = False
            self.toggle_show()
        self.root.after(80, self._poll_hotkey)

    def _stop_hotkey(self):
        tid = getattr(self, "_hk_tid", None)
        if tid:
            try:
                import ctypes
                ctypes.windll.user32.PostThreadMessageW(tid, 0x0012, 0, 0)  # WM_QUIT
            except Exception:
                pass
            self._hk_tid = None

    def toggle_show(self):
        """Alt+V：已在前台就隐藏面板；否则恢复 / 提到前台并聚焦。"""
        hwnd = getattr(self, "_hwnd_top", None)
        try:
            import ctypes
            u = ctypes.windll.user32
            u.GetForegroundWindow.restype = ctypes.c_void_p
            u.IsIconic.argtypes = [ctypes.c_void_p]
            u.IsIconic.restype = ctypes.c_int
            u.ShowWindowAsync.argtypes = [ctypes.c_void_p, ctypes.c_int]
            if hwnd and u.GetForegroundWindow() == hwnd:
                self.hide_panel()
                return
            if hwnd and u.IsIconic(ctypes.c_void_p(hwnd)):
                u.ShowWindowAsync(ctypes.c_void_p(hwnd), 9)    # SW_RESTORE
            self.show_and_focus()
        except Exception:
            pass

    def show_and_focus(self):
        """把面板从隐藏/最小化状态恢复出来并抢到前台焦点"""
        try:
            self.root.deiconify()
            self._on_map()
            self.root.update_idletasks()
            self._apply_top(focus=True)
            self.root.lift()
            self.root.after(60, lambda: self._apply_top(focus=True))
        except Exception:
            pass

    # ---------------- 单实例：再次双击 exe → 唤醒已有面板 ----------------
    def _start_wake(self, ev_handle):
        """主实例每 120ms 看一眼唤醒事件；被置位就把面板重新显示并聚焦。"""
        self._wake_ev = ev_handle

        def poll():
            try:
                import ctypes
                k = ctypes.windll.kernel32
                k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
                k.WaitForSingleObject.restype = ctypes.c_uint
                k.ResetEvent.argtypes = [ctypes.c_void_p]
                if k.WaitForSingleObject(ctypes.c_void_p(self._wake_ev), 0) == 0:
                    k.ResetEvent(ctypes.c_void_p(self._wake_ev))
                    self.show_and_focus()
            except Exception:
                pass
            self.root.after(120, poll)

        self.root.after(120, poll)

    # ---------------- 快捷文件夹 ----------------
    def _rebuild_shortcut_buttons(self):
        for w in self.sc_row.winfo_children():
            w.destroy()
        self._sc_buttons = []
        for s in self.shortcuts:
            label = (s.get("name") or short_name(s["path"]))[:4]
            b = RoundButton(self.sc_row, text=label, style="chip", size=9,
                            padx=8, pady=3, radius=CTRL_R, parent_bg=BG,
                            command=lambda p=s["path"]: self.use_shortcut(p))
            b.bind("<Button-3>", lambda e, p=s["path"]: self.open_folder(p))
            b.pack(side="left", padx=(0, 4), pady=2)
            self._sc_buttons.append((b, s["path"]))
        if not self.shortcuts:
            tk.Label(self.sc_row, text="还没设置，点「自定义」添加",
                     bg=BG, fg=SUB,
                     font=("Microsoft YaHei UI", 9)).pack(side="left", pady=3)
        self._mark_shortcut(self.var_dest.get())
        self._fit_panel()

    def _mark_shortcut(self, path):
        key = os.path.normcase(os.path.normpath(path or ""))
        for b, p in getattr(self, "_sc_buttons", []):
            sel = os.path.normcase(os.path.normpath(p)) == key
            b.config(bg=ACCENT if sel else SURFACE,
                     fg=WHITE if sel else TEXT,
                     activebackground=ACCENT_HOV if sel else "#F2F2F2",
                     activeforeground=WHITE if sel else TEXT)

    def use_shortcut(self, path):
        """左键：把目标文件夹指向这个快捷夹"""
        self.var_dest.set(path)
        if path not in self.folders:
            self.folders.insert(0, path)
            self.folders = self.folders[:10]
            self.cmb_dest["values"] = self.folders
        self._mark_shortcut(path)

    def open_folder(self, path):
        """右键：直接打开这个文件夹"""
        if os.path.isdir(path):
            os.startfile(path)
        else:
            messagebox.showwarning("文件夹不存在", path)

    def _rebuild_shortcut_menu(self):
        self.menu_sc.delete(0, "end")
        for s in self.shortcuts:
            label = (s.get("name") or short_name(s["path"]))[:12]
            self.menu_sc.add_command(
                label=label, command=lambda p=s["path"]: self.use_shortcut(p))
        if self.shortcuts:
            self.menu_sc.add_separator()
        self.menu_sc.add_command(label="自定义…", command=self.edit_shortcuts)

    def edit_shortcuts(self):
        """自定义快捷夹：名称 / 路径 / 增删，最多 6 个，存进 config.json"""
        win = tk.Toplevel(self.root)
        win.title("自定义快捷文件夹")
        win.configure(bg=BG)
        win.attributes("-topmost", True)
        win.resizable(True, True)
        win.minsize(560, 240)

        tk.Label(win, text="最多 6 个；按钮上只显示名称前 4 个字，右键按钮可直接打开文件夹（回车 = 保存）",
                 bg=BG, fg=SUB, font=("Microsoft YaHei UI", 9),
                 justify="left").pack(anchor="w", padx=14, pady=(12, 2))
        box = tk.Frame(win, bg=BG)
        rows = []

        def browse(v):
            d = filedialog.askdirectory(initialdir=v.get().strip() or TOP_DIR)
            if d:
                v.set(os.path.normpath(d))

        def draw_rows():
            for w in box.winfo_children():
                w.destroy()
            for i, (nv, pv) in enumerate(rows):
                f = tk.Frame(box, bg=BG)
                f.pack(fill="x", pady=3)
                tk.Label(f, text=f"{i+1}", bg=BG, fg=SUB, width=2,
                         font=("Microsoft YaHei UI", 9)).pack(side="left")
                for var, width, expand in ((nv, 8, False), (pv, 20, True)):
                    tk.Entry(f, textvariable=var, width=width, relief="flat",
                             bg=WHITE, fg=TEXT, font=("Microsoft YaHei UI", 9),
                             highlightthickness=1, highlightbackground=LINE,
                             highlightcolor=ACCENT).pack(
                                 side="left", fill="x" if expand else "none",
                                 expand=expand, padx=(4, 0), ipady=3)
                RoundButton(f, text="…", width=3, size=9, padx=6, pady=3,
                            radius=7, parent_bg=BG,
                            command=lambda v=pv: browse(v)).pack(side="left", padx=(4, 0))
                RoundButton(f, text="✕", width=3, size=9, padx=6, pady=3,
                            radius=7, parent_bg=BG,
                            command=lambda idx=i: remove(idx)).pack(side="left", padx=(4, 0))
            add_btn.config(state="normal" if len(rows) < MAX_SHORTCUTS else "disabled")

        def add(name="", path=""):
            if len(rows) < MAX_SHORTCUTS:
                rows.append((tk.StringVar(value=name), tk.StringVar(value=path)))
                draw_rows()

        def remove(idx):
            if 0 <= idx < len(rows):
                rows.pop(idx)
                draw_rows()

        def save():
            items = []
            for nv, pv in rows:
                p = pv.get().strip().strip('"')
                if not p:
                    continue
                p = os.path.normpath(p)
                items.append({"name": nv.get().strip() or short_name(p), "path": p})
                if len(items) >= MAX_SHORTCUTS:
                    break
            self.shortcuts = items
            self.cfg["shortcuts"] = items
            save_config(self.cfg)
            self._rebuild_shortcut_buttons()
            win.destroy()

        bar = tk.Frame(win, bg=BG)
        bar.pack(side="bottom", fill="x", padx=14, pady=(6, 12))
        add_btn = RoundButton(bar, text="+ 添加", command=lambda: add(),
                              size=9, padx=12, pady=3, parent_bg=BG)
        add_btn.pack(side="left")
        RoundButton(bar, text="保存", command=save, style="primary",
                    size=9, padx=16, pady=3, parent_bg=BG).pack(side="right")
        RoundButton(bar, text="取消", command=win.destroy,
                    size=9, padx=12, pady=3,
                    parent_bg=BG).pack(side="right", padx=(0, 6))

        box.pack(side="top", fill="both", expand=True, padx=14, pady=4)
        win.bind("<Return>", lambda e: save())

        for s in self.shortcuts:
            add(s.get("name", ""), s.get("path", ""))
        if not rows:
            draw_rows()
        win.update_idletasks()
        w = 660
        h = max(240, win.winfo_reqheight() + 8)
        x = (win.winfo_screenwidth() - w) // 2
        y = (win.winfo_screenheight() - h) // 2
        win.geometry(f"{w}x{h}+{x}+{y}")

    # ---------------- 面板绘制 ----------------
    def _draw_card_bg(self, w=None, h=None):
        c = self.card
        w = w or (c.winfo_width() or PANEL_W)
        h = h or (c.winfo_height() or PANEL_H)
        c.delete("cardbg")
        round_rect(c, 0, 0, w, h, CARD_R, LINE)
        round_rect(c, 1, 1, w - 1, h - 1, CARD_R - 1, BG)
        c.tag_lower("cardbg")

    def _fit_panel(self):
        if not self.root.winfo_viewable():
            return
        self.root.update_idletasks()
        need = max(220, self.body.winfo_reqheight() + 2 * CARD_PAD)
        if self.root.winfo_height() != need:
            x, y = self.root.winfo_x(), self.root.winfo_y()
            self.root.geometry(f"{PANEL_W}x{need}+{x}+{y}")
            self.root.update_idletasks()
        self._draw_card_bg(self.card.winfo_width() or PANEL_W,
                           self.card.winfo_height() or need)

    def _draw_drop_zone(self, _e=None):
        """拖放区：空态白底 + 浅灰虚线；载入后淡绿底 + 绿虚线 + 扩展名胶囊。"""
        c = getattr(self, "drop_zone", None)
        if c is None:
            return
        w = c.winfo_width() or (PANEL_W - 2 * CARD_PAD)
        h = c.winfo_height() or 92
        c.delete("all")
        if self._dz_file:
            round_rect(c, 1, 1, w - 1, h - 1, CTRL_R, ACCENT_SOFT, tags="dz")
            dash_round_rect(c, 7, 7, w - 7, h - 7, 4, outline=ACCENT, tags="dz")
            ext = (self._dz_ext or "").lstrip(".").upper()[:5]
            cy = h / 2 - 10
            nx0 = 20
            if ext:
                pw = 14 + 7 * len(ext)
                round_rect(c, 20, cy - 9, 20 + pw, cy + 9, 5, ACCENT, tags="dz")
                c.create_text(20 + pw / 2, cy, text=ext, fill=WHITE,
                              font=("Microsoft YaHei UI", 8, "bold"), tags="dz")
                nx0 = 20 + pw + 8
            shown = self._dz_file
            max_chars = max(6, int((w - nx0 - 16) / 7.4))
            if len(shown) > max_chars:
                shown = shown[:max_chars - 1] + "…"
            c.create_text(nx0, cy, text=shown, anchor="w", fill=TEXT,
                          font=("Microsoft YaHei UI", 9, "bold"), tags="dz")
            c.create_text(w / 2, cy + 22,
                          text=self._dz_rec or "继续拖入可换一批 · 点击可重选",
                          fill=SUB, font=("Microsoft YaHei UI", 8), tags="dz")
        else:
            round_rect(c, 1, 1, w - 1, h - 1, CTRL_R, SURFACE, tags="dz")
            dash_round_rect(c, 7, 7, w - 7, h - 7, 4, outline=LINE_HOV, tags="dz")
            c.create_text(w / 2, h / 2 - 10, text="↓  把文件拖到这里",
                          fill=TEXT,
                          font=("Microsoft YaHei UI", 10, "bold"), tags="dz")
            c.create_text(w / 2, h / 2 + 12, text="或点击这里选择文件（可多选）",
                          fill=SUB, font=("Microsoft YaHei UI", 8), tags="dz")

    def set_drop_file(self, name="", rec=""):
        self._dz_file = os.path.basename(name) if name else ""
        self._dz_ext = os.path.splitext(self._dz_file)[1] if self._dz_file else ""
        self._dz_rec = rec
        self._draw_drop_zone()

    def _set_status(self, text):
        n = len(self.queue)
        prefix = f"第 {self.qi+1}/{n} 件 · " if n > 1 and self.has_file() else ""
        self.lbl_status.config(text=(prefix + text) if text else "")
        self.root.after(10, self._fit_panel)

    # ---------------- 文件队列 ----------------
    def has_file(self):
        return bool(self.queue) and self.qi < len(self.queue)

    def _set_actions(self, enabled):
        st = "normal" if enabled else "disabled"
        for b in (self.btn_move, self.btn_copy, self.btn_ren,
                  self.btn_skip, self.btn_restore):
            b.config(state=st)

    def load_current(self):
        if self.qi >= len(self.queue):
            self.clear_current(log=False)
            return
        p = self.queue[self.qi]
        n = len(self.queue)
        try:
            self._mtime = os.path.getmtime(p)
        except OSError:
            self._mtime = datetime.datetime.now().timestamp()
        self._orig_name = os.path.basename(p)
        self._ext = os.path.splitext(p)[1]
        self._set_actions(True)
        self.apply_auto()
        rec = (f"第 {self.qi+1}/{n} 件 · 点击可重选" if n > 1
               else "点击可重选")
        self.set_drop_file(p, rec)
        self._set_status("")
        self._name_end()

    def apply_auto(self):
        """按当前日期设置重算拟名并写入文本框（也会覆盖手工修改）"""
        if not self.has_file():
            return
        self._auto = suggest_name(self._orig_name, self._mtime,
                                  date_on=self.date_on, date_sep=self.date_sep,
                                  date_pos=self.date_pos, date_mode=self.date_mode)
        self.var_name.set(self._auto)
        self._name_end()

    def _name_end(self):
        try:
            self.ent_name.mark_set("insert", "end")
            self.ent_name.see("end")
        except Exception:
            pass

    def clear_current(self, log=True):
        """清空当前待处理文件：只清队列和界面，绝不删磁盘上的文件。"""
        self.queue, self.qi = [], 0
        self._orig_name, self._ext, self._mtime = "", "", 0.0
        self._auto = ""
        self._set_actions(False)
        self.var_name.set("")
        self.set_drop_file("")
        self._set_status("已清空 · 继续拖入下一个文件")
        self._name_end()
        self._fit_panel()
        if log:
            log_action("清空", "清空当前待处理文件")

    def next_file(self):
        if not self.has_file():
            return
        self.qi += 1
        if self.qi >= len(self.queue):
            self.clear_current(log=False)
        else:
            self.load_current()

    def skip_current(self):
        """跳过当前文件，处理下一个（不动磁盘文件）"""
        if not self.has_file():
            return
        log_action("跳过", "未处理", self.queue[self.qi], "")
        self.next_file()

    # ---------------- 日期开关 / 右键菜单项 ----------------
    def _style_date_btn(self):
        if self.date_on:
            self.btn_date.config(text="日期 ✓", bg=ACCENT, fg=WHITE,
                                 activebackground=ACCENT_HOV, activeforeground=WHITE)
        else:
            self.btn_date.config(text="日期 ✗", bg=SURFACE, fg=TEXT,
                                 activebackground="#F2F2F2", activeforeground=TEXT)

    def toggle_date(self):
        self.date_on = not self.date_on
        self.cfg["date_enabled"] = self.date_on
        save_config(self.cfg)
        self._style_date_btn()
        self.apply_auto()

    def _date_mode_from_menu(self):
        self.date_mode = "today" if self.var_today.get() else "mtime"
        self.cfg["date_mode"] = self.date_mode
        save_config(self.cfg)
        self.apply_auto()

    def _date_pos_from_menu(self):
        self.date_pos = "suffix" if self.var_suffix.get() else "prefix"
        self.cfg["date_pos"] = self.date_pos
        save_config(self.cfg)
        self.apply_auto()

    def _top_from_menu(self):
        self.on_top = bool(self.var_top.get())
        self.cfg["always_on_top"] = self.on_top
        save_config(self.cfg)
        self._apply_top(focus=True)

    # ---------------- 窗口：置顶 / 拖动 / 隐藏面板 / 位置 ----------------
    def _enable_taskbar(self):
        self._hwnd_top = None
        try:
            import ctypes
            u = ctypes.PyDLL("user32.dll")
            H = ctypes.c_void_p
            u.GetAncestor.argtypes = [H, ctypes.c_uint]
            u.GetAncestor.restype = H
            u.GetWindowLongW.argtypes = [H, ctypes.c_int]
            u.GetWindowLongW.restype = ctypes.c_long
            u.SetWindowLongW.argtypes = [H, ctypes.c_int, ctypes.c_long]
            u.SetWindowPos.argtypes = [H, H, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            top = u.GetAncestor(H(self.root.winfo_id()), 2)
            if not top:
                return
            self._hwnd_top = int(top)
            st = u.GetWindowLongW(H(self._hwnd_top), -20) & 0xffffffff
            u.SetWindowLongW(H(self._hwnd_top), -20,
                             (st | 0x00040000) & ~0x00000080)
            u.SetWindowPos(H(self._hwnd_top), H(0), 0, 0, 0, 0, 0x0027)
        except Exception:
            self._hwnd_top = None

    def hide_panel(self):
        """关闭按钮：只隐藏面板，不退出程序；Alt+V 或右键菜单「退出程序」才退出。"""
        try:
            self.cfg["win_xy"] = [self.root.winfo_x(), self.root.winfo_y()]
            save_config(self.cfg)
        except Exception:
            pass
        try:
            self.root.withdraw()
        except Exception:
            pass

    def _on_map(self, e=None):
        if e is not None and e.widget is not self.root:
            return
        try:
            self.root.attributes("-transparentcolor", self.trans)
        except Exception:
            pass
        self._fit_panel()
        self._apply_top()

    def show_panel(self):
        x, y = self._home_xy
        self.root.geometry(f"{PANEL_W}x{PANEL_H}+{x}+{y}")
        self.root.deiconify()
        try:
            self.root.attributes("-transparentcolor", self.trans)
        except Exception:
            pass
        self._enable_taskbar()
        self.root.update_idletasks()
        self._mark_shortcut(self.var_dest.get())
        self._fit_panel()
        self._apply_top(focus=True)
        self.root.after(150, lambda: self._apply_top(focus=True))

    def _apply_top(self, focus=False):
        try:
            self.root.attributes("-topmost", self.on_top)
            if self.on_top:
                self.root.lift()
        except Exception:
            pass
        if self.on_top:
            self.btn_top.configure(text="已置顶", bg=ACCENT, fg=WHITE,
                                   activebackground=ACCENT_HOV, activeforeground=WHITE)
        else:
            self.btn_top.configure(text="置顶", bg=SURFACE, fg=TEXT,
                                   activebackground="#F2F2F2", activeforeground=TEXT)
        try:
            self.var_top.set(self.on_top)
        except Exception:
            pass
        if focus:
            try: self.root.focus_force()
            except Exception: pass

    def _bring_front(self, _e=None):
        try:
            if self.on_top:
                self.root.attributes("-topmost", True)
            self.root.lift()
        except Exception:
            pass

    def toggle_top(self):
        self.on_top = not self.on_top
        self.cfg["always_on_top"] = self.on_top
        save_config(self.cfg)
        self._apply_top(focus=True)

    def reset_position(self):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        h = self.root.winfo_height() or PANEL_H
        self._home_xy = (sw - PANEL_W - WIN_MARGIN,
                         max(WIN_MARGIN, (sh - h) // 2))
        x, y = self._home_xy
        self.root.geometry(f"{PANEL_W}x{h}+{x}+{y}")
        self._draw_card_bg(PANEL_W, h)
        self._apply_top(focus=True)

    def popup_menu(self, e):
        w = e.widget
        if isinstance(w, (tk.Text, tk.Entry, ttk.Combobox)):
            return
        self._rebuild_shortcut_menu()
        try: self.menu.tk_popup(e.x_root, e.y_root)
        finally: self.menu.grab_release()

    def start_move(self, e):
        self._dx, self._dy = e.x, e.y
        self._bring_front()

    def do_move(self, e):
        x, y = e.x_root - self._dx, e.y_root - self._dy
        try: self.root.geometry(f"+{x}+{y}")
        except Exception: pass

    def quit_app(self):
        try:
            self.cfg["win_xy"] = [self.root.winfo_x(), self.root.winfo_y()]
        except Exception:
            pass
        self.cfg["folders"] = self.folders[:10]
        self.cfg["shortcuts"] = self.shortcuts
        self.cfg["always_on_top"] = self.on_top
        self.cfg["date_enabled"] = self.date_on
        self.cfg["date_pos"] = self.date_pos
        self.cfg["date_mode"] = self.date_mode
        self.cfg["date_sep"] = self.date_sep
        save_config(self.cfg)
        self._stop_hotkey()
        self.root.destroy()

    # ---------------- 文件载入 ----------------
    def pick_files(self):
        was_top = self.on_top
        if was_top:
            try: self.root.attributes("-topmost", False)
            except Exception: pass
        try:
            files = filedialog.askopenfilenames(
                title="选择要命名的文件", initialdir=TOP_DIR)
        finally:
            if was_top:
                try: self.root.attributes("-topmost", True)
                except Exception: pass
        if not files:
            return
        self.queue, self.qi = list(files), 0
        self._bring_front()
        self.load_current()

    def _parse_drop(self, e):
        paths = [p.strip("{}") for p in self.root.splitlist(e.data)]
        items = [p for p in paths if p and os.path.exists(p)]
        if not items:
            return []
        now = datetime.datetime.now().timestamp()
        key = tuple(items)
        if key == getattr(self, "_last_drop_key", None) and now - getattr(self, "_last_drop_at", 0) < 0.8:
            return []
        self._last_drop_key, self._last_drop_at = key, now
        return items

    def on_drop(self, e):
        items = self._parse_drop(e)
        files = [p for p in items if not os.path.isdir(p)]
        if not files:
            return
        self.queue, self.qi = files, 0
        self._bring_front()
        try: self.root.focus_force()
        except Exception: pass
        self.load_current()

    # ---------------- 目标夹 / 归档动作 ----------------
    def browse(self):
        d = filedialog.askdirectory(initialdir=self.var_dest.get() or TOP_DIR)
        if d:
            d = os.path.normpath(d)
            self.var_dest.set(d)
            self._mark_shortcut(d)
            if d not in self.folders:
                self.folders.insert(0, d)
                self.folders = self.folders[:10]
                self.cmb_dest["values"] = self.folders

    def remember_dest(self):
        d = self.var_dest.get().strip()
        if d and d in self.folders:
            self.folders.remove(d)
        if d:
            self.folders.insert(0, d)
            self.folders = self.folders[:10]
            self.cmb_dest["values"] = self.folders
        return d

    def open_dest(self):
        d = self.var_dest.get()
        if os.path.isdir(d):
            os.startfile(d)

    def open_log(self):
        if os.path.isfile(LOG_PATH):
            os.startfile(LOG_PATH)

    def _clean_base(self, src):
        """拟名去掉首尾空白和非法字符；空了就回退到原文件名（不含扩展名）"""
        base = self.var_name.get().strip()
        base = re.sub(r'[\\/:*?"<>|]', "", base).strip().strip(".")
        if not base:
            base = os.path.splitext(os.path.basename(src))[0]
        return base

    def _target_path(self, folder, src):
        base = self._clean_base(src)
        dst = os.path.join(folder, base + self._ext)
        i = 2
        while os.path.exists(dst):
            dst = os.path.join(folder, f"{base}_{i}{self._ext}")
            i += 1
        return dst

    def _rename_target(self, src):
        """仅命名：在源目录内算目标路径，不能把 src 自己当成撞名文件。"""
        folder = os.path.dirname(os.path.abspath(src))
        base = self._clean_base(src)
        dst = os.path.join(folder, base + self._ext)
        if os.path.abspath(dst) == os.path.abspath(src):
            return src
        i = 2
        while (os.path.exists(dst) and
               os.path.normcase(os.path.abspath(dst)) != os.path.normcase(os.path.abspath(src))):
            dst = os.path.join(folder, f"{base}_{i}{self._ext}")
            i += 1
        return dst

    def _finish_one(self, action, src, dst):
        with open(UNDO_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps({"action": action, "src": src, "dst": dst},
                               ensure_ascii=False) + "\n")
        log_action({"move": "移动", "copy": "复制", "rename": "仅命名"}.get(action, action),
                   "成功", src, dst)
        self.next_file()

    def do_move_file(self):
        if not self.has_file():
            messagebox.showinfo("没有待处理文件", "请先拖入文件。"); return
        src = self.queue[self.qi]
        folder = self.remember_dest()
        if not os.path.isdir(folder):
            messagebox.showwarning("目标文件夹不存在", folder); return
        dst = self._target_path(folder, src)
        try:
            shutil.move(src, dst)
        except Exception as ex:
            log_action("移动", "失败：" + str(ex), src, dst)
            messagebox.showerror("移动失败", str(ex)); return
        self._finish_one("move", src, dst)

    def do_copy_file(self):
        if not self.has_file():
            messagebox.showinfo("没有待处理文件", "请先拖入文件。"); return
        src = self.queue[self.qi]
        folder = self.remember_dest()
        if not os.path.isdir(folder):
            messagebox.showwarning("目标文件夹不存在", folder); return
        dst = self._target_path(folder, src)
        try:
            shutil.copy2(src, dst)
        except Exception as ex:
            log_action("复制", "失败：" + str(ex), src, dst)
            messagebox.showerror("复制失败", str(ex)); return
        self._finish_one("copy", src, dst)

    def do_rename_only(self):
        if not self.has_file():
            messagebox.showinfo("没有待处理文件", "请先拖入文件。"); return
        src = self.queue[self.qi]
        if not os.path.exists(src):
            messagebox.showwarning("源文件不存在", src); return
        dst = self._rename_target(src)
        if os.path.abspath(dst) == os.path.abspath(src):
            log_action("仅命名", "文件名未变化，已跳过", src, src)
            self.next_file()
            return
        try:
            os.rename(src, dst)
        except Exception as ex:
            log_action("仅命名", "失败：" + str(ex), src, dst)
            messagebox.showerror("仅命名失败", str(ex)); return
        self._finish_one("rename", src, dst)

    def undo_last(self):
        try:
            with open(UNDO_PATH, encoding="utf-8") as f:
                lines = [l for l in f.read().splitlines() if l.strip()]
        except FileNotFoundError:
            lines = []
        if not lines:
            messagebox.showinfo("撤销", "没有可撤销的归档记录。"); return
        try:
            rec = json.loads(lines[-1])
            src, dst, action = rec["src"], rec["dst"], rec["action"]
        except Exception:
            messagebox.showwarning("撤销", "撤销记录损坏，无法读取。"); return
        try:
            if action in ("move", "rename"):
                if os.path.exists(dst):
                    back = src if not os.path.exists(src) else dst + ".撤销"
                    shutil.move(dst, back)
            else:
                if os.path.exists(dst):
                    os.remove(dst)
            lines.pop()
            with open(UNDO_PATH, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + ("\n" if lines else ""))
            label = {"move": "移动还原", "rename": "改名还原"}.get(action, "删除副本")
            log_action("撤销", "成功（%s）" % label, "", dst)
            messagebox.showinfo("撤销成功", f"已撤销：\n{os.path.basename(dst)}")
        except Exception as ex:
            log_action("撤销", "失败：" + str(ex), "", dst)
            messagebox.showerror("撤销失败", str(ex))


# ---------------- 启动 ----------------
_SMOKE = "--smoke" in sys.argv    # 隐藏自检：只构建界面并计耗时，不显示窗口

if __name__ == "__main__":
    import time
    _t0 = time.time()
    # 单实例：用命名事件判断是否已有实例；已有时只负责把旧面板叫出来然后退出
    _WAKE_EV = None
    try:
        import ctypes
        _k = ctypes.WinDLL("kernel32", use_last_error=True)
        _k.CreateEventW.restype = ctypes.c_void_p
        _k.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_wchar_p]
        _k.SetEvent.argtypes = [ctypes.c_void_p]
        _WAKE_EV = _k.CreateEventW(None, 1, 0, "Local\\FileNamerSlimWake")
        if ctypes.get_last_error() == 183:    # ERROR_ALREADY_EXISTS
            _k.SetEvent(_WAKE_EV)
            sys.exit(0)
    except SystemExit:
        raise
    except Exception:
        _WAKE_EV = None
    root = BASE()
    root.withdraw()
    root.update_idletasks()
    if _SMOKE:
        App.show_panel = lambda self: None
    app = App(root)
    if _WAKE_EV and not _SMOKE:
        app._start_wake(_WAKE_EV)
    if _SMOKE:
        root.update()
        _cost = time.time() - _t0
        try:
            _dnd = bool(root.tk.call("info", "commands", "::tkdnd::drop_target"))
        except Exception:
            _dnd = False
        try:
            import tempfile
            with open(os.path.join(tempfile.gettempdir(), "fnamer_slim_smoke.txt"),
                      "w", encoding="utf-8") as f:
                f.write("%.3f\ndnd=%d\n" % (_cost, 1 if _dnd else 0))
        except Exception:
            pass
        try:
            root.destroy()
        except Exception:
            pass
        sys.exit(0)
    root.mainloop()
