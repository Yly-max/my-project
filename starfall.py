# -*- coding: utf-8 -*-
"""
STARFALL · 星陨 —— 精美 2D 纵版弹幕射击 (pygame)
================================================
* 纯程序化生成：贴图、光效、音效全部用代码绘制，无需任何外部素材
* 粒子系统 / 加性辉光 / 屏幕震动 / 命中停顿 / 慢镜头
* 波次关卡 + 多阶段 BOSS（螺旋弹、环形弹、激光束、召唤）
* 六种敌人、四种道具、连击评分、擦弹系统、护盾/炸弹
* 标题、帮助、暂停、结算界面与最高分存档

运行:  python starfall.py
自检:  python starfall.py --selftest
操作:  方向键/WASD 移动 · Z/空格/J 射击 · Shift 低速精准 · X/K 炸弹
       Esc 暂停 · Enter 确认 · M 静音 · F 全屏
"""
import os
import sys
import math
import random
import json
from array import array

SELFTEST = "--selftest" in sys.argv
if SELFTEST:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
from pygame.math import Vector2

# ----------------------------------------------------------------------------
# pygame / pygame-ce 兼容层（两者 API 略有差异）
# ----------------------------------------------------------------------------
_IMG_TOBYTES = getattr(pygame.image, "tobytes", None)
_IMG_FROMBYTES = getattr(pygame.image, "frombytes", None)


def _img_to_bytes(s):
    """Surface → RGBA 原始字节（新版用 tobytes，旧版回退 tostring）。"""
    if _IMG_TOBYTES is not None:
        return _IMG_TOBYTES(s, "RGBA", False)
    return pygame.image.tostring(s, "RGBA", False)


def _img_from_bytes(buf, size):
    """RGBA 原始字节 → Surface。"""
    if _IMG_FROMBYTES is not None:
        return _IMG_FROMBYTES(bytes(buf), size, "RGBA")
    return pygame.image.fromstring(bytes(buf), size, "RGBA")

# ----------------------------------------------------------------------------
# 基本配置
# ----------------------------------------------------------------------------
W, H = 900, 1600          # 逻辑分辨率
FPS = 60
GAME_TITLE = "STARFALL"
GAME_SUB = "星 陨 · 深 空 突 围"

C_BG = (6, 9, 24)
C_PANEL = (16, 22, 50)
C_TEXT = (232, 240, 255)
C_DIM = (138, 154, 190)
C_CYAN = (86, 226, 255)
C_BLUE = (96, 146, 255)
C_MAGENTA = (255, 92, 214)
C_GOLD = (255, 205, 92)
C_RED = (255, 84, 96)
C_GREEN = (108, 255, 168)
C_ORANGE = (255, 158, 72)
C_PURPLE = (176, 122, 255)
C_WHITE = (255, 255, 255)

# (中文名, 英文名, 敌人射速系数, 分数系数, 敌人血量系数)
DIFFS = [
    ("轻松", "EASY", 0.75, 0.8, 0.85),
    ("标准", "NORMAL", 1.0, 1.0, 1.0),
    ("残酷", "HARD", 1.3, 1.35, 1.3),
]

# ----------------------------------------------------------------------------
# 小工具
# ----------------------------------------------------------------------------


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def lerp(a, b, t):
    return a + (b - a) * t


def rr(a, b):
    return a + random.random() * (b - a)


def pick(seq):
    return random.choice(seq)


def fmt(n):
    return f"{int(n):,}"


def dirv(ang):
    return Vector2(math.cos(ang), math.sin(ang))


def tint(color, f):
    """把颜色按系数缩放（用于淡出/发光）。"""
    return (clamp(int(color[0] * f), 0, 255),
            clamp(int(color[1] * f), 0, 255),
            clamp(int(color[2] * f), 0, 255))


def mix(a, b, t):
    return (int(lerp(a[0], b[0], t)),
            int(lerp(a[1], b[1], t)),
            int(lerp(a[2], b[2], t)))


def surf_from_rgba(size, buf):
    return _img_from_bytes(buf, size)


# ----------------------------------------------------------------------------
# 字体（优先中文字体）
# ----------------------------------------------------------------------------


def _font_paths():
    windir = os.environ.get("WINDIR", r"C:\Windows")
    fd = os.path.join(windir, "Fonts")
    reg = bold = None
    for name in ("msyh.ttc", "msyh.ttf", "simhei.ttf", "simfang.ttf",
                 "Deng.ttf", "simsun.ttc"):
        p = os.path.join(fd, name)
        if os.path.exists(p):
            reg = p
            break
    for name in ("msyhbd.ttc", "msyhbd.ttf", "simhei.ttf", "msyhl.ttc"):
        p = os.path.join(fd, name)
        if os.path.exists(p):
            bold = p
            break
    if reg is None:
        for n in ("microsoftyahei", "simhei", "dengxian", "arialunic"):
            p = pygame.font.match_font(n)
            if p:
                reg = p
                break
    return reg, (bold or reg)


_REG_PATH, _BOLD_PATH = (None, None)
_FONTS = {}


def get_font(size, bold=False):
    global _REG_PATH, _BOLD_PATH
    if _REG_PATH is None and not _FONTS:
        _REG_PATH, _BOLD_PATH = _font_paths()
    key = (int(size), bool(bold))
    if key not in _FONTS:
        path = _BOLD_PATH if bold else _REG_PATH
        try:
            _FONTS[key] = pygame.font.Font(path, int(size))
        except Exception:
            _FONTS[key] = pygame.font.Font(None, int(size))
    return _FONTS[key]


_TEXT_CACHE = {}


def render_text(txt, size, color=C_TEXT, bold=False):
    key = (str(txt), int(size), (int(color[0]), int(color[1]),
                                 int(color[2])), bool(bold))
    img = _TEXT_CACHE.get(key)
    if img is None:
        if len(_TEXT_CACHE) > 600:
            _TEXT_CACHE.clear()
        img = get_font(size, bold).render(key[0], True, key[2])
        _TEXT_CACHE[key] = img
    return img


def draw_text(surf, txt, pos, size, color=C_TEXT, align="center",
              bold=False, shadow=True):
    img = render_text(txt, size, color, bold)
    r = img.get_rect()
    if align == "center":
        r.midtop = (pos[0], pos[1]) if isinstance(pos, tuple) else pos
        r.center = (pos[0], pos[1])
    elif align == "left":
        r.topleft = pos
    else:
        r.topright = pos
    if shadow:
        sh = render_text(txt, size, (0, 0, 0), bold)
        surf.blit(sh, (r.x + 2, r.y + 2))
    surf.blit(img, r)
    return r


def draw_tri(surf, pos, size, color, direction=1):
    """画一个三角形指示箭头（字体里没有 ▶ 字形）。"""
    x, y = pos
    a = size * 0.55
    if direction > 0:
        pts = [(x - a, y - size), (x - a, y + size), (x + a * 1.3, y)]
    else:
        pts = [(x + a, y - size), (x + a, y + size), (x - a * 1.3, y)]
    pygame.draw.polygon(surf, tint(color, 0.5), [(px + 2, py + 2)
                                                for px, py in pts])
    pygame.draw.polygon(surf, color, pts)


def blur_surface(s, factor=5):
    """用缩小再放大的方式伪造高斯模糊（用于文字辉光）。"""
    w, h = s.get_size()
    sw, sh = max(1, w // factor), max(1, h // factor)
    small = pygame.transform.smoothscale(s, (sw, sh))
    return pygame.transform.smoothscale(small, (w, h))


_GLOW_TEXT_CACHE = {}


def glow_text(txt, size, color=C_TEXT, bold=True, halo=None):
    """带辉光的文字表面（结果可被调用方 set_alpha）。"""
    halo = halo or color
    key = (str(txt), int(size), tuple(color), bool(bold), tuple(halo))
    cached = _GLOW_TEXT_CACHE.get(key)
    if cached is not None:
        return cached
    if len(_GLOW_TEXT_CACHE) > 120:
        _GLOW_TEXT_CACHE.clear()
    base = render_text(txt, size, color, bold)
    halo_img = render_text(txt, size, halo, bold).copy()
    halo_img.set_alpha(120)
    out = pygame.Surface(halo_img.get_size(), pygame.SRCALPHA)
    out.blit(blur_surface(halo_img, 4), (0, 0))
    out.blit(blur_surface(halo_img, 8), (0, 0))
    out.blit(base, (0, 0))
    _GLOW_TEXT_CACHE[key] = out
    return out


# ----------------------------------------------------------------------------
# 程序化音效（不依赖 numpy）
# ----------------------------------------------------------------------------
SR = 44100


def _render(dur, fn, vol=0.4, atk=0.004, dec=4.0):
    n = max(1, int(dur * SR))
    out = array("h")
    for i in range(n):
        t = i / SR
        env = math.exp(-dec * t)
        if t < atk:
            env *= t / atk
        v = fn(t) * env * vol
        out.append(int(clamp(v, -1.0, 1.0) * 32767))
    return out


def _sine(f0, f1=None, curve=1.0):
    f1 = f0 if f1 is None else f1

    def fn(t):
        k = t  # 线性扫频
        f = lerp(f0, f1, min(1.0, k * curve if curve else k))
        return math.sin(2 * math.pi * f * t)
    return fn


def _sweep(f0, f1):
    def fn(t):
        f = lerp(f0, f1, t)
        phase = 2 * math.pi * (f0 * t + (f1 - f0) * t * t / 2)
        _ = f
        return math.sin(phase)
    return fn


def _square(f0, f1=None):
    f1 = f0 if f1 is None else f1

    def fn(t):
        f = lerp(f0, f1, min(1.0, t * 6))
        return 1.0 if math.sin(2 * math.pi * f * t) > 0 else -1.0
    return fn


def _saw(f0, f1=None):
    f1 = f0 if f1 is None else f1

    def fn(t):
        f = lerp(f0, f1, min(1.0, t * 4))
        p = (f * t) % 1.0
        return 2.0 * p - 1.0
    return fn


def _noise(lowpass=0.0, seed=0):
    rng = random.Random(seed)
    y = 0.0

    def fn(t):
        nonlocal y
        x = rng.uniform(-1, 1)
        if lowpass:
            y += lowpass * (x - y)
            return y * 2.0
        return x
    return fn


def _mix_arrays(*arrs):
    n = max(len(a) for a in arrs)
    out = array("h", bytes(2 * n))
    for a in arrs:
        for i, v in enumerate(a):
            s = out[i] + v
            out[i] = clamp(s, -32767, 32767)
    return out


def _to_sound(mono, channels=2):
    buf = array("h")
    if channels == 2:
        for v in mono:
            buf.append(v)
            buf.append(v)
    else:
        buf = mono
    return pygame.mixer.Sound(buffer=buf.tobytes())


class Audio:
    def __init__(self):
        self.ok = False
        self.muted = False
        self.snds = {}
        try:
            pygame.mixer.pre_init(SR, -16, 2, 512)
            pygame.mixer.init()
            self.ok = pygame.mixer.get_init() is not None
        except pygame.error:
            self.ok = False
        if self.ok:
            pygame.mixer.set_num_channels(24)
            self._build()

    def _build(self):
        s = self.snds
        s["shoot"] = _to_sound(_mix_arrays(
            _render(0.09, _square(1150, 420), 0.16, 0.002, 26),
            _render(0.07, _sine(2200, 900), 0.10, 0.002, 30)))
        s["shoot2"] = _to_sound(_render(0.13, _square(760, 260), 0.18, 0.003, 18))
        s["hit"] = _to_sound(_render(0.06, _noise(0.5, 1), 0.22, 0.001, 60))
        s["boom"] = _to_sound(_mix_arrays(
            _render(0.45, _noise(0.12, 2), 0.5, 0.003, 7),
            _render(0.45, _sweep(220, 40), 0.3, 0.003, 6),
            _render(0.25, _noise(0.9, 3), 0.3, 0.002, 14)))
        s["bigboom"] = _to_sound(_mix_arrays(
            _render(1.0, _noise(0.10, 4), 0.55, 0.004, 4),
            _render(1.0, _sweep(180, 28), 0.45, 0.004, 3.4),
            _render(0.6, _noise(0.8, 5), 0.35, 0.002, 8)))
        s["power"] = _to_sound(_mix_arrays(
            _render(0.16, _sine(660), 0.2, 0.004, 12),
            _render(0.20, _sine(880), 0.2, 0.02, 10),
            _render(0.26, _sine(1320), 0.18, 0.04, 8)))
        s["bomb"] = _to_sound(_mix_arrays(
            _render(0.9, _sweep(420, 30), 0.5, 0.004, 3.2),
            _render(0.7, _noise(0.18, 6), 0.4, 0.004, 5)))
        s["warn"] = _to_sound(_mix_arrays(
            _render(0.34, _saw(520), 0.24, 0.01, 6),
            _render(0.34, _sine(260), 0.2, 0.01, 6)))
        s["hurt"] = _to_sound(_mix_arrays(
            _render(0.4, _saw(560, 110), 0.3, 0.003, 7),
            _render(0.3, _noise(0.4, 7), 0.25, 0.003, 9)))
        s["ui"] = _to_sound(_render(0.07, _sine(760), 0.16, 0.003, 30))
        s["ui2"] = _to_sound(_render(0.10, _sine(1180), 0.14, 0.003, 24))
        s["graze"] = _to_sound(_render(0.05, _sine(2600), 0.07, 0.002, 40))
        s["laser"] = _to_sound(_render(0.6, _saw(1600, 500), 0.16, 0.02, 4))
        s["clear"] = _to_sound(_mix_arrays(
            _render(0.3, _sine(880), 0.18, 0.01, 8),
            _render(0.45, _sine(1320), 0.16, 0.03, 6)))

    def play(self, name, vol=1.0, loops=0):
        if not self.ok or self.muted:
            return
        snd = self.snds.get(name)
        if snd is None:
            return
        try:
            ch = snd.play(loops)
            if ch and vol != 1.0:
                ch.set_volume(clamp(vol, 0.0, 1.0))
        except pygame.error:
            pass

    def toggle(self):
        self.muted = not self.muted
        if self.ok:
            for snd in self.snds.values():
                snd.set_volume(0.0 if self.muted else 1.0)
        return self.muted


# ----------------------------------------------------------------------------
# 辉光表面缓存（加性混合时 RGB 已烘焙强度，alpha 恒为 255）
# ----------------------------------------------------------------------------
_GLOW_CACHE = {}
_SNAP = (3, 4, 6, 8, 12, 16, 24, 32, 40, 48, 64, 80, 96, 120, 160, 220, 300)


def _snap(r):
    best = _SNAP[0]
    for s in _SNAP:
        if abs(s - r) < abs(best - r):
            best = s
    return best


def qcolor(c):
    """把颜色量化到 16 级网格，避免辉光缓存爆炸。"""
    return (min(255, (int(c[0]) + 8) // 16 * 16),
            min(255, (int(c[1]) + 8) // 16 * 16),
            min(255, (int(c[2]) + 8) // 16 * 16))


def aglow(radius, color, power=2.4):
    """加性辉光（用于 BLEND_RGBA_ADD 混合）。"""
    radius = _snap(radius)
    color = qcolor(color)
    key = ("a", radius, color, power)
    g = _GLOW_CACHE.get(key)
    if g is None:
        d = radius * 2
        buf = bytearray(d * d * 4)
        c = radius - 0.5
        r2 = float(radius) ** 2
        cr, cg, cb = color
        for y in range(d):
            dy2 = (y - c) ** 2
            for x in range(d):
                dist2 = (x - c) ** 2 + dy2
                if dist2 >= r2:
                    continue
                t = 1.0 - math.sqrt(dist2) / radius
                a = t ** power
                i = (y * d + x) * 4
                buf[i] = int(cr * a)
                buf[i + 1] = int(cg * a)
                buf[i + 2] = int(cb * a)
                buf[i + 3] = 255
        g = surf_from_rgba((d, d), buf)
        _GLOW_CACHE[key] = g
    return g


def sglow(radius, color, power=2.4):
    """普通 alpha 辉光。"""
    radius = _snap(radius)
    color = qcolor(color)
    key = ("s", radius, color, power)
    g = _GLOW_CACHE.get(key)
    if g is None:
        d = radius * 2
        buf = bytearray(d * d * 4)
        c = radius - 0.5
        r2 = float(radius) ** 2
        cr, cg, cb = color
        for y in range(d):
            dy2 = (y - c) ** 2
            for x in range(d):
                dist2 = (x - c) ** 2 + dy2
                if dist2 >= r2:
                    continue
                t = 1.0 - math.sqrt(dist2) / radius
                a = int(255 * (t ** power))
                i = (y * d + x) * 4
                buf[i] = cr
                buf[i + 1] = cg
                buf[i + 2] = cb
                buf[i + 3] = a
        g = surf_from_rgba((d, d), buf)
        _GLOW_CACHE[key] = g
    return g


def add_glow(surf, pos, radius, color, power=2.4, alpha_mul=1.0):
    """向表面加性叠加一个辉光。"""
    radius, color = _snap(radius), qcolor(color)
    g = aglow(radius, color, power)
    if alpha_mul != 1.0:
        m = int(clamp(alpha_mul, 0.0, 1.0) * 255)
        key = ("m", radius, color, power, m)
        gg = _GLOW_CACHE.get(key)
        if gg is None:
            gg = g.copy()
            gg.fill((m, m, m, 255), special_flags=pygame.BLEND_RGBA_MULT)
            _GLOW_CACHE[key] = gg
        g = gg
    surf.blit(g, g.get_rect(center=pos), special_flags=pygame.BLEND_RGBA_ADD)


def white_version(s):
    """保留 alpha、把 RGB 全部置白，用于受击闪白。"""
    buf = bytearray(_img_to_bytes(s))
    for i in range(0, len(buf), 4):
        buf[i] = buf[i + 1] = buf[i + 2] = 255
    return surf_from_rgba(s.get_size(), buf)


def dark_version(s, f=0.4):
    buf = bytearray(_img_to_bytes(s))
    for i in range(0, len(buf), 4):
        buf[i] = int(buf[i] * f)
        buf[i + 1] = int(buf[i + 1] * f)
        buf[i + 2] = int(buf[i + 2] * f)
    return surf_from_rgba(s.get_size(), buf)


# ----------------------------------------------------------------------------
# 程序化精灵
# ----------------------------------------------------------------------------
def _poly(s, pts, color, width=0, outline=None, ow=2):
    pygame.draw.polygon(s, color, pts, width)
    if outline:
        n = len(pts)
        for i in range(n):
            pygame.draw.line(s, outline, pts[i], pts[(i + 1) % n], ow)


def make_player_ship():
    s = pygame.Surface((76, 76), pygame.SRCALPHA)
    dark = (18, 30, 60)
    hull = (206, 232, 255)
    hull2 = (120, 170, 235)
    # 机翼
    _poly(s, [(4, 66), (28, 40), (30, 56), (16, 70)], hull2, outline=dark, ow=2)
    _poly(s, [(72, 66), (48, 40), (46, 56), (60, 70)], hull2, outline=dark, ow=2)
    # 机身
    _poly(s, [(38, 3), (50, 54), (38, 46), (26, 54)], hull, outline=dark, ow=2)
    # 座舱
    pygame.draw.ellipse(s, (34, 210, 255), (32, 20, 12, 20))
    pygame.draw.ellipse(s, (200, 250, 255), (34, 23, 6, 10))
    # 引擎口
    pygame.draw.rect(s, (40, 60, 110), (30, 54, 6, 8))
    pygame.draw.rect(s, (40, 60, 110), (40, 54, 6, 8))
    # 武器口
    pygame.draw.rect(s, (86, 226, 255), (24, 44, 5, 12))
    pygame.draw.rect(s, (86, 226, 255), (47, 44, 5, 12))
    return s


def make_weaver():
    s = pygame.Surface((56, 56), pygame.SRCALPHA)
    dark = (8, 32, 40)
    body = (56, 210, 220)
    body2 = (24, 130, 160)
    # 朝下的箭形
    _poly(s, [(28, 54), (6, 14), (20, 20), (28, 6), (36, 20), (50, 14)],
          body, outline=dark, ow=2)
    _poly(s, [(28, 44), (16, 22), (28, 28), (40, 22)], body2)
    pygame.draw.ellipse(s, (240, 255, 255), (23, 30, 10, 8))
    return s


def make_diver():
    s = pygame.Surface((56, 56), pygame.SRCALPHA)
    dark = (46, 22, 6)
    body = (255, 158, 72)
    body2 = (190, 88, 30)
    _poly(s, [(28, 54), (8, 8), (28, 22), (48, 8)], body, outline=dark, ow=2)
    _poly(s, [(28, 46), (18, 18), (28, 28), (38, 18)], body2)
    pygame.draw.circle(s, (255, 245, 210), (28, 34), 5)
    return s


def make_turret():
    s = pygame.Surface((64, 64), pygame.SRCALPHA)
    dark = (30, 14, 46)
    body = (176, 122, 255)
    body2 = (110, 66, 190)
    pts = [(32, 4), (56, 18), (56, 46), (32, 60), (8, 46), (8, 18)]
    _poly(s, pts, body, outline=dark, ow=3)
    pygame.draw.circle(s, body2, (32, 32), 16)
    pygame.draw.circle(s, dark, (32, 32), 16, 3)
    pygame.draw.circle(s, (230, 215, 255), (32, 32), 7)
    return s


def make_mine():
    s = pygame.Surface((56, 56), pygame.SRCALPHA)
    dark = (50, 8, 14)
    body = (255, 84, 96)
    for i in range(8):
        a = i * math.pi / 4
        p1 = (28 + math.cos(a) * 14, 28 + math.sin(a) * 14)
        p2 = (28 + math.cos(a) * 26, 28 + math.sin(a) * 26)
        pygame.draw.line(s, body, p1, p2, 5)
        pygame.draw.circle(s, body, (int(p2[0]), int(p2[1])), 4)
    pygame.draw.circle(s, body, (28, 28), 16)
    pygame.draw.circle(s, dark, (28, 28), 16, 3)
    pygame.draw.circle(s, (255, 230, 230), (28, 28), 7)
    return s


def make_spinner():
    s = pygame.Surface((60, 60), pygame.SRCALPHA)
    dark = (46, 8, 40)
    body = (255, 92, 214)
    body2 = (180, 40, 150)
    _poly(s, [(30, 2), (56, 30), (30, 58), (4, 30)], body, outline=dark, ow=3)
    _poly(s, [(30, 14), (46, 30), (30, 46), (14, 30)], body2)
    pygame.draw.circle(s, (255, 240, 252), (30, 30), 6)
    return s


def make_splitter():
    s = pygame.Surface((84, 84), pygame.SRCALPHA)
    dark = (8, 40, 26)
    body = (108, 255, 168)
    body2 = (40, 170, 110)
    pts = [(42, 4), (74, 22), (74, 62), (42, 80), (10, 62), (10, 22)]
    _poly(s, pts, body2, outline=dark, ow=3)
    pts2 = [(42, 16), (64, 28), (64, 56), (42, 68), (20, 56), (20, 28)]
    _poly(s, pts2, body)
    pygame.draw.circle(s, (235, 255, 245), (42, 42), 11)
    pygame.draw.circle(s, (12, 60, 40), (42, 42), 11, 3)
    return s


def make_swarm():
    s = pygame.Surface((34, 34), pygame.SRCALPHA)
    _poly(s, [(17, 32), (3, 6), (17, 13), (31, 6)], (140, 255, 210),
          outline=(6, 40, 30), ow=2)
    return s


def make_sniper():
    s = pygame.Surface((56, 60), pygame.SRCALPHA)
    dark = (72, 50, 8)
    body = (255, 205, 92)
    body2 = (196, 142, 36)
    # 侧翼
    _poly(s, [(4, 16), (22, 24), (20, 42), (6, 34)], body2, outline=dark, ow=2)
    _poly(s, [(52, 16), (34, 24), (36, 42), (50, 34)], body2, outline=dark, ow=2)
    # 朝下的长枪管
    _poly(s, [(23, 8), (33, 8), (31, 58), (25, 58)], body, outline=dark, ow=2)
    pygame.draw.circle(s, (255, 250, 235), (28, 20), 6)
    pygame.draw.circle(s, dark, (28, 20), 6, 2)
    return s


def make_jumper():
    s = pygame.Surface((54, 54), pygame.SRCALPHA)
    dark = (44, 10, 62)
    body = (206, 110, 255)
    body2 = (132, 58, 190)
    _poly(s, [(27, 2), (50, 27), (27, 52), (4, 27)], body, outline=dark, ow=3)
    _poly(s, [(27, 13), (39, 27), (27, 41), (15, 27)], body2)
    pygame.draw.circle(s, (250, 240, 255), (27, 27), 5)
    for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        pygame.draw.line(s, dark, (27 + dx * 13, 27 + dy * 13),
                         (27 + dx * 21, 27 + dy * 21), 3)
    return s


def make_beamdrone():
    s = pygame.Surface((60, 60), pygame.SRCALPHA)
    dark = (66, 10, 34)
    body = (255, 108, 152)
    body2 = (182, 46, 96)
    pts = [(30, 4), (52, 17), (52, 43), (30, 56), (8, 43), (8, 17)]
    _poly(s, pts, body2, outline=dark, ow=3)
    pygame.draw.circle(s, (24, 8, 26), (30, 30), 13)
    pygame.draw.circle(s, body, (30, 30), 13, 3)
    pygame.draw.circle(s, (255, 242, 248), (30, 30), 6)
    # 两侧聚焦镜
    pygame.draw.rect(s, body, (0, 24, 9, 12), border_radius=3)
    pygame.draw.rect(s, body, (51, 24, 9, 12), border_radius=3)
    return s


def make_bullet(kind="bolt", color=C_CYAN, size=1.0):
    if kind == "bolt":
        w, h = int(20 * size), int(34 * size)
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(s, color, (w // 2 - 3, 2, 6, h - 4),
                         border_radius=3)
        pygame.draw.rect(s, (255, 255, 255), (w // 2 - 1, 4, 2, h - 8))
        return s
    if kind == "missile":
        s = pygame.Surface((26, 34), pygame.SRCALPHA)
        _poly(s, [(13, 0), (20, 14), (20, 30), (6, 30), (6, 14)],
              (220, 236, 255), outline=(30, 44, 80), ow=2)
        pygame.draw.circle(s, C_GOLD, (13, 18), 5)
        return s
    # 敌弹
    r = int(9 * size)
    s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    pygame.draw.circle(s, color, (r, r), r)
    pygame.draw.circle(s, (255, 255, 255), (r, r), max(2, r // 2))
    pygame.draw.circle(s, color, (r, r), r, 2)
    return s


def make_powerup(kind, color, letter):
    s = pygame.Surface((44, 44), pygame.SRCALPHA)
    pygame.draw.rect(s, tint(color, 0.35), (3, 3, 38, 38), border_radius=10)
    pygame.draw.rect(s, color, (3, 3, 38, 38), 3, border_radius=10)
    pygame.draw.rect(s, (255, 255, 255), (9, 9, 26, 26), 2, border_radius=6)
    img = render_text(letter, 22, color, True)
    s.blit(img, img.get_rect(center=(22, 24)))
    return s


SPRITES = {}


def build_sprites():
    SPRITES["player"] = make_player_ship()
    SPRITES["player_w"] = white_version(SPRITES["player"])
    for name, fn in (("weaver", make_weaver), ("diver", make_diver),
                     ("turret", make_turret), ("mine", make_mine),
                     ("spinner", make_spinner), ("splitter", make_splitter),
                     ("swarm", make_swarm), ("sniper", make_sniper),
                     ("jumper", make_jumper), ("beamdrone", make_beamdrone)):
        img = fn()
        SPRITES[name] = img
        SPRITES[name + "_w"] = white_version(img)
    SPRITES["pbolt"] = make_bullet("bolt", C_CYAN, 1.0)
    SPRITES["pbolt2"] = make_bullet("bolt", C_GOLD, 1.15)
    SPRITES["missile"] = make_bullet("missile")
    SPRITES["player_small"] = pygame.transform.smoothscale(
        SPRITES["player"], (34, 34))
    for nm, col in (("orb_cyan", C_CYAN), ("orb_magenta", C_MAGENTA),
                    ("orb_red", C_RED), ("orb_gold", C_GOLD),
                    ("orb_purple", C_PURPLE), ("orb_green", C_GREEN)):
        SPRITES[nm] = make_bullet("orb", col, 1.0)
    for nm, k, col, ltr in (("pu_P", "P", C_GOLD, "P"),
                            ("pu_B", "B", C_MAGENTA, "B"),
                            ("pu_S", "S", C_CYAN, "S"),
                            ("pu_R", "R", C_GREEN, "R")):
        SPRITES[nm] = make_powerup(k, col, ltr)
    SPRITES["orb_red_w"] = white_version(SPRITES["orb_red"])


# ----------------------------------------------------------------------------
# 背景：星空 + 星云 + 暗角
# ----------------------------------------------------------------------------
class Background:
    def __init__(self):
        self.stars = []
        for n, spd, sz, col in ((130, 34, 1, (150, 170, 210)),
                                (80, 78, 2, (190, 220, 255)),
                                (40, 150, 3, (255, 255, 255)),
                                (16, 250, 4, (160, 235, 255))):
            for _ in range(n):
                self.stars.append([
                    random.uniform(0, W), random.uniform(0, H),
                    spd * rr(0.75, 1.3), sz, col, rr(0.5, 1.0)])
        self.neb = self._make_nebula()
        self.planet = self._make_planet()
        self.scroll = 0.0
        self.planet_t = 0.0
        self.vignette = self._make_vignette()

    def _make_planet(self):
        """带大气辉光与阴影的远景行星。"""
        size = 264
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        c = size // 2
        r = 86
        halo = sglow(r + 46, (72, 128, 210), 2.2).copy()
        halo.set_alpha(86)
        s.blit(halo, halo.get_rect(center=(c, c)))
        pygame.draw.circle(s, (34, 66, 120), (c, c), r)
        pygame.draw.circle(s, (56, 104, 172), (c, c), r, 3)
        # 大陆斑块
        rng = random.Random(21)
        for _ in range(14):
            a = rng.uniform(0, math.tau)
            d = rng.uniform(0, r * 0.85)
            px, py = c + math.cos(a) * d, c + math.sin(a) * d
            pygame.draw.circle(s, (28, 72, 112), (int(px), int(py)),
                               rng.randint(7, 20))
        # 昼夜明暗
        shadow = sglow(r + 8, (0, 0, 0), 1.6).copy()
        shadow.set_alpha(180)
        s.blit(shadow, shadow.get_rect(center=(c + 48, c + 44)))
        light = sglow(int(r * 0.7), (160, 208, 255), 2.4).copy()
        light.set_alpha(64)
        s.blit(light, light.get_rect(center=(c - 34, c - 37)))
        # 行星环
        ring = pygame.Surface((size, size), pygame.SRCALPHA)
        rect = pygame.Rect(0, 0, int(r * 2.45), int(r * 0.66))
        rect.center = (c, c)
        pygame.draw.ellipse(ring, (130, 180, 230), rect, 3)
        ring.set_alpha(135)
        s.blit(ring, (0, 0))
        return s

    def _make_nebula(self):
        """竖直无缝的不透明星云层（2 倍屏高，滚动取样）。"""
        nh = H * 2
        s = pygame.Surface((W, nh))
        top, bot = (4, 6, 18), (13, 17, 40)
        for y in range(nh):
            t = (1 - math.cos(2 * math.pi * y / nh)) / 2
            s.fill(mix(top, bot, t), (0, y, W, 1))
        rng = random.Random(7)
        pal = [(70, 40, 160), (30, 60, 150), (150, 40, 130), (20, 120, 140)]
        for i in range(26):
            col = pal[i % len(pal)]
            r = rng.randint(170, 430)
            g = sglow(r, col, 1.9).copy()
            g.set_alpha(rng.randint(46, 96))
            x = rng.randint(-120, W + 120)
            y = rng.randint(0, nh)
            for dy in (-nh, 0, nh):          # 竖直方向环绕
                s.blit(g, g.get_rect(center=(x, y + dy)))
        for i in range(220):                 # 尘埃微粒
            x, y = rng.randint(0, W - 1), rng.randint(0, nh - 1)
            c = rng.choice([(90, 120, 200), (150, 110, 200), (90, 170, 190)])
            s.fill(c, (x, y, 1, 1))
        return s

    def _make_vignette(self):
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        for i in range(60):
            t = i / 59
            r = int(lerp(max(W, H) * 0.86, max(W, H) * 0.52, t))
            pygame.draw.circle(s, (0, 0, 0, 4), (W // 2, H // 2), r, 4)
        g = sglow(430, (0, 0, 0), 1.5).copy()
        g.set_alpha(95)
        s.blit(g, g.get_rect(center=(W // 2, H // 2)))
        return s

    def update(self, dt, speed_mult=1.0):
        for st in self.stars:
            st[1] += st[2] * dt * speed_mult
            if st[1] > H + 4:
                st[1] = -4
                st[0] = random.uniform(0, W)
                st[5] = rr(0.5, 1.0)
        self.scroll = (self.scroll + 22 * dt * speed_mult) % H
        self.planet_t = self.planet_t + dt * speed_mult

    def draw(self, surf):
        surf.blit(self.neb, (0, 0), (0, int(self.scroll), W, H))
        px = W * 0.76 + math.sin(self.planet_t * 0.06) * 40
        py = 575 + math.sin(self.planet_t * 0.035) * 30
        surf.blit(self.planet, self.planet.get_rect(center=(px, py)))
        for x, y2, spd, sz, col, br in self.stars:
            b = clamp(int(br * 255), 30, 255)
            c = (min(255, col[0] * b // 255),
                 min(255, col[1] * b // 255),
                 min(255, col[2] * b // 255))
            if sz <= 2:
                surf.fill(c, (int(x), int(y2), sz, sz))
            else:
                surf.fill(c, (int(x) - sz // 2, int(y2) - sz // 2, sz, sz))
                g = aglow(sz * 3, col, 2.6)
                surf.blit(g, g.get_rect(center=(x, y2)),
                          special_flags=pygame.BLEND_RGBA_ADD)


# ----------------------------------------------------------------------------
# 粒子系统
# ----------------------------------------------------------------------------
MAX_PARTICLES = 1600


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "color",
                 "size", "drag", "kind", "rot", "spin", "grav")

    def __init__(self, x, y, vx, vy, life, color, size, drag=1.0,
                 kind="glow", rot=0.0, spin=0.0, grav=0.0):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.life = life
        self.max_life = life
        self.color = color
        self.size = size
        self.drag = drag
        self.kind = kind
        self.rot = rot
        self.spin = spin
        self.grav = grav


class Particles:
    def __init__(self):
        self.items = []
        self.shake = 0.0

    def add(self, p):
        if len(self.items) < MAX_PARTICLES:
            self.items.append(p)

    def burst(self, pos, color, n=14, speed=(60, 340), life=(0.25, 0.7),
              size=(3, 8), kind="glow", drag=2.0):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            sp = rr(*speed)
            self.add(Particle(pos[0], pos[1],
                              math.cos(a) * sp, math.sin(a) * sp,
                              rr(*life), color, rr(*size), drag, kind))

    def spark(self, pos, color, n=10, ang=None, spread=math.pi, speed=(200, 620)):
        for _ in range(n):
            a = (ang if ang is not None else 0) + rr(-spread, spread)
            sp = rr(*speed)
            self.add(Particle(pos[0], pos[1], math.cos(a) * sp, math.sin(a) * sp,
                              rr(0.12, 0.4), color, rr(4, 9), 3.4, "spark"))

    def ring(self, pos, color, r0=6, r1=90, life=0.45, width=3):
        self.add(Particle(pos[0], pos[1], 0, 0, life, color, r0, 1.0,
                          "ring", rot=r1, spin=width))

    def explosion(self, pos, color, scale=1.0, n=None):
        n = n or int(18 * scale)
        self.ring(pos, color, 6, 60 * scale, 0.4 * scale + 0.15)
        self.burst(pos, color, n, (80, 460 * scale), (0.3, 0.9 * scale),
                   (4, 10 * scale), "glow", 2.6)
        self.burst(pos, (255, 255, 255), max(3, n // 4), (40, 200 * scale),
                   (0.12, 0.35), (3, 7 * scale), "glow", 3.0)
        for _ in range(int(7 * scale)):
            a = random.uniform(0, math.tau)
            sp = rr(60, 260 * scale)
            self.add(Particle(pos[0], pos[1], math.cos(a) * sp, math.sin(a) * sp,
                              rr(0.5, 1.1), tint(color, 0.7), rr(4, 9), 1.2,
                              "shard", rot=rr(0, 6.28), spin=rr(-9, 9)))

    def smoke(self, pos, vel, n=4, color=(70, 80, 110)):
        for _ in range(n):
            self.add(Particle(pos[0] + rr(-4, 4), pos[1] + rr(-4, 4),
                              vel[0] * 0.3 + rr(-30, 30),
                              vel[1] * 0.3 + rr(-30, 30),
                              rr(0.4, 0.9), color, rr(6, 14), 2.0, "smoke"))

    def update(self, dt):
        items = self.items
        for p in items:
            p.life -= dt
        dead = [p for p in items if p.life <= 0]
        if dead:
            self.items = [p for p in items if p.life > 0]
        for p in self.items:
            d = math.exp(-p.drag * dt)
            p.vx *= d
            p.vy = p.vy * d + p.grav * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.rot += p.spin * dt

    def draw(self, surf):
        add = pygame.BLEND_RGBA_ADD
        for p in self.items:
            t = clamp(p.life / p.max_life, 0.0, 1.0)
            col = tint(p.color, 0.25 + 0.75 * t)
            if p.kind == "glow":
                r = max(2, int(p.size * (0.4 + 0.6 * t)))
                g = aglow(r, col, 2.2)
                surf.blit(g, g.get_rect(center=(p.x, p.y)), special_flags=add)
            elif p.kind == "spark":
                ln = clamp(math.hypot(p.vx, p.vy) * 0.035, 3, 46)
                n = 1.0 if math.hypot(p.vx, p.vy) < 1 else ln / max(1e-6, math.hypot(p.vx, p.vy))
                x2 = p.x - p.vx * n * 0.06
                y2 = p.y - p.vy * n * 0.06
                pygame.draw.line(surf, col, (p.x, p.y), (x2, y2),
                                 clamp(int(p.size * 0.7), 1, 4))
            elif p.kind == "ring":
                r = lerp(p.size, p.rot, 1.0 - t)
                w = clamp(int(p.spin * t) + 1, 1, 6)
                pygame.draw.circle(surf, col, (int(p.x), int(p.y)),
                                   int(r), w)
            elif p.kind == "smoke":
                r = int(p.size * (1.4 - 0.5 * t))
                g = aglow(max(4, r), col, 1.6)
                surf.blit(g, g.get_rect(center=(p.x, p.y)), special_flags=add)
            elif p.kind == "shard":
                s = p.size * (0.4 + 0.6 * t)
                pts = []
                for k in range(3):
                    a = p.rot + k * math.tau / 3
                    pts.append((p.x + math.cos(a) * s,
                                p.y + math.sin(a) * s))
                pygame.draw.polygon(surf, col, pts)


# ----------------------------------------------------------------------------
# 数据表
# ----------------------------------------------------------------------------
C_VIOLET = (206, 110, 255)
C_ROSE = (255, 108, 152)

ENEMY_STATS = {
    #          hp    r   score  color
    "weaver":  (22,  22,  120, C_CYAN),
    "diver":   (26,  22,  160, C_ORANGE),
    "turret":  (70,  26,  300, C_PURPLE),
    "mine":    (18,  22,  150, C_RED),
    "spinner": (50,  24,  260, C_MAGENTA),
    "splitter": (110, 40, 520, C_GREEN),
    "swarm":   (10,  14,   70, C_GREEN),
    "sniper":  (36,  22,  300, C_GOLD),
    "jumper":  (30,  20,  240, C_VIOLET),
    "beamdrone": (74, 26, 380, C_ROSE),
}

# 首次遭遇时的图鉴提示
ENEMY_INFO = {
    "weaver":    ("疾风机", "蛇形走位 + 自机狙"),
    "diver":     ("俯冲机", "红线瞄准后高速冲刺"),
    "turret":    ("炮 塔", "三连扇形弹 · 残血爆发"),
    "mine":      ("磁暴雷", "接近后红圈预警引爆"),
    "spinner":   ("旋轮机", "螺旋双臂弹幕"),
    "splitter":  ("分裂体", "死亡时孵化蜂群"),
    "swarm":     ("蜂 群", "成群高速掠过"),
    "sniper":    ("狙击机", "金色瞄准线 · 超高速狙击"),
    "jumper":    ("闪现机", "瞬移后爆发环形弹"),
    "beamdrone": ("激光机", "预警后发射激光束"),
}

# BOSS 当前招式 → 中文名
ATTACK_NAMES = {
    "spiral": "螺旋弹幕",
    "dense": "超密螺旋",
    "aimed": "自机狙射",
    "rings": "环形弹幕",
    "minions": "召唤援军",
    "beams": "激光扫射",
}

POWERUP_INFO = {
    "P": ("pu_P", C_GOLD, "火力"),
    "B": ("pu_B", C_MAGENTA, "炸弹"),
    "S": ("pu_S", C_CYAN, "护盾"),
    "R": ("pu_R", C_GREEN, "急速"),
}


# ----------------------------------------------------------------------------
# 子弹
# ----------------------------------------------------------------------------
class PBullet:
    __slots__ = ("pos", "vel", "r", "dmg", "kind", "life", "color", "dead")

    def __init__(self, pos, vel, dmg, kind="bolt", color=C_CYAN, r=6, life=2.4):
        self.pos = Vector2(pos)
        self.vel = Vector2(vel)
        self.dmg = dmg
        self.kind = kind
        self.color = color
        self.r = r
        self.life = life
        self.dead = False

    def update(self, dt, game):
        self.life -= dt
        if self.life <= 0:
            self.dead = True
            return
        if self.kind == "missile":
            tgt = game.nearest_enemy(self.pos)
            if tgt is not None:
                want = (tgt.pos - self.pos)
                if want.length_squared() > 1:
                    want = want.normalize() * 1150
                    self.vel += (want - self.vel) * min(1.0, 6.5 * dt)
            if self.vel.length() > 40:
                game.particles.add(Particle(
                    self.pos.x, self.pos.y, -self.vel.x * 0.1, -self.vel.y * 0.1,
                    0.28, C_ORANGE, rr(6, 11), 2.0, "glow"))
        self.pos += self.vel * dt
        if not (-60 < self.pos.x < W + 60 and -80 < self.pos.y < H + 80):
            self.dead = True

    def draw(self, surf):
        if self.kind == "missile":
            img = SPRITES["missile"]
            ang = math.degrees(math.atan2(-self.vel.y, self.vel.x)) + 90
            img = pygame.transform.rotate(img, ang)
            surf.blit(img, img.get_rect(center=self.pos))
            add_glow(surf, self.pos - self.vel.normalize() * 14, 14,
                     C_ORANGE, 2.0, 0.7)
        else:
            g = aglow(16 if self.r < 7 else 22, self.color, 2.2)
            surf.blit(g, g.get_rect(center=self.pos),
                      special_flags=pygame.BLEND_RGBA_ADD)
            img = SPRITES["pbolt2"] if self.color == C_GOLD else SPRITES["pbolt"]
            surf.blit(img, img.get_rect(center=self.pos))


class EBullet:
    __slots__ = ("pos", "vel", "r", "kind", "color", "grazed", "life",
                 "wob", "dead", "acc")

    def __init__(self, pos, vel, color, kind="orb", r=8, life=9.0, wob=0.0):
        self.pos = Vector2(pos)
        self.vel = Vector2(vel)
        self.color = color
        self.kind = kind
        self.r = r
        self.life = life
        self.grazed = False
        self.dead = False
        self.wob = wob
        self.acc = 0.0

    def update(self, dt, game):
        self.life -= dt
        if self.life <= 0:
            self.dead = True
            return
        if self.wob:
            self.acc += dt * 7.0
            n = self.vel.normalize() if self.vel.length_squared() > 1 else Vector2(0, 1)
            perp = Vector2(-n.y, n.x)
            self.pos += perp * math.sin(self.acc) * self.wob * dt * 60
        self.pos += self.vel * dt
        if not (-90 < self.pos.x < W + 90 and -90 < self.pos.y < H + 90):
            self.dead = True

    def draw(self, surf):
        col = self.color
        if self.kind == "needle":
            add_glow(surf, self.pos, 20, col, 2.2, 0.8)
            n = self.vel.normalize() if self.vel.length_squared() > 1 else Vector2(0, 1)
            p2 = self.pos - n * 22
            pygame.draw.line(surf, tint(col, 1.4), self.pos, p2, 4)
            pygame.draw.line(surf, (255, 255, 255), self.pos, p2, 2)
            pygame.draw.circle(surf, (255, 255, 255), self.pos, 3)
        else:
            add_glow(surf, self.pos, self.r * 2.6, col, 2.0, 0.9)
            pygame.draw.circle(surf, col, self.pos, self.r)
            pygame.draw.circle(surf, (255, 255, 255),
                               self.pos, max(2, int(self.r * 0.45)))
            pygame.draw.circle(surf, tint(col, 1.6), self.pos, self.r, 2)


# ----------------------------------------------------------------------------
# 玩家
# ----------------------------------------------------------------------------
class Player:
    def __init__(self, game):
        self.game = game
        self.pos = Vector2(W / 2, H * 0.78)
        self.vel = Vector2()
        self.r = 9
        self.power = 1
        self.lives = 3
        self.bombs = 3
        self.shield = 0          # 剩余护盾次数（有计时）
        self.shield_t = 0.0
        self.invuln = 2.0
        self.fire_cd = 0.0
        self.rapid_t = 0.0
        self.alive = True
        self.respawn_t = 0.0
        self.banking = 0.0
        self.missile_side = True
        self.anim = 0.0

    @property
    def focus(self):
        return self.game.inp.get("focus", False)

    def max_speed(self):
        return 300 if self.focus else 640

    def update(self, dt, game):
        self.anim += dt
        if not self.alive:
            self.respawn_t -= dt
            if self.respawn_t <= 0:
                self.alive = True
                self.pos = Vector2(W / 2, H * 0.82)
                self.vel = Vector2()
                self.invuln = 2.4
            return
        inp = game.inp
        d = Vector2((inp.get("right", False) - inp.get("left", False)),
                    (inp.get("down", False) - inp.get("up", False)))
        if d.length_squared() > 0:
            d = d.normalize()
        accel = 3400 if not self.focus else 2400
        self.vel += d * accel * dt
        self.vel *= math.exp(-7.5 * dt)
        ms = self.max_speed()
        if self.vel.length() > ms:
            self.vel.scale_to_length(ms)
        self.pos += self.vel * dt
        self.pos.x = clamp(self.pos.x, 24, W - 24)
        self.pos.y = clamp(self.pos.y, 60, H - 40)

        self.banking = lerp(self.banking, clamp(self.vel.x / 500, -1, 1),
                            min(1.0, 10 * dt))
        if self.invuln > 0:
            self.invuln -= dt
        if self.rapid_t > 0:
            self.rapid_t -= dt
        if self.shield_t > 0:
            self.shield_t -= dt
            if self.shield_t <= 0:
                self.shield = 0

        # 引擎喷焰
        for off in (-14, 14):
            if random.random() < 0.85:
                game.particles.add(Particle(
                    self.pos.x + off, self.pos.y + 28,
                    self.vel.x * 0.2 + rr(-30, 30),
                    rr(220, 420) + self.vel.y * 0.2,
                    rr(0.14, 0.34), pick((C_CYAN, C_BLUE, (255, 255, 255))),
                    rr(5, 11), 3.0, "glow"))

        # 射击
        self.fire_cd -= dt
        if inp.get("fire", False) and self.fire_cd <= 0:
            self.fire(game)
            self.fire_cd = 0.075 if self.rapid_t > 0 else 0.13

        if inp.get("bomb_pressed", False):
            game.use_bomb()
            inp["bomb_pressed"] = False

    def fire(self, game):
        p = self.power
        sp = 1150
        base = Vector2(0, -sp)
        mk = PBullet
        shots = []
        if p == 1:
            shots.append((self.pos + Vector2(0, -26), base, 13))
        elif p == 2:
            for dx in (-11, 11):
                shots.append((self.pos + Vector2(dx, -22), base, 13))
        elif p == 3:
            shots.append((self.pos + Vector2(0, -26), base, 13))
            for dx in (-16, 16):
                shots.append((self.pos + Vector2(dx, -18),
                              Vector2(dx * 1.4, -sp), 12))
        elif p >= 4:
            shots.append((self.pos + Vector2(0, -26), base, 14))
            for dx in (-13, 13):
                shots.append((self.pos + Vector2(dx, -20), base, 13))
            for dx in (-26, 26):
                shots.append((self.pos + Vector2(dx, -12),
                              Vector2(dx * 3.4, -sp * 0.97), 12))
        for pos, vel, dmg in shots:
            col = C_GOLD if p >= 5 else C_CYAN
            game.pbul.append(mk(pos, vel, dmg, "bolt", col, 6))
        game.shots += len(shots)
        if p >= 5:
            side = -1 if self.missile_side else 1
            self.missile_side = not self.missile_side
            game.pbul.append(mk(self.pos + Vector2(side * 26, 6),
                                Vector2(side * 160, -560), 46, "missile",
                                C_GOLD, 8, 3.0))
            game.shots += 1
        game.audio.play("shoot", 0.55)
        game.particles.burst(self.pos + Vector2(0, -30), C_CYAN, 2,
                             (30, 120), (0.06, 0.16), (3, 6), "glow", 3.0)

    def hit(self, game):
        if self.invuln > 0 or not self.alive:
            return False
        if self.shield > 0:
            self.shield = 0
            self.shield_t = 0
            self.invuln = 1.4
            game.particles.ring(self.pos, C_CYAN, 16, 130, 0.5, 4)
            game.particles.burst(self.pos, C_CYAN, 22, (120, 460))
            game.shake(12, 0.35)
            game.hitstop = 0.10
            game.audio.play("power", 0.9)
            return False
        return True

    def die(self, game):
        self.alive = False
        self.respawn_t = 1.5
        self.power = max(1, self.power - 1)
        game.particles.explosion(self.pos, C_CYAN, 1.7, n=34)
        game.particles.explosion(self.pos, C_GOLD, 1.2, n=18)
        game.shake(24, 0.6)
        game.hitstop = 0.22
        game.flash = 0.7
        game.audio.play("hurt", 1.0)
        game.audio.play("bigboom", 0.7)

    def draw(self, surf, game):
        if not self.alive:
            return
        blink = self.invuln > 0 and int(self.invuln * 12) % 2 == 0
        add_glow(surf, self.pos + Vector2(0, 8), 54, C_CYAN, 2.4, 0.55)
        # 引擎火焰
        for off in (-14, 14):
            fl = 22 + math.sin(self.anim * 40 + off) * 6 + random.random() * 8
            add_glow(surf, self.pos + Vector2(off, 26 + fl * 0.4), fl,
                     pick((C_CYAN, C_BLUE)), 2.0, 0.8)
        if not blink:
            img = SPRITES["player"]
            img = pygame.transform.rotate(img, -self.banking * 16)
            surf.blit(img, img.get_rect(center=self.pos))
        else:
            img = pygame.transform.rotate(SPRITES["player_w"],
                                          -self.banking * 16)
            img.set_alpha(150)
            surf.blit(img, img.get_rect(center=self.pos))
        if self.shield > 0:
            r = 46 + math.sin(self.anim * 6) * 3
            pygame.draw.circle(surf, C_CYAN, self.pos, int(r), 2)
            pygame.draw.circle(surf, tint(C_CYAN, 0.6), self.pos, int(r) + 5, 1)
            add_glow(surf, self.pos, 60, C_CYAN, 3.0, 0.25)
        if self.focus:
            pygame.draw.circle(surf, (255, 90, 90), self.pos, 4)
            pygame.draw.circle(surf, (255, 255, 255), self.pos, 4, 1)
            pygame.draw.circle(surf, C_CYAN, self.pos, 26, 1)


# ----------------------------------------------------------------------------
# 敌人
# ----------------------------------------------------------------------------
class Enemy:
    def __init__(self, etype, pos, game, elite=False):
        self.etype = etype
        hp, r, score, color = ENEMY_STATS[etype]
        diff = getattr(game, "diff", (1.0, 1.0, 1.0))
        hp_mult = diff[2] if len(diff) > 2 else 1.0
        scale = (1.0 + max(0, game.wave_n - 1) * 0.10) * hp_mult
        self.hp = hp * scale * (1.8 if elite else 1.0)
        self.max_hp = self.hp
        self.r = r * (1.15 if elite else 1.0)
        self.score = score
        self.color = color
        self.pos = Vector2(pos)
        self.vel = Vector2()
        self.elite = elite
        self.armor = (44 * scale) if elite else 0.0   # 精英能量护甲
        self.t = 0.0
        self.state = "enter"
        self.flash = 0.0
        self.dead = False
        self.fire_t = rr(0.4, 1.2)
        self.spin = 0.0
        self.spiral = rr(0, math.tau)
        self.burst = 0
        self.phase = 0
        self.aim = Vector2(0, 1)
        self.target_y = rr(160, 420)
        self.target_x = self.pos.x
        self.aim_t = 0.0
        self.cool_t = 0.0
        self.rage = False
        self.seed = rr(0, 100)
        self.base_x = self.pos.x
        # 首次遭遇 → 图鉴提示
        seen = getattr(game, "seen", None)
        if seen is None:
            seen = game.seen = set()
        if etype not in seen:
            seen.add(etype)
            info = ENEMY_INFO.get(etype)
            if info and hasattr(game, "add_text"):
                game.add_text(f"新敌机 · {info[0]}", (W / 2, 250), 34,
                              tint(color, 1.3), 2.4, vel=Vector2(0, -18))
                game.add_text(info[1], (W / 2, 296), 24, C_DIM, 2.4,
                              vel=Vector2(0, -18))

    # -- 受击 ------------------------------------------------------------
    def hurt(self, dmg, game):
        if self.dead:
            return
        if self.armor > 0:
            # 能量护甲先吸收伤害
            self.armor -= dmg
            self.flash = 0.07
            game.particles.spark(self.pos, C_CYAN, 4, spread=1.4,
                                 speed=(80, 300))
            if self.armor <= 0:
                self.armor = 0
                game.particles.ring(self.pos, C_CYAN, self.r,
                                    self.r + 96, 0.5, 4)
                game.add_text("破甲 BREAK", self.pos + Vector2(0, -30),
                              26, C_CYAN, 1.1)
                game.audio.play("power", 0.75)
            return
        self.hp -= dmg
        self.flash = 0.07
        game.particles.burst(self.pos, (255, 255, 255), 3,
                             (60, 260), (0.08, 0.22), (3, 6), "glow", 3.4)
        if self.hp <= 0:
            self.kill(game)

    def kill(self, game, reward=True):
        if self.dead:
            return
        self.dead = True
        if reward:
            game.on_enemy_killed(self)
        big = self.etype in ("splitter", "turret", "spinner", "beamdrone")
        game.particles.explosion(self.pos, self.color, 1.5 if big else 1.0)
        game.audio.play("boom" if big else "hit", 0.85 if big else 0.6)
        if big:
            game.shake(8, 0.25)
        if self.etype == "mine":
            n = 12
            for i in range(n):
                a = i * math.tau / n + self.t
                game.ebul.append(EBullet(
                    self.pos, dirv(a) * 230, C_RED, "orb", 8))
            game.particles.ring(self.pos, C_RED, 10, 120, 0.5, 4)
            game.shake(6, 0.2)
        elif self.etype == "splitter":
            for _ in range(3):
                e = Enemy("swarm", self.pos + Vector2(rr(-30, 30), rr(-20, 20)),
                          game)
                e.state = "active"
                e.vel = Vector2(rr(-140, 140), rr(60, 180))
                game.enemies.append(e)
        if random.random() < 0.12 or self.elite:
            game.drop_powerup(self.pos, force_big=self.elite)

    # -- 更新 ------------------------------------------------------------
    def update(self, dt, game):
        self.t += dt
        if self.flash > 0:
            self.flash -= dt
        diff = game.diff
        et = self.etype

        if et == "weaver":
            self._weaver(dt, game, diff)
        elif et == "diver":
            self._diver(dt, game, diff)
        elif et == "turret":
            self._turret(dt, game, diff)
        elif et == "mine":
            self._mine(dt, game, diff)
        elif et == "spinner":
            self._spinner(dt, game, diff)
        elif et == "splitter":
            self._splitter(dt, game, diff)
        elif et == "swarm":
            self._swarm(dt, game, diff)
        elif et == "sniper":
            self._sniper(dt, game, diff)
        elif et == "jumper":
            self._jumper(dt, game, diff)
        elif et == "beamdrone":
            self._beamdrone(dt, game, diff)

        self.pos += self.vel * dt
        # 越界清理
        if self.state != "hover":
            if self.pos.y > H + 90 or self.pos.x < -140 or self.pos.x > W + 140:
                self.dead = True

    def _aim_at(self, game, lead=0.0):
        p = game.player
        tgt = p.pos if p.alive else Vector2(W / 2, H * 0.8)
        d = tgt - self.pos
        if lead and p.alive:
            d += p.vel * lead
        if d.length_squared() < 1e-6:
            return math.pi / 2
        return math.atan2(d.y, d.x)

    def _shoot(self, game, ang, speed, color=None, kind="orb", r=8, wob=0.0):
        color = color or self.color
        game.ebul.append(EBullet(self.pos + dirv(ang) * (self.r + 4),
                                 dirv(ang) * speed, color, kind, r, wob=wob))

    def _weaver(self, dt, game, diff):
        if self.state == "enter":
            self.vel.y = 170
            if self.pos.y > 150:
                self.state = "active"
        else:
            self.vel.y = 95
            self.vel.x = math.sin(self.t * 2.1 + self.seed) * 190
            self.fire_t -= dt
            if self.fire_t <= 0:
                self.fire_t = rr(1.3, 2.1) / diff[0]
                self._shoot(game, self._aim_at(game), 250 + game.wave_n * 9)

    def _diver(self, dt, game, diff):
        if self.state == "enter":
            self.vel = Vector2(0, 220)
            if self.pos.y > self.target_y:
                self.state = "aim"
                self.vel = Vector2()
                self.aim_t = 0.55
        elif self.state == "aim":
            self.aim_t -= dt
            p = game.player
            if p.alive:
                self.aim = (p.pos - self.pos)
                if self.aim.length_squared() > 1:
                    self.aim.normalize_ip()
            self.pos += Vector2(math.sin(self.t * 30) * 1.4, 0)
            if self.aim_t <= 0:
                self.state = "dash"
                self.vel = self.aim * (560 + game.wave_n * 12)
                self._shoot(game, math.atan2(self.aim.y, self.aim.x), 330,
                            kind="needle", r=7)
                game.audio.play("shoot2", 0.5)
        elif self.state == "dash":
            game.particles.add(Particle(
                self.pos.x, self.pos.y, rr(-30, 30), rr(-30, 30),
                0.3, C_ORANGE, rr(6, 12), 2.4, "glow"))
            if self.pos.y > H + 60:
                self.dead = True

    def _turret(self, dt, game, diff):
        if self.state == "enter":
            self.vel.y = 150
            if self.pos.y >= self.target_y:
                self.state = "hover"
                self.vel.y = 0
        else:
            self.pos.x += math.sin(self.t * 0.9 + self.seed) * 60 * dt
            self.pos.x = clamp(self.pos.x, 70, W - 70)
            self.pos.y = self.target_y + math.sin(self.t * 1.6) * 14
            self.fire_t -= dt
            if self.fire_t <= 0:
                if not self.rage and self.hp < self.max_hp * 0.45:
                    # 残血爆发：一次十向环形弹
                    self.rage = True
                    for i in range(10):
                        self._shoot(game, i * math.tau / 10 + self.t,
                                    240 + game.wave_n * 6, r=9)
                    game.audio.play("shoot2", 0.7)
                    game.particles.ring(self.pos, tint(self.color, 1.2), 6,
                                        70, 0.4, 3)
                    self.fire_t = 0.9 / diff[0]
                else:
                    self.fire_t = rr(1.5, 2.2) / diff[0]
                    a = self._aim_at(game, 0.12)
                    for k in (-0.28, 0.0, 0.28):
                        self._shoot(game, a + k, 300 + game.wave_n * 8,
                                    kind="orb", r=9)
                    game.audio.play("shoot2", 0.45)

    def _mine(self, dt, game, diff):
        if self.state == "enter":
            self.vel.y = 90
            self.state = "active"
        self.vel.x = math.sin(self.t * 1.3 + self.seed) * 70
        self.spin += dt * 1.6
        if self.state == "active":
            if game.player.alive and \
                    (game.player.pos - self.pos).length() < 190:
                # 预警：红圈收缩 0.55 秒后再引爆
                self.state = "arming"
                self.arm_t = 0.55
                self.vel *= 0.25
                game.audio.play("warn", 0.5)
                game.particles.ring(self.pos, C_RED, 8, 190, 0.5, 3)
        elif self.state == "arming":
            self.arm_t -= dt
            self.spin += dt * 6.0
            self.vel *= math.exp(-5.0 * dt)
            if self.arm_t <= 0:
                self.kill(game, reward=False)

    def _spinner(self, dt, game, diff):
        if self.state == "enter":
            self.vel.y = 160
            if self.pos.y > self.target_y:
                self.state = "active"
                self.burst = 0
                self.fire_t = 0.4
        else:
            self.vel.y = 40
            self.vel.x = math.cos(self.t * 1.1 + self.seed) * 140
            self.spin += dt * 4.5
            self.fire_t -= dt
            if self.fire_t <= 0:
                self.fire_t = 0.11 / diff[0]
                self.spiral += 0.42
                for k in range(2):
                    self._shoot(game, self.spiral + k * math.pi,
                                215 + game.wave_n * 7)
                self.burst += 1
                if self.burst > 10:
                    self.burst = 0
                    self.fire_t = 1.3

    def _splitter(self, dt, game, diff):
        if self.state == "enter":
            self.vel.y = 110
            if self.pos.y > self.target_y:
                self.state = "hover"
        else:
            self.pos.y += math.sin(self.t * 1.2) * 24 * dt
            self.pos.x = clamp(self.base_x + math.sin(self.t * 0.7) * 120,
                               90, W - 90)
            self.spin += dt * 0.8
            self.fire_t -= dt
            if self.fire_t <= 0:
                self.fire_t = rr(1.6, 2.4) / diff[0]
                a = self._aim_at(game)
                for i in range(6):
                    self._shoot(game, a + (i - 2.5) * 0.16, 260,
                                wob=1.6 if i % 2 else 0.0)
        if self.pos.y > H + 90:
            self.state = "active"
            self.dead = True

    def _swarm(self, dt, game, diff):
        self.vel.y = 200
        self.vel.x = math.sin(self.t * 6.0 + self.seed) * 240
        if self.pos.y > H + 60:
            self.dead = True

    # -- 新型敌机 ----------------------------------------------------------
    def _sniper(self, dt, game, diff):
        """狙击机：金色瞄准线锁定后射出超高速直线狙击弹。"""
        if self.state == "enter":
            self.vel.y = 190
            if self.pos.y >= self.target_y:
                self.state = "aim"
                self.vel = Vector2()
                self.aim_t = 1.0
                self.target_x = self.pos.x
            return
        if self.state == "aim":
            self.pos.x = lerp(self.pos.x, self.target_x, min(1.0, 3.0 * dt))
            self.pos.y = self.target_y + math.sin(self.t * 1.5) * 12
            self.aim_t -= dt
            if self.aim_t <= 0:
                self.state = "cool"
                self.cool_t = 0.3
                a = self._aim_at(game, 0.14)
                self._shoot(game, a, 940 + game.wave_n * 8,
                            kind="needle", r=7)
                game.audio.play("shoot2", 0.7)
                game.particles.spark(self.pos + dirv(a) * (self.r + 8),
                                     C_GOLD, 12, ang=a, spread=0.8)
        else:  # cool：横向重新定位
            self.cool_t -= dt
            if self.cool_t <= 0:
                self.state = "aim"
                self.aim_t = rr(0.9, 1.4)
                self.target_x = clamp(self.pos.x + pick((-1, 1)) *
                                      rr(90, 220), 80, W - 80)

    def _jumper(self, dt, game, diff):
        """闪现机：周期性瞬移并爆发环形弹。"""
        if self.state == "enter":
            self.vel.y = 170
            if self.pos.y > 150:
                self.state = "active"
                self.fire_t = rr(0.7, 1.2)
            return
        self.spin += dt * 2.2
        self.vel *= math.exp(-3.0 * dt)
        self.vel.y = lerp(self.vel.y, 55, min(1.0, 2.0 * dt))
        self.fire_t -= dt
        if self.fire_t <= 0:
            self.fire_t = rr(1.4, 2.0) / max(0.6, diff[0] * 0.9)
            p = game.player
            # 瞬移到玩家斜上方的安全距离外
            for _ in range(8):
                nx = rr(110, W - 110)
                ny = rr(150, min(620, H * 0.5))
                if not p.alive or (Vector2(nx, ny) - p.pos).length() > 240:
                    break
            game.particles.ring(self.pos, self.color, 6, 78, 0.4, 4)
            game.particles.burst(self.pos, self.color, 16, (90, 340),
                                 (0.2, 0.5), (4, 9))
            self.pos = Vector2(nx, ny)
            self.base_x = nx
            game.particles.ring(self.pos, C_WHITE, 6, 78, 0.4, 4)
            game.particles.burst(self.pos, C_WHITE, 16, (90, 340),
                                 (0.2, 0.5), (4, 9))
            game.audio.play("laser", 0.35)
            n = 12
            for i in range(n):
                self._shoot(game, i * math.tau / n + self.t,
                            235 + game.wave_n * 5, r=7)
            game.audio.play("shoot2", 0.5)

    def _beamdrone(self, dt, game, diff):
        """激光机：悬停 → 预警 → 发射可躲避的激光束。"""
        if self.state == "enter":
            self.vel.y = 140
            if self.pos.y >= self.target_y:
                self.state = "hover"
                self.vel = Vector2()
                self.fire_t = 1.1
            return
        self.pos.y = self.target_y + math.sin(self.t * 1.1 + self.seed) * 22
        self.pos.x = clamp(self.base_x + math.sin(self.t * 0.55) * 150,
                           90, W - 90)
        self.fire_t -= dt
        if self.fire_t <= 0:
            self.fire_t = rr(3.0, 3.8) / diff[0]
            a = self._aim_at(game, 0.35)
            game.beams.append(Beam(self.pos, a, warn=0.95, dur=0.55,
                                   width=26))
            game.audio.play("warn", 0.55)

    # -- 绘制 ------------------------------------------------------------
    def draw(self, surf, game):
        et = self.etype
        color = self.color
        add_glow(surf, self.pos, int(self.r * 2.4), color, 2.4, 0.5)
        img = SPRITES[et]
        if et in ("mine", "spinner", "splitter", "jumper"):
            img = pygame.transform.rotate(img, math.degrees(self.spin))
        elif et in ("diver", "swarm") and self.state == "dash":
            img = pygame.transform.rotate(
                img, -math.degrees(math.atan2(self.vel.y, self.vel.x)) - 90)
        elif et == "weaver":
            img = pygame.transform.rotate(
                img, clamp(-self.vel.x * 0.06, -22, 22))
        rect = img.get_rect(center=self.pos)
        surf.blit(img, rect)
        if self.flash > 0:
            w = SPRITES[et + "_w"]
            if et in ("mine", "spinner", "splitter", "jumper"):
                w = pygame.transform.rotate(w, math.degrees(self.spin))
            w.set_alpha(210)
            surf.blit(w, w.get_rect(center=self.pos))
            w.set_alpha(255)
        if et == "turret":
            a = self._aim_at(game)
            p2 = self.pos + dirv(a) * (self.r + 18)
            pygame.draw.line(surf, tint(color, 1.3), self.pos, p2, 8)
            pygame.draw.line(surf, (255, 255, 255), self.pos, p2, 4)
            add_glow(surf, p2, 14, color, 2.2, 0.7)
        # 狙击机：蓄力瞄准线
        if et == "sniper" and self.state == "aim":
            k = clamp(1.0 - self.aim_t, 0.08, 1.0)
            a = self._aim_at(game, 0.14)
            p2 = self.pos + dirv(a) * 1400
            w = 1 if k < 0.7 else 2
            col = (int(lerp(120, 255, k)), int(lerp(160, 60, k)), 40)
            pygame.draw.line(surf, col, self.pos, p2, w)
            pygame.draw.line(surf, tint(col, 0.5), self.pos, p2, 1)
            add_glow(surf, self.pos + dirv(a) * (self.r + 6),
                     int(6 + 16 * k), C_GOLD, 2.0, 0.8)
        # 俯冲机：冲刺前的红线预瞄
        if et == "diver" and self.state == "aim":
            k = clamp(1.0 - getattr(self, "aim_t", 0.55) / 0.55, 0.1, 1.0)
            p2 = self.pos + self.aim * 1500
            pygame.draw.line(surf, (int(lerp(90, 255, k)), 50, 40),
                             self.pos, p2, max(1, int(k * 2)))
        # 磁暴雷：引爆预警圈
        if et == "mine" and self.state == "arming":
            k = clamp(1.0 - getattr(self, "arm_t", 0.55) / 0.55, 0.05, 1.0)
            r = int(190 * (1.0 - k) + 26)
            blink = int(self.t * 18) % 2
            col = C_RED if blink else C_GOLD
            pygame.draw.circle(surf, col, self.pos, r, 3)
            pygame.draw.circle(surf, tint(col, 0.5), self.pos, max(4, int(r * k)), 2)
            add_glow(surf, self.pos, 34, col, 2.2, 0.8)
        if self.elite:
            pygame.draw.circle(surf, C_GOLD, self.pos, int(self.r) + 7, 2)
        if self.armor > 0:
            ar = int(self.r + 12 + math.sin(self.t * 5) * 2)
            pygame.draw.circle(surf, C_CYAN, self.pos, ar, 2)
            pygame.draw.circle(surf, tint(C_CYAN, 0.5), self.pos, ar + 4, 1)
        if self.max_hp > 40 and (self.hp < self.max_hp or self.armor > 0):
            wpx = int(self.r * 1.8)
            x = self.pos.x - wpx / 2
            y = self.pos.y - self.r - 12
            pygame.draw.rect(surf, (30, 36, 60), (x, y, wpx, 4))
            if self.armor > 0:
                pygame.draw.rect(surf, C_CYAN,
                                 (x, y, wpx * clamp(self.armor / 60, 0.1, 1),
                                  4))
            else:
                pygame.draw.rect(surf, color,
                                 (x, y, wpx * self.hp / self.max_hp, 4))
        if et == "mine":
            pr = 10 + math.sin(self.t * 8) * 4
            add_glow(surf, self.pos, int(pr + 8), C_RED, 2.0, 0.6)


# ----------------------------------------------------------------------------
# 道具 / 浮动文字 / 激光束
# ----------------------------------------------------------------------------
class PowerUp:
    def __init__(self, pos, kind):
        self.kind = kind
        self.pos = Vector2(pos)
        self.vel = Vector2(rr(-40, 40), rr(60, 110))
        self.life = 12.0
        self.t = rr(0, 6)
        self.dead = False

    def update(self, dt, game):
        self.t += dt
        self.life -= dt
        if self.life <= 0:
            self.dead = True
            return
        p = game.player
        if p.alive:
            d = p.pos - self.pos
            dist = d.length()
            if dist < 190 and dist > 1:
                self.vel += d.normalize() * (900 - dist * 3) * dt
        self.vel.y = min(self.vel.y + 60 * dt, 240)
        self.vel *= math.exp(-0.6 * dt)
        self.pos += self.vel * dt
        self.pos.x = clamp(self.pos.x, 18, W - 18)
        if self.pos.y > H + 30:
            self.dead = True

    def draw(self, surf):
        sprite, color, _ = POWERUP_INFO[self.kind]
        bob = math.sin(self.t * 4) * 4
        pos = self.pos + Vector2(0, bob)
        add_glow(surf, pos, 34, color, 2.2, 0.7)
        img = SPRITES[sprite]
        if self.life < 3 and int(self.life * 8) % 2 == 0:
            img.set_alpha(110)
        surf.blit(img, img.get_rect(center=pos))
        img.set_alpha(255)
        pygame.draw.circle(surf, color, pos, 26, 1)


class FloatingText:
    def __init__(self, text, pos, size=26, color=C_WHITE, life=0.9,
                 vel=None, bold=True):
        self.text = text
        self.pos = Vector2(pos)
        self.size = size
        self.color = color
        self.life = life
        self.max_life = life
        self.vel = vel or Vector2(rr(-20, 20), -70)
        self.bold = bold
        self.img = render_text(text, size, color, bold).copy()

    def update(self, dt):
        self.life -= dt
        self.pos += self.vel * dt
        self.vel.y += 60 * dt

    def draw(self, surf):
        t = clamp(self.life / self.max_life, 0, 1)
        self.img.set_alpha(int(255 * min(1.0, t * 1.6)))
        surf.blit(self.img, self.img.get_rect(center=self.pos))


class Beam:
    """BOSS 激光：先预警再开火。"""
    __slots__ = ("pos", "ang", "warn", "active_t", "dur", "width", "spin",
                 "t", "dead", "fired", "len")

    def __init__(self, pos, ang, warn=1.0, dur=0.7, width=34, spin=0.0):
        self.pos = Vector2(pos)
        self.ang = ang
        self.warn = warn
        self.dur = dur
        self.width = width
        self.spin = spin
        self.t = 0.0
        self.active_t = 0.0
        self.dead = False
        self.fired = False
        self.len = H * 2.2

    def update(self, dt, game):
        self.t += dt
        self.ang += self.spin * dt
        if self.t < self.warn:
            return
        if not self.fired:
            self.fired = True
            game.audio.play("laser", 0.9)
            game.shake(10, 0.3)
        self.active_t += dt
        if self.active_t >= self.dur:
            self.dead = True

    @property
    def active(self):
        return self.t >= self.warn

    def dist_to(self, point):
        d = Vector2(point) - self.pos
        proj = d.x * math.cos(self.ang) + d.y * math.sin(self.ang)
        if proj < 0:
            return d.length() + 1e9
        perp = abs(-d.x * math.sin(self.ang) + d.y * math.cos(self.ang))
        return perp

    def draw(self, surf):
        n = dirv(self.ang)
        p2 = self.pos + n * self.len
        if not self.active:
            k = int(self.t * 12) % 2
            col = C_RED if k else C_GOLD
            pygame.draw.line(surf, col, self.pos, p2, 3)
            pygame.draw.line(surf, tint(col, 0.5), self.pos, p2, 1)
            add_glow(surf, self.pos, 30, C_RED, 2.0, 0.6)
        else:
            fade = 1.0 - max(0.0, (self.active_t - self.dur * 0.75) / 0.25) \
                if self.active_t > self.dur * 0.75 else 1.0
            w = max(4, int(self.width * fade))
            pygame.draw.line(surf, tint(C_RED, 1.2), self.pos, p2, w)
            pygame.draw.line(surf, (255, 255, 255), self.pos, p2,
                             max(2, int(w * 0.35)))
            add_glow(surf, self.pos, 46, C_RED, 1.8, 0.9 * fade)
            add_glow(surf, self.pos, 90, C_MAGENTA, 2.4, 0.4 * fade)


# ----------------------------------------------------------------------------
# BOSS
# ----------------------------------------------------------------------------
BOSS_PATTERNS = {
    0: [("spiral", 7.0), ("aimed", 5.5)],
    1: [("rings", 6.0), ("spiral", 6.0), ("minions", 4.5)],
    2: [("beams", 8.0), ("dense", 9.0), ("rings", 5.0)],
}
BOSS_COLORS = [C_CYAN, C_MAGENTA, C_RED]


class Boss:
    def __init__(self, wave_n, diff_mult=1.0):
        self.name = f"SENTINEL-{wave_n // 5:02d}"
        self.title = "深空守卫 · 核心单元"
        self.max_hp = int((2600 + wave_n * 760) * diff_mult)
        self.hp = float(self.max_hp)
        self.pos = Vector2(W / 2, -320)
        self.r = 88
        self.t = 0.0
        self.entering = True
        self.phase = 0
        self.atk_i = 0
        self.atk_t = 0.0
        self.cd = 0.0
        self.cd2 = 0.0
        self.spiral = 0.0
        self.spin = 0.0
        self.flash = 0.0
        self.dead = False
        self.diff = diff_mult
        self.attack = BOSS_PATTERNS[0][0][0]
        self.atk_dur = BOSS_PATTERNS[0][0][1]
        self.score_value = 6000 + wave_n * 1500

    @property
    def color(self):
        return BOSS_COLORS[self.phase]

    @property
    def frac(self):
        return clamp(self.hp / self.max_hp, 0.0, 1.0)

    def hurt(self, dmg, game):
        if self.dead:
            return
        self.hp -= dmg
        self.flash = 0.06
        if self.hp <= 0:
            self.hp = 0
            self.dead = True
            return
        new_phase = 0 if self.frac > 0.66 else (1 if self.frac > 0.33 else 2)
        if new_phase != self.phase:
            self.phase = new_phase
            game.on_boss_phase(self)

    # -- 各种弹幕 ---------------------------------------------------------
    def shoot(self, game, ang, speed, color=None, kind="orb", r=8, wob=0.0):
        color = color or self.color
        game.ebul.append(EBullet(self.pos + dirv(ang) * (self.r + 6),
                                 dirv(ang) * speed, color, kind, r,
                                 wob=wob))

    def _spiral_attack(self, game, arms, interval, speed, ahead=0.42):
        self.cd -= game.dt
        if self.cd <= 0:
            self.cd = interval
            self.spiral += ahead
            for k in range(arms):
                self.shoot(game, self.spiral + k * math.tau / arms, speed)

    def _aimed_attack(self, game):
        self.cd -= game.dt
        if self.cd <= 0:
            self.cd = 0.6
            p = game.player
            tgt = p.pos if p.alive else Vector2(W / 2, H * 0.8)
            a = math.atan2(tgt.y - self.pos.y, tgt.x - self.pos.x)
            for k in range(5):
                self.shoot(game, a + (k - 2) * 0.14, 330,
                           kind="needle" if k == 2 else "orb",
                           r=9 if k == 2 else 8)
            game.audio.play("shoot2", 0.5)

    def _ring_attack(self, game):
        self.cd -= game.dt
        if self.cd <= 0:
            self.cd = 1.5
            n = 26
            gap = int(self.t * 2) % 3
            for i in range(n):
                if i % 7 == gap:
                    continue
                self.shoot(game, i * math.tau / n + self.spiral, 215)
            self.spiral += 0.3
            game.audio.play("shoot2", 0.35)

    def _minion_attack(self, game):
        self.cd -= game.dt
        if self.cd <= 0:
            self.cd = 2.4
            if len(game.enemies) < 7:
                side = 1 if random.random() < 0.5 else -1
                e = Enemy("weaver", (W / 2 + side * 240, self.pos.y + 30), game)
                game.enemies.append(e)
                e2 = Enemy("swarm", (W / 2 - side * 200, self.pos.y), game)
                game.enemies.append(e2)
            a = self.t
            for i in range(8):
                self.shoot(game, a + i * math.tau / 8, 180, wob=1.4)

    def _beam_attack(self, game):
        self.cd -= game.dt
        if self.cd <= 0:
            self.cd = 2.3
            p = game.player
            tgt = p.pos if p.alive else Vector2(W / 2, H * 0.8)
            a = math.atan2(tgt.y - self.pos.y, tgt.x - self.pos.x)
            spin = rr(-0.28, 0.28) if self.atk_i % 2 else rr(-0.05, 0.05)
            game.beams.append(Beam(self.pos + dirv(a) * 40, a,
                                   warn=1.0, dur=0.75, width=40, spin=spin))
            game.audio.play("warn", 0.55)
            self.cd2 = 1.1
        self.cd2 -= game.dt
        if self.cd2 <= 0:
            self.cd2 = 1.6
            self._spiral_once(game)

    def _spiral_once(self, game, arms=3, speed=230):
        self.spiral += 0.5
        for k in range(arms):
            self.shoot(game, self.spiral + k * math.tau / arms, speed)

    # -- 主更新 -----------------------------------------------------------
    def update(self, dt, game):
        self.t += dt
        self.spin += dt
        if self.flash > 0:
            self.flash -= dt
        if self.entering:
            self.pos.y += 170 * dt
            if self.pos.y >= 330:
                self.pos.y = 330
                self.entering = False
            return
        # 缓慢的 8 字游走
        self.pos.x = W / 2 + math.sin(self.t * 0.55) * 215
        self.pos.y = 330 + math.sin(self.t * 1.1) * 46

        self.atk_t += dt
        if self.atk_t >= self.atk_dur:
            self.atk_t = 0.0
            self.atk_i += 1
            seq = BOSS_PATTERNS[self.phase]
            self.attack, self.atk_dur = seq[self.atk_i % len(seq)]
            self.cd = 0.35
            game.audio.play("ui2", 0.6)

        a = self.attack
        if a == "spiral":
            self._spiral_attack(game, 3, 0.10, 250)
        elif a == "dense":
            self._spiral_attack(game, 4, 0.075, 290, 0.5)
        elif a == "aimed":
            self._aimed_attack(game)
        elif a == "rings":
            self._ring_attack(game)
        elif a == "minions":
            self._minion_attack(game)
            self._spiral_attack(game, 2, 0.24, 200)
        elif a == "beams":
            self._beam_attack(game)

    # -- 绘制 -------------------------------------------------------------
    def draw(self, surf, game):
        col = self.color
        pos = self.pos
        pulse = 1.0 + math.sin(self.t * 4) * 0.05
        add_glow(surf, pos, int(150 * pulse), col, 2.6, 0.55)
        add_glow(surf, pos, 70, (255, 255, 255), 3.0, 0.35)

        # 外圈装甲环（三段弧）
        for i, (rr_, width, spd) in enumerate(((86, 14, 0.9),
                                               (66, 9, -1.5),
                                               (110, 6, 0.5))):
            rect = pygame.Rect(0, 0, rr_ * 2, rr_ * 2)
            rect.center = (int(pos.x), int(pos.y))
            base = self.spin * spd
            for k in range(3):
                a0 = base + k * math.tau / 3
                a1 = a0 + 1.35
                pygame.draw.arc(surf, tint(col, 1.1), rect, -a1, -a0, width)

        # 六边形壳体
        pts = []
        for i in range(6):
            a = self.spin * 0.4 + i * math.tau / 6
            pts.append((pos.x + math.cos(a) * 54,
                        pos.y + math.sin(a) * 54))
        pygame.draw.polygon(surf, tint(col, 0.35), pts)
        pygame.draw.polygon(surf, tint(col, 1.2), pts, 3)
        pts2 = []
        for i in range(6):
            a = -self.spin * 0.7 + i * math.tau / 6
            pts2.append((pos.x + math.cos(a) * 34,
                         pos.y + math.sin(a) * 34))
        pygame.draw.polygon(surf, (10, 14, 30), pts2)
        pygame.draw.polygon(surf, tint(col, 0.8), pts2, 2)

        # 核心
        core_r = int(20 + math.sin(self.t * 6) * 3)
        pygame.draw.circle(surf, tint(col, 1.6), pos, core_r + 6)
        pygame.draw.circle(surf, (255, 255, 255), pos, core_r)
        add_glow(surf, pos, 44, col, 2.0, 0.9)

        if self.flash > 0:
            ov = pygame.Surface((220, 220), pygame.SRCALPHA)
            pygame.draw.circle(ov, (255, 255, 255, 170), (110, 110), 100)
            surf.blit(ov, ov.get_rect(center=pos))


# ----------------------------------------------------------------------------
# 波次管理
# ----------------------------------------------------------------------------
def _mk(etype, x, y, game, elite=False):
    def fn():
        game.enemies.append(Enemy(etype, (x, y), game, elite=elite))
    return fn


def pat_sweep(events, n, game):
    cnt = 6 + n // 3
    for i in range(cnt):
        x = W * (0.15 + 0.7 * (i / max(1, cnt - 1)))
        events.append((0.6 + i * 0.32, _mk("weaver", x, -60, game)))


def pat_dive(events, n, game):
    cnt = 5 + n // 4
    for i in range(cnt):
        x = W / 2 + (i - (cnt - 1) / 2) * 120
        events.append((0.8 + i * 0.42, _mk("diver", x, -60, game)))


def pat_defense(events, n, game):
    for i, fx in enumerate((0.24, 0.5, 0.76)):
        events.append((0.7 + i * 0.5, _mk("turret", W * fx, -70, game,
                                          elite=(n >= 7 and i == 1))))
    for i in range(4 + n // 4):
        events.append((2.2 + i * 0.5,
                       _mk("weaver", W * rr(0.2, 0.8), -60, game)))


def pat_mines(events, n, game):
    for i in range(6 + n // 3):
        events.append((0.6 + i * 0.45,
                       _mk("mine", W * rr(0.12, 0.88), rr(-260, -60), game)))
    for i in range(2):
        events.append((2.5 + i * 1.2,
                       _mk("spinner", W * (0.3 + i * 0.4), -70, game)))


def pat_hive(events, n, game):
    for i in range(2 + (1 if n >= 6 else 0)):
        events.append((0.8 + i * 1.4,
                       _mk("splitter", W * (0.3 + 0.2 * i), -90, game)))
    for i in range(5 + n // 3):
        events.append((1.6 + i * 0.5, _mk("weaver", W * rr(0.15, 0.85),
                                          -60, game)))


def pat_ace(events, n, game):
    events.append((0.7, _mk("spinner", W * 0.5, -70, game,
                            elite=(n >= 8))))
    for i in range(2):
        events.append((1.4 + i * 0.9, _mk("turret", W * (0.25 + i * 0.5),
                                          -70, game)))
    for i in range(4 + n // 4):
        events.append((2.0 + i * 0.55, _mk("diver", W * rr(0.15, 0.85),
                                           -60, game)))


def pat_snipers(events, n, game):
    cnt = 2 + (1 if n >= 6 else 0)
    for i in range(cnt):
        events.append((0.7 + i * 0.8, _mk("sniper",
                                          W * clamp(0.18 + i * 0.32 +
                                                    rr(-0.05, 0.05),
                                                    0.1, 0.9), -70, game)))
    for i in range(4 + n // 4):
        events.append((2.6 + i * 0.5, _mk("weaver", W * rr(0.15, 0.85),
                                          -60, game)))


def pat_blinkers(events, n, game):
    for i in range(3 + n // 5):
        events.append((0.6 + i * 0.6, _mk("jumper",
                                          W * rr(0.15, 0.85), -60, game)))
    for i in range(3):
        events.append((2.6 + i * 1.0, _mk("mine",
                                          W * rr(0.15, 0.85),
                                          rr(-240, -60), game)))


def pat_lasers(events, n, game):
    cnt = 2 + (1 if n >= 7 else 0)
    for i in range(cnt):
        events.append((0.8 + i * 1.3, _mk("beamdrone",
                                          W * (0.28 + i * 0.22), -80, game,
                                          elite=(n >= 9 and i == 1))))
    for i in range(3 + n // 4):
        events.append((2.4 + i * 0.55, _mk("diver", W * rr(0.15, 0.85),
                                           -60, game)))


PATTERNS = [pat_sweep, pat_dive, pat_defense, pat_mines, pat_hive, pat_ace,
            pat_snipers, pat_blinkers, pat_lasers]


class WaveManager:
    def __init__(self, game):
        self.game = game
        self.events = []
        self.idx = 0
        self.t = 0.0
        self.phase = "idle"     # idle / run / clear / wait
        self.wait_t = 0.0

    def start(self, n):
        g = self.game
        self.events = []
        self.idx = 0
        self.t = 0.0
        self.phase = "run"
        if n % 5 == 0:
            self.events.append((1.8, g.spawn_boss))
            g.banner("warning", "WARNING", "高能量反应接近 —— BOSS 来袭")
            g.audio.play("warn", 1.0)
        else:
            pat = PATTERNS[(n - 1) % len(PATTERNS)]
            pat(self.events, n, g)
            # 高波次追加护卫
            for i in range(n // 4):
                self.events.append((3.5 + i * 0.8,
                                    _mk("swarm", W * rr(0.2, 0.8), -50, g)))
            g.banner("wave", f"WAVE {n:02d}", f"第 {n} 波 · 敌军来袭")

    def update(self, dt):
        g = self.game
        if self.phase == "idle":
            return
        if self.phase == "wait":
            self.wait_t -= dt
            if self.wait_t <= 0:
                self.start(g.wave_n)
            return
        self.t += dt
        while self.idx < len(self.events) and self.events[self.idx][0] <= self.t:
            fn = self.events[self.idx][1]
            self.idx += 1
            fn()
        if self.phase == "run" and self.idx >= len(self.events) \
                and not g.enemies and g.boss is None:
            self.phase = "wait"
            self.wait_t = 2.4
            g.on_wave_clear()


# ----------------------------------------------------------------------------
# 游戏主类
# ----------------------------------------------------------------------------
PAD = 68                      # 震动安全边距
RANKS = [(0, "D", C_DIM), (15000, "C", C_GREEN), (40000, "B", C_CYAN),
         (80000, "A", C_BLUE), (140000, "S", C_GOLD),
         (220000, "SS", C_ORANGE), (340000, "S+", C_MAGENTA)]
MENU_TITLE = ["开始游戏  START", "操作说明  HELP", "退出游戏  QUIT"]
MENU_PAUSE = ["继续游戏  RESUME", "重新开始  RESTART", "返回标题  TITLE"]


class Game:
    def __init__(self, audio, test=False):
        self.audio = audio
        self.test = test
        self.bg = Background()
        self.particles = Particles()
        self.ws = pygame.Surface((W, H))
        self.frame = pygame.Surface((W, H))
        self._big = pygame.Surface((W + PAD, H + PAD))
        self._out = None
        self._out_size = None
        self.flash_ov = self._make_flash()
        self.black_ov = self._make_black()
        self.hurt_ov = self._make_hurt()
        self.warn_ov = self._make_warn()
        self.hi = self.load_hiscore()
        self.state = "title"
        self.title_t = 0.0
        self.menu_i = 0
        self.pause_i = 0
        self.diff_i = 1
        self.diff = DIFFS[1][2], DIFFS[1][3], DIFFS[1][4]
        self.diff_name = DIFFS[1]
        self.running = True
        self.shake_mag = 0.0
        self.shake_t = 0.0
        self.shake_dur = 0.1
        self.hitstop = 0.0
        self.slowmo = 0.0
        self.flash = 0.0
        self.fade = 0.0            # 状态切换淡入淡出
        self.hurt_t = 0.0
        self.banner_kind = ""
        self.banner_txt = ""
        self.banner_sub = ""
        self.banner_t = 0.0
        self.banner_dur = 1.0
        self.pending = []
        self.inp = {}
        self._bomb_q = False
        self.dt = 1 / FPS
        self.graze_snd_t = 0.0
        self._test_i = 0
        self.reset_run()

    # -- 预制特效层（避免每帧新建 Surface） -------------------------------
    @staticmethod
    def _make_flash():
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        s.fill((255, 255, 255, 255))
        return s

    @staticmethod
    def _make_black():
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        s.fill((0, 0, 0, 255))
        return s

    @staticmethod
    def _make_hurt():
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        for i in range(6):
            a = int(80 * (1 - i / 6))
            pygame.draw.rect(s, (255, 30, 40, a),
                             (i * 6, i * 6, W - i * 12, H - i * 12), 6)
        return s

    @staticmethod
    def _make_warn():
        s = pygame.Surface((W, 190), pygame.SRCALPHA)
        s.fill((40, 6, 10, 170))
        stripe = pygame.Surface((48, 34), pygame.SRCALPHA)
        for i in range(-48, 48, 24):
            pygame.draw.line(stripe, (255, 200, 40, 235), (i, 34),
                             (i + 34, 0), 14)
        for x in range(0, W, 48):
            s.blit(stripe, (x, 0))
            s.blit(stripe, (x, 156))
        pygame.draw.rect(s, (255, 60, 60, 210), (0, 34, W, 122), 4)
        return s

    # -- 存档 -------------------------------------------------------------
    def hi_path(self):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "starfall_hiscore.json")

    def load_hiscore(self):
        try:
            with open(self.hi_path(), "r", encoding="utf-8") as f:
                return int(json.load(f).get("hi", 0))
        except Exception:
            return 0

    def save_hiscore(self):
        try:
            with open(self.hi_path(), "w", encoding="utf-8") as f:
                json.dump({"hi": int(self.hi)}, f)
        except Exception:
            pass

    # -- 开局 -------------------------------------------------------------
    def reset_run(self):
        self.player = Player(self)
        self.pbul = []
        self.ebul = []
        self.enemies = []
        self.powerups = []
        self.ftexts = []
        self.beams = []
        self.boss = None
        self.wm = WaveManager(self)
        self.score = 0
        self.combo = 0
        self.combo_t = 0.0
        self.max_combo = 0
        self.grazes = 0
        self.graze_gauge = 0.0     # 擦弹能量：攒满 100 换 1 枚炸弹
        self.kills = 0
        self.shots = 0             # 命中率统计
        self.hits = 0
        self.seen = set()          # 已图鉴的敌机类型
        self.wave_n = 1
        self.run_t = 0.0
        self.new_record = False
        self.over_t = 0.0
        self.pending = []
        self.hitstop = 0.0
        self.slowmo = 0.0
        self.flash = 0.0
        self.hurt_t = 0.0
        self.banner_t = 0.0

    def start_run(self):
        self.diff = (DIFFS[self.diff_i][2], DIFFS[self.diff_i][3],
                     DIFFS[self.diff_i][4])
        self.diff_name = DIFFS[self.diff_i]
        self.reset_run()
        self.state = "play"
        self.wm.start(1)

    # -- 通用效果 ---------------------------------------------------------
    def shake(self, mag, dur=0.3):
        if mag >= self.shake_mag or self.shake_t <= 0:
            self.shake_mag = mag
            self.shake_dur = max(0.05, dur)
            self.shake_t = dur

    def cam_offset(self):
        if self.shake_t <= 0:
            return 0, 0
        k = self.shake_t / self.shake_dur
        m = self.shake_mag * k
        return rr(-m, m), rr(-m, m)

    def banner(self, kind, txt, sub=""):
        self.banner_kind = kind
        self.banner_txt = txt
        self.banner_sub = sub
        self.banner_dur = 2.4 if kind == "warning" else 2.0
        self.banner_t = self.banner_dur

    def add_text(self, txt, pos, size=26, color=C_WHITE, life=0.9, vel=None):
        self.ftexts.append(FloatingText(txt, pos, size, color, life, vel))

    def add_score(self, n):
        self.score += int(n * self.diff[1])

    def combo_mult(self):
        return 1.0 + min(self.combo, 40) * 0.05

    def nearest_enemy(self, pos):
        best, bd = None, 1e18
        for e in self.enemies:
            d = (e.pos - pos).length_squared()
            if d < bd:
                bd, best = d, e
        if self.boss is not None:
            d = (self.boss.pos - pos).length_squared()
            if d < bd:
                bd, best = d, self.boss
        return best

    def drop_powerup(self, pos, force_big=False):
        if force_big:
            kind = pick(("P", "P", "B", "S"))
        else:
            kind = pick(("P", "P", "P", "B", "S", "R", "R"))
        self.powerups.append(PowerUp(pos, kind))

    def spawn_boss(self):
        self.boss = Boss(self.wave_n, self.diff[0])
        self._boss_seen = True
        self.banner("boss", self.boss.name, self.boss.title)
        self.shake(14, 0.8)
        self.audio.play("warn", 1.0)

    # -- 回调 -------------------------------------------------------------
    def on_enemy_killed(self, e):
        self.kills += 1
        self.combo += 1
        self.combo_t = 4.5
        self.max_combo = max(self.max_combo, self.combo)
        gain = e.score * self.combo_mult()
        self.add_score(gain)
        if self.combo > 0 and self.combo % 25 == 0:
            bonus = 1500
            self.add_score(bonus)
            self.add_text(f"COMBO x{self.combo}  +{int(bonus * self.diff[1])}",
                          (W / 2, H * 0.34), 36, C_GOLD, 1.6)
            self.audio.play("clear", 0.7)
        elif self.combo % 10 == 0:
            self.add_text(f"COMBO x{self.combo}", e.pos, 34, C_GOLD, 1.2)
            self.audio.play("ui2", 0.7)
        elif e.score >= 150 or random.random() < 0.35:
            self.add_text(f"+{int(gain * self.diff[1])}", e.pos, 22,
                          tint(e.color, 1.4), 0.8)
        if e.elite:
            self.add_text("ELITE!", e.pos + Vector2(0, -26), 24, C_GOLD, 1.0)

    def on_wave_clear(self):
        bonus = 300 * self.wave_n
        self.add_score(bonus)
        self.add_text(f"WAVE BONUS +{int(bonus * self.diff[1])}",
                      (W / 2, H * 0.4), 30, C_GOLD, 1.6)
        self.banner("clear", "WAVE CLEAR", f"第 {self.wave_n} 波清除完毕")
        self.audio.play("clear", 0.9)
        if random.random() < 0.7:
            self.drop_powerup((W * rr(0.3, 0.7), H * 0.35))
        self.wave_n += 1

    def on_boss_phase(self, boss):
        self.banner("warning", f"PHASE {boss.phase + 1}",
                    "核心过载 · 弹幕强化")
        self.shake(18, 0.7)
        self.hitstop = 0.18
        self.flash = 0.35
        self.audio.play("warn", 1.0)
        n = 20
        for i in range(n):
            self.ebul.append(EBullet(boss.pos, dirv(i * math.tau / n) * 170,
                                     boss.color, "orb", 8))
        self.particles.ring(boss.pos, boss.color, 20, 200, 0.6, 5)

    def boss_killed(self):
        b = self.boss
        if b is None:
            return
        pos = Vector2(b.pos)
        self.boss = None
        self.add_score(b.score_value)
        self.new_record = self.score > self.hi
        self.slowmo = 2.4
        self.shake(26, 1.0)
        self.hitstop = 0.28
        self.flash = 0.8
        self.banner("clear", "STAGE CLEAR", f"{b.name} 已被摧毁  "
                    f"+{int(b.score_value * self.diff[1])}")
        self.audio.play("bigboom", 1.0)
        self.audio.play("clear", 0.8)
        self.add_text(f"+{int(b.score_value * self.diff[1])}",
                      pos + Vector2(0, -60), 44, C_GOLD, 2.2)
        for i in range(16):
            self.pending.append((i * 0.14,
                                 lambda p=pos: self._spawn_boom(p)))
        for k in range(4):
            self.drop_powerup(pos + Vector2(rr(-90, 90), rr(-40, 40)))

    def _spawn_boom(self, pos):
        p = Vector2(pos.x + rr(-110, 110), pos.y + rr(-80, 80))
        self.particles.explosion(p, pick((C_CYAN, C_MAGENTA, C_GOLD)), 1.4)
        self.audio.play("boom", 0.7)
        self.shake(8, 0.3)

    def game_over(self):
        self.state = "over"
        self.over_t = 0.0
        self.banner_t = 0.0
        if self.score > self.hi:
            self.hi = int(self.score)
            self.new_record = True
            self.save_hiscore()
        self.audio.play("bigboom", 1.0)

    # -- 炸弹 -------------------------------------------------------------
    def use_bomb(self):
        self._bomb_q = False
        p = self.player
        if not p.alive or p.bombs <= 0 or self.state != "play":
            return
        p.bombs -= 1
        p.invuln = max(p.invuln, 2.2)
        self.flash = 0.75
        self.shake(22, 0.6)
        self.hitstop = 0.12
        self.audio.play("bomb", 1.0)
        # 清除弹幕 → 分数与粒子
        for b in self.ebul:
            self.add_score(6)
            self.particles.burst(b.pos, b.color, 3, (40, 200),
                                 (0.15, 0.4), (4, 9))
        self.ebul.clear()
        self.beams.clear()
        self.particles.ring(p.pos, C_GOLD, 20, 520, 0.8, 8)
        self.particles.burst(p.pos, C_GOLD, 60, (200, 900), (0.4, 1.0),
                             (5, 14))
        for e in list(self.enemies):
            e.hurt(400, self)
        if self.boss is not None:
            self.boss.hurt(320, self)
            if self.boss.dead:
                self.boss_killed()

    # -- 收集道具 ---------------------------------------------------------
    def collect(self, pu):
        kind = pu.kind
        pos = pu.pos
        if kind == "P":
            if self.player.power < 5:
                self.player.power += 1
                self.add_text(f"POWER {self.player.power}/5", pos, 30, C_GOLD)
            else:
                self.add_score(1200)
                self.add_text("MAX POWER +1200", pos, 26, C_GOLD)
        elif kind == "B":
            if self.player.bombs < 5:
                self.player.bombs += 1
                self.add_text(f"BOMB +1", pos, 30, C_MAGENTA)
            else:
                self.add_score(800)
                self.add_text("BOMB MAX +800", pos, 26, C_MAGENTA)
        elif kind == "S":
            self.player.shield = 1
            self.player.shield_t = 12.0
            self.add_text("SHIELD 护盾", pos, 30, C_CYAN)
        elif kind == "R":
            self.player.rapid_t = 9.0
            self.add_text("RAPID 急速", pos, 30, C_GREEN)
        self.audio.play("power", 0.9)
        self.particles.burst(pos, POWERUP_INFO[kind][1], 20, (80, 380))
        self.particles.ring(pos, POWERUP_INFO[kind][1], 8, 90, 0.45)

    def damage_player(self):
        p = self.player
        if not p.hit(self):
            return False
        p.lives -= 1
        # 弹幕转成粒子
        for b in self.ebul:
            self.particles.burst(b.pos, b.color, 2, (30, 140), (0.1, 0.3),
                                 (3, 7))
        self.ebul.clear()
        self.combo = 0
        self.combo_t = 0
        self.hurt_t = 1.4
        if p.lives <= 0:
            p.alive = False
            p.lives = 0
            p.die(self)
            self.pending.append((1.1, self._deferred_over))
        else:
            p.die(self)
            # 经典掉落：阵亡时留下一个火力道具
            self.powerups.append(PowerUp(
                (clamp(p.pos.x, 40, W - 40), clamp(p.pos.y, 80, H - 80)), "P"))
            self.add_text(f"LOSE  剩余 {p.lives} 命", p.pos, 30, C_RED, 1.4)
        return True

    def _deferred_over(self):
        self.game_over()

    # -- 输入 -------------------------------------------------------------
    def read_input(self):
        if self.test:
            self._test_i += 1
            t = self._test_i
            inp = {
                "left": (t // 40) % 4 == 0,
                "right": (t // 40) % 4 == 2,
                "up": (t // 70) % 5 == 0,
                "down": (t // 70) % 5 == 3,
                "fire": True,
                "focus": (t // 200) % 7 == 0,
                "bomb_pressed": self._bomb_q,
            }
            if t % 420 == 0:
                inp["bomb_pressed"] = True
            return inp
        k = pygame.key.get_pressed()
        return {
            "left": bool(k[pygame.K_LEFT] or k[pygame.K_a]),
            "right": bool(k[pygame.K_RIGHT] or k[pygame.K_d]),
            "up": bool(k[pygame.K_UP] or k[pygame.K_w]),
            "down": bool(k[pygame.K_DOWN] or k[pygame.K_s]),
            "fire": bool(k[pygame.K_z] or k[pygame.K_SPACE] or k[pygame.K_j]),
            "focus": bool(k[pygame.K_LSHIFT] or k[pygame.K_RSHIFT]),
            "bomb_pressed": self._bomb_q,
        }

    def menu_move(self, d, n, attr="menu_i"):
        setattr(self, attr, (getattr(self, attr) + d) % n)
        self.audio.play("ui", 0.8)

    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        k = e.key
        confirm = k in (pygame.K_RETURN, pygame.K_z, pygame.K_SPACE,
                        pygame.K_KP_ENTER)
        if k == pygame.K_m:
            self.audio.toggle()
            return
        st = self.state
        if st == "title":
            if k in (pygame.K_UP, pygame.K_w):
                self.menu_move(-1, len(MENU_TITLE))
            elif k in (pygame.K_DOWN, pygame.K_s):
                self.menu_move(1, len(MENU_TITLE))
            elif k in (pygame.K_LEFT, pygame.K_a):
                self.diff_i = (self.diff_i - 1) % len(DIFFS)
                self.audio.play("ui", 0.8)
            elif k in (pygame.K_RIGHT, pygame.K_d):
                self.diff_i = (self.diff_i + 1) % len(DIFFS)
                self.audio.play("ui", 0.8)
            elif confirm:
                self.audio.play("ui2", 0.9)
                if self.menu_i == 0:
                    self.start_run()
                elif self.menu_i == 1:
                    self.state = "help"
                else:
                    self.running = False
        elif st == "help":
            if confirm or k == pygame.K_ESCAPE:
                self.state = "title"
                self.audio.play("ui", 0.9)
        elif st == "play":
            if k in (pygame.K_ESCAPE, pygame.K_p):
                self.state = "pause"
                self.pause_i = 0
                self.banner_t = 0.0
                self.audio.play("ui", 0.9)
            elif k in (pygame.K_x, pygame.K_k):
                self._bomb_q = True
        elif st == "pause":
            if k in (pygame.K_UP, pygame.K_w):
                self.menu_move(-1, len(MENU_PAUSE), "pause_i")
            elif k in (pygame.K_DOWN, pygame.K_s):
                self.menu_move(1, len(MENU_PAUSE), "pause_i")
            elif k == pygame.K_ESCAPE:
                self.state = "play"
                self.audio.play("ui", 0.9)
            elif confirm:
                self.audio.play("ui2", 0.9)
                if self.pause_i == 0:
                    self.state = "play"
                elif self.pause_i == 1:
                    self.start_run()
                else:
                    self.state = "title"
                    self.bg.update(0.0)
        elif st == "over":
            if k == pygame.K_r:
                self.start_run()
            elif confirm or k == pygame.K_ESCAPE:
                self.state = "title"
                self.audio.play("ui", 0.9)

    # -- 更新 -------------------------------------------------------------
    def update(self, dt):
        self.real_dt = dt
        # 状态切换 → 淡入
        if getattr(self, "_shown_state", None) != self.state:
            self._shown_state = self.state
            self.fade = 1.0
        if self.fade > 0:
            self.fade = max(0.0, self.fade - dt * 3.2)
        if self.state in ("title", "help"):
            self.title_t += dt
            self.bg.update(dt, 0.7)
            self.particles.update(dt)
            return
        if self.state in ("pause", "over"):
            if self.state == "over":
                self.over_t += dt
                self.bg.update(dt, 0.35)
                self.particles.update(dt)
                for t in self.ftexts:
                    t.update(dt)
                self.ftexts = [t for t in self.ftexts if t.life > 0]
                self._tick_pending(dt)
            return
        # ---- play ----
        if self.hitstop > 0:
            self.hitstop -= dt
            dt = 0.0
        elif self.slowmo > 0:
            self.slowmo -= dt
            dt *= 0.32
        self.dt = dt
        self.run_t += self.real_dt
        self.bg.update(dt, 1.0)
        if self.shake_t > 0:
            self.shake_t -= dt
        if self.flash > 0:
            self.flash -= dt * 2.2
        if self.hurt_t > 0:
            self.hurt_t -= dt
        if self.banner_t > 0:
            self.banner_t -= dt
        if self.graze_snd_t > 0:
            self.graze_snd_t -= dt
        if self.combo_t > 0:
            self.combo_t -= dt
            if self.combo_t <= 0:
                self.combo = 0

        self._tick_pending(dt)
        self.inp = self.read_input()
        self.wm.update(dt)
        if self.boss is not None:
            self.boss.update(dt, self)
            if self.boss is not None and self.boss.dead:
                self.boss_killed()
        for b in list(self.beams):
            b.update(dt, self)
            if b.dead:
                self.beams.remove(b)
        self.player.update(dt, self)
        for b in self.pbul:
            b.update(dt, self)
        for b in self.ebul:
            b.update(dt, self)
        for e in list(self.enemies):
            e.update(dt, self)
        for pu in self.powerups:
            pu.update(dt, self)
        for t in self.ftexts:
            t.update(dt)
        self.particles.update(dt)
        self.collide(dt)
        # 清理
        self.pbul = [b for b in self.pbul if not b.dead]
        self.ebul = [b for b in self.ebul if not b.dead]
        self.enemies = [e for e in self.enemies if not e.dead]
        self.powerups = [p for p in self.powerups if not p.dead]
        self.ftexts = [t for t in self.ftexts if t.life > 0]

    def _tick_pending(self, dt):
        if not self.pending:
            return
        fire = []
        rest = []
        for t, fn in self.pending:
            t -= dt
            if t <= 0:
                fire.append(fn)
            else:
                rest.append((t, fn))
        self.pending = rest
        for fn in fire:
            fn()

    # -- 碰撞 -------------------------------------------------------------
    def collide(self, dt):
        p = self.player
        # 玩家子弹 vs 敌人 / BOSS
        targets = self.enemies + ([self.boss] if self.boss else [])
        for b in self.pbul:
            if b.dead:
                continue
            for t in targets:
                if getattr(t, "dead", False):
                    continue
                rrsum = t.r + b.r
                if (t.pos - b.pos).length_squared() <= rrsum * rrsum:
                    if b.kind == "missile":
                        self.particles.explosion(b.pos, C_ORANGE, 1.0)
                        self.audio.play("boom", 0.5)
                        self.shake(5, 0.15)
                        for t2 in targets:
                            if getattr(t2, "dead", False):
                                continue
                            d = (t2.pos - b.pos).length()
                            if d < 110:
                                t2.hurt(b.dmg * (1.0 - d / 160), self)
                    else:
                        t.hurt(b.dmg, self)
                        self.particles.burst(b.pos, C_CYAN, 4, (60, 240),
                                             (0.08, 0.2), (3, 6))
                    self.hits += 1
                    b.dead = True
                    break
        # BOSS 死亡处理
        if self.boss is not None and self.boss.dead:
            self.boss_killed()
        # 敌弹 vs 玩家（含擦弹）
        if p.alive:
            pr = p.r
            for b in self.ebul:
                if b.dead:
                    continue
                d2 = (b.pos - p.pos).length_squared()
                hit_r = pr + b.r
                if d2 <= hit_r * hit_r:
                    if self.damage_player():
                        b.dead = True
                elif not b.grazed:
                    gr = hit_r + 30
                    if d2 <= gr * gr:
                        b.grazed = True
                        self.grazes += 1
                        self.add_score(10)
                        self.particles.burst(b.pos, (255, 255, 255), 3,
                                             (40, 160), (0.1, 0.25), (3, 6))
                        if self.graze_snd_t <= 0:
                            self.audio.play("graze", 0.7)
                            self.graze_snd_t = 0.14
                        # 擦弹能量槽：攒满换炸弹
                        self.graze_gauge += 1
                        if self.graze_gauge >= 100:
                            self.graze_gauge = 0
                            if p.bombs < 5:
                                p.bombs += 1
                                self.add_text("GRZ BONUS  炸弹 +1",
                                              p.pos + Vector2(0, -70), 34,
                                              C_MAGENTA, 1.6)
                            else:
                                self.add_score(3000)
                                self.add_text("GRZ BONUS  +3000",
                                              p.pos + Vector2(0, -70), 34,
                                              C_MAGENTA, 1.6)
                            self.audio.play("power", 1.0)
                            self.particles.ring(p.pos, C_MAGENTA, 20, 200,
                                                0.6, 5)
            # 激光 vs 玩家
            for bm in self.beams:
                if bm.active and bm.dist_to(p.pos) < bm.width / 2 + pr:
                    self.damage_player()
            # 敌人碰撞
            for e in list(self.enemies):
                if e.dead:
                    continue
                rrsum = e.r + pr
                if (e.pos - p.pos).length_squared() <= rrsum * rrsum:
                    if self.damage_player():
                        e.hurt(60, self)
            # BOSS 碰撞
            if self.boss is not None and not self.boss.entering:
                if (self.boss.pos - p.pos).length_squared() <= \
                        (self.boss.r + pr) ** 2:
                    self.damage_player()
        # 道具
        for pu in self.powerups:
            if pu.dead or not p.alive:
                continue
            if (pu.pos - p.pos).length_squared() <= (26 + p.r) ** 2:
                pu.dead = True
                self.collect(pu)

    # -- 绘制总控 ---------------------------------------------------------
    def draw(self, screen, win_size):
        self.frame.fill(C_BG)
        if self.state in ("play", "pause", "over"):
            self.draw_world()
        else:
            self.draw_menu_world()
        frame = self.frame
        if self.state == "title":
            self.draw_title(frame)
        elif self.state == "help":
            self.draw_help(frame)
        elif self.state == "play":
            self.draw_hud(frame)
        elif self.state == "pause":
            self.draw_hud(frame)
            self.draw_pause(frame)
        elif self.state == "over":
            self.draw_hud(frame)
            self.draw_over(frame)
        # 全屏特效
        if self.fade > 0:
            self.black_ov.set_alpha(int(255 * clamp(self.fade, 0, 1)))
            frame.blit(self.black_ov, (0, 0))
        if self.flash > 0:
            self.flash_ov.set_alpha(int(255 * clamp(self.flash, 0, 1)))
            frame.blit(self.flash_ov, (0, 0))
        if self.hurt_t > 0:
            k = clamp(self.hurt_t / 1.4, 0, 1)
            self.hurt_ov.set_alpha(int(255 * k))
            frame.blit(self.hurt_ov, (0, 0))
        # 输出到窗口（缩放 + 暗角）
        if win_size != (W, H):
            if self._out_size != win_size:
                self._out_size = win_size
                self._out = pygame.Surface(win_size)
            out = pygame.transform.scale(frame, win_size, self._out)
        else:
            out = frame
        out.blit(self.vignette_at(win_size), (0, 0))
        screen.blit(out, (0, 0))

    def vignette_at(self, size):
        if getattr(self, "_vig_key", None) != size:
            self._vig_key = size
            self._vig = pygame.transform.scale(self.bg.vignette, size)
        return self._vig

    def draw_world(self):
        ox, oy = self.cam_offset()
        shake = bool(ox or oy)
        tgt = self.ws if shake else self.frame
        self.bg.draw(tgt)
        for pu in self.powerups:
            pu.draw(tgt)
        for e in self.enemies:
            e.draw(tgt, self)
        if self.boss is not None:
            self.boss.draw(tgt, self)
        for bm in self.beams:
            bm.draw(tgt)
        self.player.draw(tgt, self)
        for b in self.pbul:
            b.draw(tgt)
        for b in self.ebul:
            b.draw(tgt)
        self.particles.draw(tgt)
        for t in self.ftexts:
            t.draw(tgt)
        if shake:
            pygame.transform.scale(self.ws, (W + PAD, H + PAD), self._big)
            self.frame.blit(self._big,
                            (-PAD // 2 + int(ox), -PAD // 2 + int(oy)))

    def draw_menu_world(self):
        self.bg.draw(self.ws)
        # 漂浮的小船装饰
        t = self.title_t
        ship = SPRITES["player"]
        x = W * 0.5 + math.sin(t * 0.6) * 250
        y = H * 0.62 + math.sin(t * 1.3) * 40
        for i in range(14):
            a = 1 - i / 14
            add_glow(self.ws, (x, y + i * 16), int(16 + i), C_CYAN, 2.0,
                     0.35 * a)
        add_glow(self.ws, (x, y + 14), 60, C_CYAN, 2.4, 0.6)
        img = pygame.transform.rotate(ship, -math.sin(t * 0.6) * 10)
        self.ws.blit(img, img.get_rect(center=(x, y)))
        # 远处敌机
        for i in range(5):
            ex = (W * (0.15 + i * 0.18) + math.sin(t * 0.7 + i) * 60)
            ey = (t * 60 + i * 320) % (H + 200) - 100
            eimg = SPRITES["weaver"]
            self.ws.blit(eimg, eimg.get_rect(center=(ex, ey)))
        self.frame.blit(self.ws, (0, 0))
        self.particles.draw(self.frame)

    # -- 标题界面 ---------------------------------------------------------
    def draw_title(self, f):
        t = self.title_t
        logo = glow_text(GAME_TITLE, 132, C_WHITE, True, C_CYAN)
        ly = 250 + math.sin(t * 1.6) * 8
        logo.set_alpha(255)
        f.blit(logo, logo.get_rect(center=(W / 2, ly)))
        sub = render_text(GAME_SUB, 32, C_CYAN, True)
        f.blit(sub, sub.get_rect(center=(W / 2, ly + 96)))
        line = pygame.Surface((420, 3), pygame.SRCALPHA)
        line.fill((86, 226, 255, 160))
        f.blit(line, line.get_rect(center=(W / 2, ly + 140)))
        # 菜单
        my = 760
        for i, item in enumerate(MENU_TITLE):
            sel = i == self.menu_i
            col = C_GOLD if sel else C_TEXT
            size = 46 if sel else 38
            img = render_text(item, size, col, sel)
            if sel:
                add_glow(f, (W / 2, my + i * 92), 130, C_GOLD, 2.6, 0.35)
            r = img.get_rect(center=(W / 2, my + i * 92))
            f.blit(render_text(item, size, (0, 0, 0), sel), (r.x + 2, r.y + 2))
            f.blit(img, r)
            if sel:
                draw_tri(f, (r.left - 46, my + i * 92), 16, C_GOLD, 1)
        # 难度
        dy = my + len(MENU_TITLE) * 92 + 60
        dname = DIFFS[self.diff_i]
        txt = f"难度    {dname[0]} {dname[1]}"
        img = render_text(txt, 34, C_GREEN, True)
        r = img.get_rect(center=(W / 2, dy))
        f.blit(img, r)
        draw_tri(f, (r.left - 44, dy), 13, C_GREEN, -1)
        draw_tri(f, (r.right + 44, dy), 13, C_GREEN, 1)
        # 底部信息
        draw_text(f, f"HI-SCORE  {fmt(self.hi)}", (W / 2, dy + 90), 30,
                  C_GOLD, "center", True)
        draw_text(f, "方向键/WASD 选择 · Enter 确认 · Z/空格 射击 · "
                  "Shift 低速 · X 炸弹", (W / 2, H - 130), 24, C_DIM)
        draw_text(f, "Esc 暂停 · M 静音 · F 全屏", (W / 2, H - 96), 24, C_DIM)
        draw_text(f, "pygame · 纯程序化绘制与合成音效 · 无外部素材",
                  (W / 2, H - 54), 22, (90, 104, 140))

    def draw_help(self, f):
        self.draw_panel(f, pygame.Rect(70, 150, W - 140, H - 340))
        draw_text(f, "操作说明  HOW TO PLAY", (W / 2, 200), 46, C_GOLD,
                  "center", True)
        rows = [
            ("移动", "方向键 / WASD", C_CYAN),
            ("射击", "Z / 空格 / J（按住连发）", C_CYAN),
            ("低速精准", "Shift（显示判定点）", C_GREEN),
            ("炸弹", "X / K（清屏 + 大范围伤害）", C_MAGENTA),
            ("暂停", "Esc / P", C_DIM),
            ("全屏 / 静音", "F / M", C_DIM),
        ]
        y = 300
        for name, desc, col in rows:
            draw_text(f, name, (130, y), 30, col, "left", True)
            draw_text(f, desc, (400, y), 30, C_TEXT, "left")
            y += 56
        y += 24
        draw_text(f, "道具", (130, y), 32, C_GOLD, "left", True)
        y += 54
        for key, col, desc in (("P", C_GOLD, "火力升级（最高 5 级，5 级带导弹）"),
                               ("B", C_MAGENTA, "补充炸弹（上限 5）"),
                               ("S", C_CYAN, "护盾：抵挡一次伤害（12 秒）"),
                               ("R", C_GREEN, "急速：射速翻倍（9 秒）")):
            img = SPRITES[f"pu_{key}"]
            f.blit(img, img.get_rect(center=(150, y + 16)))
            draw_text(f, desc, (195, y + 2), 27, col, "left")
            y += 52
        y += 26
        draw_text(f, "战斗要点", (130, y), 32, C_GOLD, "left", True)
        y += 54
        tips = [
            "· 连击越高分数倍率越高，4.5 秒内没有击杀会重置。",
            "· 贴近敌弹而不被击中 = 擦弹，攒满 100 次能量换一枚炸弹。",
            "· 每 5 波出现 BOSS，HUD 会显示它当前的招式名称。",
            "· 受击会掉落一格火力（并在原地留下 P），注意拾取恢复。",
            "· Shift 低速移动可以看清自己的判定点。",
            "· 新敌机首次出现会弹出图鉴：狙击线、红圈、激光都要先躲预警。",
            "· 精英敌机带青色能量护甲，破甲前伤害会被完全吸收。",
            "· 每 25 连击额外奖励 1500 分，别让连击断掉。",
        ]
        for tip in tips:
            draw_text(f, tip, (130, y), 26, C_TEXT, "left")
            y += 44
        draw_text(f, "按 Enter / Esc 返回", (W / 2, H - 210), 30, C_GREEN,
                  "center", True)

    def draw_panel(self, f, rect, alpha=170, border=C_CYAN):
        ov = pygame.Surface(rect.size, pygame.SRCALPHA)
        ov.fill((10, 14, 34, alpha))
        pygame.draw.rect(ov, (*border, 190), (0, 0, rect.w, rect.h), 3,
                         border_radius=14)
        pygame.draw.rect(ov, (0, 0, 0, 90), (6, 6, rect.w - 12, rect.h - 12),
                         1, border_radius=10)
        f.blit(ov, rect.topleft)

    # -- 暂停 / 结算 ------------------------------------------------------
    def draw_pause(self, f):
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((4, 6, 16, 165))
        f.blit(ov, (0, 0))
        draw_text(f, "PAUSED", (W / 2, 480), 96, C_WHITE, "center", True)
        draw_text(f, "暂 停", (W / 2, 600), 44, C_CYAN, "center", True)
        for i, item in enumerate(MENU_PAUSE):
            sel = i == self.pause_i
            img = render_text(item, 42 if sel else 34,
                              C_GOLD if sel else C_TEXT, sel)
            r = img.get_rect(center=(W / 2, 800 + i * 86))
            if sel:
                add_glow(f, (W / 2, 800 + i * 86), 120, C_GOLD, 2.6, 0.3)
                f.blit(render_text(item, 42, (0, 0, 0), True),
                       (r.x + 2, r.y + 2))
                draw_tri(f, (r.left - 44, 800 + i * 86), 15, C_GOLD, 1)
            f.blit(img, r)

    def draw_over(self, f):
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((10, 4, 12, 175))
        f.blit(ov, (0, 0))
        self.draw_panel(f, pygame.Rect(90, 260, W - 180, 760),
                        190, C_RED)
        draw_text(f, "GAME OVER", (W / 2, 330), 76, C_RED, "center", True)
        draw_text(f, "任 务 失 败", (W / 2, 440), 34, C_DIM, "center", True)
        stats = [
            ("SCORE", fmt(self.score), C_GOLD),
            ("HI-SCORE", fmt(self.hi), C_GOLD),
            ("最大连击", f"x{self.max_combo}", C_CYAN),
            ("擦弹", str(self.grazes), C_GREEN),
            ("击破", str(self.kills), C_TEXT),
            ("命中率",
             (f"{min(100.0, self.hits / self.shots * 100):.1f}%"
              f"  ({self.hits}/{self.shots})" if self.shots else "—"),
             C_ORANGE),
            ("到达波次", f"WAVE {self.wave_n:02d}", C_MAGENTA),
            ("用时", f"{int(self.run_t // 60):02d}:{int(self.run_t % 60):02d}",
             C_TEXT),
            ("评价", rank_of(self.score)[0], rank_of(self.score)[2]),
        ]
        y = 500
        for name, val, col in stats:
            draw_text(f, name, (170, y), 29, C_DIM, "left")
            draw_text(f, val, (W - 170, y), 31, col, "right", True)
            y += 50
        if self.new_record:
            k = int(self.over_t * 6) % 2
            draw_text(f, "★ 新纪录 NEW RECORD ★", (W / 2, y + 16), 36,
                      C_GOLD if k else C_ORANGE, "center", True)
        draw_text(f, "Enter 返回标题   ·   R 再来一局", (W / 2, 1070), 30,
                  C_GREEN, "center", True)

    # -- HUD --------------------------------------------------------------
    def draw_hud(self, f):
        p = self.player
        # 分数
        draw_text(f, "SCORE", (36, 26), 24, C_DIM, "left", True)
        draw_text(f, fmt(self.score), (36, 54), 46, C_WHITE, "left", True)
        draw_text(f, f"HI {fmt(max(self.hi, self.score))}", (36, 108), 24,
                  C_GOLD, "left", True)
        # 波次 / 时间
        draw_text(f, f"WAVE {self.wave_n:02d}", (W - 36, 26), 30, C_CYAN,
                  "right", True)
        draw_text(f, f"{int(self.run_t // 60):02d}:{int(self.run_t % 60):02d}",
                  (W - 36, 64), 26, C_DIM, "right")
        draw_text(f, self.diff_name[1], (W - 36, 100), 22,
                  C_GREEN if self.diff_i == 0 else
                  (C_GOLD if self.diff_i == 1 else C_RED), "right", True)
        # 连击（快断连时红字闪烁预警）
        if self.combo > 1:
            warn = self.combo >= 10 and self.combo_t < 1.3
            blink = int(self.run_t * 10) % 2 == 0
            col = C_RED if (warn and blink) else (
                C_GOLD if self.combo >= 30 else (
                    C_CYAN if self.combo >= 10 else C_WHITE))
            draw_text(f, f"x{self.combo}", (36, 168), 52, col, "left", True)
            draw_text(f, "COMBO", (36, 228), 24,
                      C_RED if warn else C_DIM, "left", True)
            w = 130 * clamp(self.combo_t / 4.5, 0, 1)
            pygame.draw.rect(f, (30, 36, 60), (36, 258, 130, 6),
                             border_radius=3)
            pygame.draw.rect(f, col, (36, 258, int(w), 6), border_radius=3)
            draw_text(f, f"倍率 x{self.combo_mult():.2f}", (36, 274), 22,
                      C_DIM, "left")
        # 评价
        rank, _, rcol = rank_of(self.score)
        add_glow(f, (W - 78, 200), 56, rcol, 2.4, 0.5)
        draw_text(f, rank, (W - 36, 168), 56, rcol, "right", True)
        draw_text(f, "RANK", (W - 36, 234), 22, C_DIM, "right", True)
        draw_text(f, f"擦弹 {self.grazes}", (W - 36, 274), 24, C_GREEN,
                  "right", True)
        # 擦弹能量槽（攒满 100 → 炸弹 +1）
        gw = 210
        gk = clamp(self.graze_gauge / 100.0, 0, 1)
        draw_text(f, f"GRZ {int(self.graze_gauge)}/100", (W - 36, 312), 21,
                  C_MAGENTA if gk > 0.6 else C_DIM, "right",
                  gk > 0.6)
        pygame.draw.rect(f, (30, 36, 60), (W - 36 - gw, 338, gw, 8),
                         border_radius=4)
        if gk > 0:
            pygame.draw.rect(f, C_MAGENTA, (W - 36 - gw, 338,
                                            int(gw * gk), 8),
                             border_radius=4)
        # BOSS 血条
        if self.boss is not None:
            bx, bw = 120, W - 240
            by = 132
            draw_text(f, self.boss.name, (W / 2, 96), 28, C_RED, "center",
                      True)
            pygame.draw.rect(f, (28, 12, 20), (bx, by, bw, 20),
                             border_radius=6)
            frac = self.boss.frac
            col = BOSS_COLORS[self.boss.phase]
            pygame.draw.rect(f, tint(col, 0.5),
                             (bx, by, int(bw * frac), 20), border_radius=6)
            pygame.draw.rect(f, (255, 255, 255),
                             (bx + 2, by + 2, max(0, int(bw * frac) - 4), 7),
                             border_radius=3)
            pygame.draw.rect(f, col, (bx, by, bw, 20), 2, border_radius=6)
            for fr in (0.33, 0.66):
                x = bx + int(bw * fr)
                pygame.draw.line(f, (10, 10, 20), (x, by), (x, by + 20), 3)
            # 阶段 + 当前招式
            draw_text(f, f"PHASE {self.boss.phase + 1}/3  ·  "
                         f"{ATTACK_NAMES.get(self.boss.attack, '')}",
                      (W / 2, 178), 25, tint(col, 1.3), "center", True)
        elif self.enemies:
            # 剩余敌机数
            draw_text(f, f"ENEMY {len(self.enemies):02d}", (W - 36, 134), 22,
                      C_ORANGE, "right", True)
        # 命 / 炸弹
        y = H - 74
        # 残命预警
        if p.lives <= 1 and self.state == "play" and int(self.run_t * 6) % 2:
            add_glow(f, (74, y + 14), 54, C_RED, 2.4, 0.55)
            draw_text(f, "DANGER", (36, y - 36), 26, C_RED, "left", True)
        small = SPRITES["player_small"]
        for i in range(p.lives):
            f.blit(small, (36 + i * 40, y))
        draw_text(f, f"x{p.lives}", (40 + max(1, p.lives) * 40, y + 6), 26,
                  C_TEXT, "left", True)
        for i in range(p.bombs):
            pygame.draw.circle(f, C_MAGENTA, (300 + i * 34, y + 17), 12)
            pygame.draw.circle(f, (255, 255, 255), (300 + i * 34, y + 17),
                               12, 2)
            pygame.draw.circle(f, (255, 255, 255), (300 + i * 34, y + 17), 4)
        if p.bombs == 0:
            draw_text(f, "炸弹耗尽", (288, y + 6), 24, (140, 60, 90), "left")
        # 火力
        draw_text(f, f"POWER {p.power}/5", (W - 36, y - 4), 26, C_GOLD,
                  "right", True)
        for i in range(5):
            col = C_GOLD if i < p.power else (34, 40, 66)
            r = pygame.Rect(W - 36 - (4 - i) * 34, y + 30, 28, 12)
            pygame.draw.rect(f, col, r, border_radius=3)
        if p.rapid_t > 0:
            w = int(200 * p.rapid_t / 9.0)
            draw_text(f, f"RAPID {p.rapid_t:.1f}s", (W - 36, y + 56), 22,
                      C_GREEN, "right", True)
            pygame.draw.rect(f, (24, 60, 40), (W - 236, y + 84, 200, 6),
                             border_radius=3)
            pygame.draw.rect(f, C_GREEN, (W - 236, y + 84, w, 6),
                             border_radius=3)
        if p.shield > 0:
            draw_text(f, f"SHIELD {p.shield_t:.0f}s", (W - 36, y + 96), 22,
                      C_CYAN, "right", True)
        # 判定点提示
        if p.alive and p.focus:
            draw_text(f, "FOCUS", (W / 2, H - 118), 24, C_RED, "center", True)
        # 横幅（仅游戏中显示）
        if self.state == "play":
            self.draw_banner(f)

    def draw_banner(self, f):
        if self.banner_t <= 0:
            return
        k = self.banner_t / self.banner_dur
        fade = clamp(min((1 - k) * 5, k * 5 + 0.2), 0, 1)
        kind = self.banner_kind
        cy = 560
        if kind == "warning":
            a = int(220 * fade)
            self.warn_ov.set_alpha(a)
            f.blit(self.warn_ov, (0, cy - 95))
            blink = int(self.banner_t * 6) % 2
            col = C_GOLD if blink else C_RED
            img = glow_text(self.banner_txt, 76, col, True, col)
            img.set_alpha(a)
            r = img.get_rect(center=(W / 2, cy))
            f.blit(img, r)
            sub = render_text(self.banner_sub, 30, C_WHITE, True).copy()
            sub.set_alpha(a)
            f.blit(sub, sub.get_rect(center=(W / 2, cy + 56)))
        else:
            col = {"boss": C_RED, "clear": C_GREEN, "wave": C_CYAN,
                   "phase": C_GOLD}.get(kind, C_WHITE)
            a = int(255 * fade)
            img = glow_text(self.banner_txt, 72, C_WHITE, True, col)
            img.set_alpha(a)
            f.blit(img, img.get_rect(center=(W / 2, cy)))
            if self.banner_sub:
                sub = render_text(self.banner_sub, 30, col, True).copy()
                sub.set_alpha(a)
                f.blit(sub, sub.get_rect(center=(W / 2, cy + 58)))
            if fade > 0.04:
                pygame.draw.line(f, tint(col, 0.8 * fade),
                                 (W / 2 - 180, cy + 92),
                                 (W / 2 + 180, cy + 92), 2)


def rank_of(score):
    r = RANKS[0]
    for th, name, col in RANKS:
        if score >= th:
            r = (name, th, col)
    return r


# ----------------------------------------------------------------------------
# 图标 / 窗口 / 主循环
# ----------------------------------------------------------------------------
def make_icon():
    s = pygame.Surface((48, 48), pygame.SRCALPHA)
    ship = SPRITES["player"]
    ship = pygame.transform.smoothscale(ship, (44, 44))
    s.blit(ship, (2, 2))
    return s


def compute_window_size():
    try:
        dw, dh = pygame.display.get_desktop_sizes()[0]
    except Exception:
        dw, dh = 1920, 1080
    k = min(1.0, (dh * 0.96) / H, (dw * 0.96) / W)
    return max(360, int(W * k)), max(520, int(H * k))


def key_event(key):
    return pygame.event.Event(pygame.KEYDOWN, {"key": key, "mod": 0})


SELFTEST_FRAMES = 2400


def selftest_step(game, i):
    """按脚本驱动一局游戏，覆盖各状态与关键系统。"""
    if not hasattr(game, "_visited"):
        game._visited = set()
    game._visited.add(game.state)
    if game.state == "play" and i % 30 == 0:
        game.player.invuln = max(game.player.invuln, 1.2)   # 自检无敌
    scr = []
    if i == 20:
        scr.append(pygame.K_RETURN)          # 标题 → 开始
    elif i == 70:
        scr.append(pygame.K_ESCAPE)          # 暂停
    elif i == 90:
        scr.append(pygame.K_RETURN)          # 继续
    elif i == 150:
        game.wave_n = 5                      # 直接跳到 BOSS 波
        game.enemies.clear()
        game.wm.start(5)
    elif i == 300:
        game._bomb_q = True                  # 炸弹
    elif i == 700:
        game.player.lives = 1
        game.player.invuln = 0.0
        game.player.shield = 0.0
        game.damage_player()                 # 触发游戏结束
    elif i == 830:
        scr.append(pygame.K_RETURN)          # 结算 → 标题
    elif i == 860:
        scr.append(pygame.K_DOWN)
    elif i == 870:
        scr.append(pygame.K_RETURN)          # 帮助
    elif i == 920:
        scr.append(pygame.K_ESCAPE)          # 帮助 → 标题
    elif i == 960:
        game.diff_i = 2
        game.menu_i = 0
        scr.append(pygame.K_RETURN)          # 再开一局（HARD）
    elif i == 1010:
        # 逐个投放所有敌机，覆盖全部行为分支
        for n, et in enumerate(("weaver", "diver", "turret", "mine",
                                "spinner", "splitter", "swarm", "sniper",
                                "jumper", "beamdrone")):
            e = Enemy(et, (W * (0.08 + n * 0.09), -70 - n * 90), game)
            game.enemies.append(e)
    elif i == 1120:
        game._bomb_q = True                  # 再放一次炸弹
    elif i == 1300:
        scr.append(pygame.K_ESCAPE)          # 暂停
    elif i == 1330:
        scr.append(pygame.K_DOWN)            # 选择“重新开始”
    elif i == 1340:
        scr.append(pygame.K_RETURN)          # 重开一局
    elif i == 1500:
        # 直接投放一束激光，覆盖 Beam 分支
        game.beams.append(Beam(Vector2(W / 2, 320), math.pi / 2,
                               warn=0.5, dur=0.6))
    for k in scr:
        game.handle_event(key_event(k))


def main():
    global screen, win_size
    pygame.mixer.pre_init(SR, -16, 2, 512)
    pygame.init()
    build_sprites()
    audio = Audio()
    pygame.display.set_caption(f"{GAME_TITLE} · 星陨")
    try:
        pygame.display.set_icon(make_icon())
    except Exception:
        pass
    win_size = compute_window_size()
    screen = pygame.display.set_mode(win_size, pygame.RESIZABLE)
    game = Game(audio, test=SELFTEST)
    clock = pygame.time.Clock()
    frame_i = 0
    fps_sum = 0.0
    fullscreen = False
    running = True
    while running:
        dt = clock.tick(FPS) / 1000.0
        dt = min(dt, 0.05)
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.VIDEORESIZE:
                win_size = (max(320, e.w), max(480, e.h))
                screen = pygame.display.set_mode(win_size, pygame.RESIZABLE)
            elif e.type == pygame.KEYDOWN and e.key == pygame.K_f:
                fullscreen = not fullscreen
                if fullscreen:
                    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                    win_size = screen.get_size()
                else:
                    win_size = compute_window_size()
                    screen = pygame.display.set_mode(win_size,
                                                     pygame.RESIZABLE)
            else:
                game.handle_event(e)
        if SELFTEST:
            selftest_step(game, frame_i)
        game.update(dt)
        game.draw(screen, win_size)
        pygame.display.flip()
        fps_sum += clock.get_rawtime()
        frame_i += 1
        if not game.running:
            running = False
        if SELFTEST and frame_i >= SELFTEST_FRAMES:
            running = False
    avg = fps_sum / max(1, frame_i)
    pygame.quit()
    if SELFTEST:
        visited = getattr(game, "_visited", set())
        boss_seen = getattr(game, "_boss_seen", False)
        print("SELFTEST OK")
        print(f"frames={frame_i} avg_frame_ms={avg:.2f} "
              f"state={game.state} score={game.score} wave={game.wave_n} "
              f"kills={game.kills} grazes={game.grazes} "
              f"particles={len(game.particles.items)} hi={game.hi}")
        print(f"visited={sorted(visited)} boss_seen={boss_seen}")
        missing = {"title", "help", "play", "pause", "over"} - visited
        if missing:
            print(f"FAIL: states never visited: {sorted(missing)}")
            sys.exit(1)
        if not boss_seen:
            print("FAIL: boss never spawned")
            sys.exit(1)
        if avg > 40:
            print("WARNING: frame time high")
    else:
        print(f"感谢游玩！平均帧耗时 {avg:.2f} ms")


if __name__ == "__main__":
    main()





