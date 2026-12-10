#!/usr/bin/env python3
"""Narrated, animated 1080x1920 TikTok video from a JSON spec.

Usage: python3 animate.py spec.json out.mp4 [--model-dir DIR] [--preview N [--preview-t SEC]]

TEXT MODE (current house style): set "mode": "text". No voice, so no TTS model is needed; on-screen
text + music. Each scene's "say" becomes the big on-screen line (numbers auto-highlighted); scene length
is reading time unless "dur" is given. Hook and cta scenes show no line. Optional "kicker" pill at top,
progress bar always on. The hook is fully visible on frame 0 (it is the thumbnail).
Extra visuals:
  stat + "tease": 1.5, "tease_hint": "comment your guess"   -> shows ??? first, then counts up
  {"kind": "vs", "title": "WHICH SOLD MORE?", "reveal": 1.6, "winner": 0, "note": "...",
   "sides": [{"icon": "home", "name": "...", "price": "$34", "result": "39,717 sold"}, {...}]}
  hook may take "icon".

Needs: pip install kokoro-onnx soundfile numpy pillow (with --break-system-packages)
Model files (download once into --model-dir, default ~/tts):
  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin

Spec:
{
  "voice": "af_heart", "speed": 1.08,
  "kicker": "WHAT'S SELLING",
  "scenes": [
    {"say": "narration text", "visual": {"kind": "hook", "big": "WHAT SOLD ON BLACK FRIDAY", "small": "real numbers"}},
    {"say": "...", "visual": {"kind": "stat", "icon": "blanket", "name": "Comfrt Dreamer Blanket",
                               "value": 34000, "prefix": "", "suffix": "+", "unit": "sold in 4 days"}},
    {"say": "...", "visual": {"kind": "badge", "icon": "bottle", "name": "medicube Body Care Set", "badge": "#1 THIS WEEK"}},
    {"say": "...", "visual": {"kind": "split", "left": "LIVE", "left_pct": 89, "right": "VIDEOS", "title": "Where the sales came from"}},
    {"say": "...", "visual": {"kind": "cta", "big": "FOLLOW", "small": "for what's selling every week", "source": "Sources: ..."}}
  ]
}
Icons: blanket, bottle, controller, bag, phone, gift, lipstick, box, paw, home, shirt, live,
       headphones, battery (power station), tv, bed (mattress/topper/bedding).
Pick the icon that matches the product; tools/check_video.py fails a video when they don't match.
Rendering also writes OUT.timeline.json (scene start/end times) for check_video.py.
Money values: set "prefix": "$" and use "value": 4500000 (formatted as $4.5M).
"""
import argparse, json, math, os, re, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
PINK, CYAN, YELLOW, WHITE = (255, 56, 120), (40, 235, 230), (255, 214, 64), (255, 255, 255)
SOFT = (200, 200, 220)
_fonts = {}


def F(path, size):
    k = (path, size)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(path, size)
    return _fonts[k]


# ---------- easing ----------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_back(x):
    x = clamp(x)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def prog(t, start, dur):
    return clamp((t - start) / dur)


# ---------- background ----------
def make_background():
    base = Image.new("RGB", (W, H))
    arr = np.zeros((H, W, 3), np.float32)
    y = np.linspace(0, 1, H)[:, None]
    top, bot = np.array([10, 8, 20]), np.array([30, 10, 44])
    arr[:] = top + (bot - top) * y[:, :, None]
    base = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
    blobs = []
    for col in (PINK, CYAN, (120, 60, 255)):
        b = Image.new("RGBA", (700, 700), (0, 0, 0, 0))
        ImageDraw.Draw(b).ellipse([150, 150, 550, 550], fill=col + (120,))
        blobs.append(b.filter(ImageFilter.GaussianBlur(110)))
    return base, blobs


def draw_background(base, blobs, t):
    img = base.copy()
    paths = [(0.25, 0.30, 0.13), (0.75, 0.62, 0.09), (0.45, 0.85, 0.11)]
    for b, (cx, cy, sp) in zip(blobs, paths):
        x = int(W * cx + 260 * math.sin(t * sp * 6.28) - 350)
        y = int(H * cy + 200 * math.cos(t * sp * 5.1) - 350)
        img.paste(b, (x, y), b)
    return img


# ---------- icons (drawn at 2x, cached) ----------
_icons = {}


def icon(name, size=420):
    k = (name, size)
    if k in _icons:
        return _icons[k]
    S = size * 2
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = S / 100.0

    def R(x0, y0, x1, y1, r, **kw):
        d.rounded_rectangle([x0 * u, y0 * u, x1 * u, y1 * u], r * u, **kw)

    def E(x0, y0, x1, y1, **kw):
        d.ellipse([x0 * u, y0 * u, x1 * u, y1 * u], **kw)

    # circular badge behind every icon
    E(4, 4, 96, 96, fill=(255, 255, 255, 28), outline=(255, 255, 255, 90), width=int(1.2 * u))
    if name == "blanket":
        R(18, 24, 82, 78, 8, fill=(255, 140, 170))
        for i in range(4):
            R(18, 30 + i * 12, 82, 35 + i * 12, 2, fill=(255, 205, 220))
        d.pieslice([60 * u, 56 * u, 92 * u, 88 * u], 180, 270, fill=(230, 100, 140))
    elif name == "bottle":
        R(38, 14, 62, 26, 3, fill=(240, 240, 250))
        R(43, 24, 57, 32, 2, fill=(200, 200, 220))
        R(28, 30, 72, 86, 12, fill=(120, 220, 230))
        R(34, 48, 66, 70, 4, fill=(255, 255, 255))
        R(38, 54, 62, 58, 2, fill=(120, 220, 230))
        R(38, 62, 56, 65, 2, fill=(180, 180, 200))
    elif name == "controller":
        R(14, 36, 86, 70, 17, fill=(70, 80, 110))
        E(10, 46, 38, 80, fill=(70, 80, 110)); E(62, 46, 90, 80, fill=(70, 80, 110))
        R(26, 47, 40, 51, 1, fill=WHITE); R(31, 42, 35, 56, 1, fill=WHITE)
        E(62, 42, 69, 49, fill=PINK); E(70, 50, 77, 57, fill=CYAN)
        E(54, 50, 61, 57, fill=YELLOW); E(62, 58, 69, 65, fill=(140, 255, 140))
    elif name == "bag":
        d.arc([34 * u, 14 * u, 66 * u, 46 * u], 180, 360, fill=WHITE, width=int(4 * u))
        R(22, 30, 78, 86, 8, fill=PINK)
        R(22, 30, 78, 40, 4, fill=(255, 110, 160))
    elif name == "phone":
        R(30, 10, 70, 90, 9, fill=(40, 40, 60), outline=WHITE, width=int(2 * u))
        R(34, 18, 66, 80, 3, fill=CYAN)
        E(46, 82, 54, 88, fill=WHITE)
    elif name == "gift":
        R(18, 40, 82, 86, 5, fill=PINK); R(14, 30, 86, 44, 4, fill=(255, 110, 160))
        R(46, 30, 54, 86, 1, fill=YELLOW)
        E(30, 16, 50, 34, outline=YELLOW, width=int(4 * u)); E(50, 16, 70, 34, outline=YELLOW, width=int(4 * u))
    elif name == "lipstick":
        R(36, 52, 64, 88, 4, fill=(230, 190, 90)); R(39, 40, 61, 54, 2, fill=(200, 200, 210))
        d.polygon([(40 * u, 40 * u), (60 * u, 40 * u), (60 * u, 22 * u), (40 * u, 30 * u)], fill=PINK)
    elif name == "box":
        d.polygon([(50 * u, 14 * u), (86 * u, 30 * u), (50 * u, 46 * u), (14 * u, 30 * u)], fill=(240, 190, 120))
        d.polygon([(14 * u, 30 * u), (50 * u, 46 * u), (50 * u, 88 * u), (14 * u, 70 * u)], fill=(210, 150, 90))
        d.polygon([(86 * u, 30 * u), (50 * u, 46 * u), (50 * u, 88 * u), (86 * u, 70 * u)], fill=(185, 125, 70))
    elif name == "paw":
        E(30, 46, 70, 82, fill=(255, 190, 120))
        for x, y in ((22, 30), (38, 18), (56, 18), (72, 30)):
            E(x - 2, y, x + 12, y + 16, fill=(255, 190, 120))
    elif name == "home":
        d.polygon([(50 * u, 14 * u), (88 * u, 46 * u), (12 * u, 46 * u)], fill=PINK)
        R(22, 44, 78, 86, 3, fill=(240, 240, 250)); R(43, 60, 57, 86, 2, fill=CYAN)
    elif name == "shirt":
        d.polygon([(32 * u, 16 * u), (68 * u, 16 * u), (90 * u, 34 * u), (78 * u, 46 * u), (70 * u, 40 * u),
                   (70 * u, 86 * u), (30 * u, 86 * u), (30 * u, 40 * u), (22 * u, 46 * u), (10 * u, 34 * u)], fill=CYAN)
        d.pieslice([40 * u, 8 * u, 60 * u, 26 * u], 0, 180, fill=(20, 20, 40))
    elif name == "headphones":
        d.arc([20 * u, 14 * u, 80 * u, 74 * u], 180, 360, fill=(230, 230, 245), width=int(7 * u))
        R(14, 44, 32, 80, 8, fill=PINK); R(68, 44, 86, 80, 8, fill=PINK)
        R(18, 50, 28, 74, 4, fill=(255, 140, 170)); R(72, 50, 82, 74, 4, fill=(255, 140, 170))
    elif name == "battery":  # portable power station
        R(16, 28, 84, 84, 8, fill=(70, 80, 110), outline=WHITE, width=int(2 * u))
        R(30, 18, 70, 30, 4, fill=(200, 200, 215))
        R(24, 38, 60, 60, 3, fill=(20, 30, 40)); R(27, 41, 27 + 26, 57, 2, fill=(120, 255, 140))
        E(66, 40, 78, 52, fill=YELLOW); E(66, 62, 78, 74, fill=CYAN); R(24, 66, 60, 74, 2, fill=(200, 200, 215))
    elif name == "tv":
        R(10, 18, 90, 70, 5, fill=(40, 40, 60), outline=WHITE, width=int(2 * u))
        R(15, 23, 85, 65, 2, fill=CYAN)
        d.polygon([(40 * u, 70 * u), (60 * u, 70 * u), (66 * u, 84 * u), (34 * u, 84 * u)], fill=(200, 200, 215))
    elif name == "bed":  # mattress / topper / bedding
        R(12, 50, 88, 72, 6, fill=(240, 240, 250))
        R(12, 44, 88, 54, 5, fill=(150, 220, 200))
        R(16, 34, 40, 46, 6, fill=(255, 205, 220))
        R(10, 70, 16, 86, 2, fill=(200, 200, 215)); R(84, 70, 90, 86, 2, fill=(200, 200, 215))
    else:  # live
        R(16, 34, 84, 66, 16, fill=(255, 40, 70))
        E(24, 44, 36, 56, fill=WHITE)
        d.text((40 * u, 37 * u), "LIVE", font=F(BOLD, int(20 * u)), fill=WHITE)
    im = im.resize((size, size), Image.LANCZOS)
    _icons[k] = im
    return im


# ---------- text helpers ----------
def text_img(text, path, size, color, max_w=940, stroke=0):
    f = F(path, size)
    d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d0.textlength(t, font=f) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lh = int(size * 1.15)
    im = Image.new("RGBA", (W, lh * len(lines) + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        tw = d.textlength(ln, font=f)
        d.text(((W - tw) / 2, i * lh), ln, font=f, fill=color,
               stroke_width=stroke, stroke_fill=(0, 0, 0))
    return im


def paste_scaled(dst, im, cx, cy, scale=1.0, alpha=1.0):
    if scale <= 0.01 or alpha <= 0.01:
        return
    if abs(scale - 1) > 0.01:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR)
    if alpha < 0.99:
        a = im.getchannel("A").point(lambda v: int(v * alpha))
        im = im.copy(); im.putalpha(a)
    dst.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)


def fmt_value(v, prefix, suffix):
    if prefix == "$" and v >= 1_000_000:
        s = f"{v / 1_000_000:.1f}M"
    else:
        s = f"{int(v):,}"
    return f"{prefix}{s}{suffix}"


# ---------- scenes ----------
def draw_scene(img, vis, t, dur):
    kind = vis.get("kind", "hook")
    slide = (1 - ease_out(prog(t, 0, 0.3))) * 260  # content slides in from the right
    cx = W / 2 + slide
    if kind == "hook":
        f = F(BOLD, 118)
        d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        lines, cur = [], ""
        for w in vis.get("big", "").split():
            t2 = (cur + " " + w).strip()
            if d0.textlength(t2, font=f) <= 900:
                cur = t2
            else:
                lines.append(cur); cur = w
        if cur:
            lines.append(cur)
        # Hook is fully visible on frame 0 (it is the thumbnail and the first impression); it only pulses.
        cx = W / 2
        y = 640 - (len(lines) - 1) * 75
        pulse = 1 + 0.025 * math.sin(t * 7)
        for i, ln in enumerate(lines):
            col = YELLOW if i == len(lines) - 1 else WHITE
            paste_scaled(img, text_img(ln, BOLD, 118, col, stroke=5), cx, y, pulse)
            y += 150
        if vis.get("small"):
            paste_scaled(img, text_img(vis["small"], BOLD, 58, CYAN, stroke=3), cx, y + 50)
        if vis.get("icon"):
            paste_scaled(img, icon(vis["icon"], 300), cx, y + 300 + math.sin(t * 4) * 12)
    elif kind in ("stat", "badge"):
        p = ease_back(prog(t, 0.05, 0.5))
        bob = math.sin(t * 3.2) * 12
        paste_scaled(img, icon(vis.get("icon", "box")), cx, 560 + bob + (1 - p) * 300, 0.6 + 0.4 * p, clamp(p * 2))
        pn = ease_out(prog(t, 0.25, 0.4))
        paste_scaled(img, text_img(vis.get("name", ""), BOLD, 64, WHITE, stroke=2), cx, 860, 1, pn)
        if kind == "stat":
            tease = float(vis.get("tease", 0))  # seconds to show "???" before the count-up (guessing games)
            if t < tease:
                q = 1 + 0.06 * math.sin(t * 10)
                paste_scaled(img, text_img(vis.get("tease_text", "???"), BOLD, 150, PINK, stroke=5), cx, 1030, q)
                if vis.get("tease_hint"):
                    paste_scaled(img, text_img(vis["tease_hint"], BOLD, 50, CYAN), cx, 1160)
                return
            t2 = t - tease
            pc = ease_out(prog(t2, 0.1, min(1.2, dur * 0.4)))
            val = fmt_value(vis.get("value", 0) * pc, vis.get("prefix", ""), vis.get("suffix", ""))
            pop = 1 + 0.12 * math.sin(clamp((t2 - 0.1 - min(1.2, dur * 0.4)) / 0.25) * math.pi)
            paste_scaled(img, text_img(val, BOLD, 150, YELLOW, stroke=5), cx, 1030, pop, clamp(pc * 3))
            pu = ease_out(prog(t, 0.6, 0.4))
            paste_scaled(img, text_img(vis.get("unit", ""), REG, 54, CYAN), cx, 1160, 1, pu)
        else:
            pb = ease_back(prog(t, 0.45, 0.4))
            b = text_img(vis.get("badge", ""), BOLD, 84, (20, 10, 30))
            bb = b.getbbox() or (0, 0, 10, 10)
            pill = Image.new("RGBA", (bb[2] - bb[0] + 90, b.height + 30), (0, 0, 0, 0))
            ImageDraw.Draw(pill).rounded_rectangle([0, 0, pill.width - 1, pill.height - 1], 50, fill=YELLOW)
            pill.paste(b.crop((bb[0], 0, bb[2], b.height)), (45, 22), b.crop((bb[0], 0, bb[2], b.height)))
            paste_scaled(img, pill, cx, 1040, pb, clamp(pb * 2))
            if vis.get("unit"):
                pu = ease_out(prog(t, 0.7, 0.4))
                paste_scaled(img, text_img(vis["unit"], REG, 54, CYAN), cx, 1170, 1, pu)
    elif kind == "split":
        pt = ease_out(prog(t, 0.0, 0.4))
        paste_scaled(img, text_img(vis.get("title", ""), BOLD, 66, WHITE, stroke=2), cx, 470, 1, pt)
        pct = vis.get("left_pct", 50)
        pb = ease_out(prog(t, 0.3, 1.2))
        d = ImageDraw.Draw(img)
        x0, x1, y0, y1 = 110 + slide, W - 110 + slide, 640, 760
        d.rounded_rectangle([x0, y0, x1, y1], 60, fill=(60, 60, 90))
        fill_w = (x1 - x0) * pct / 100 * pb
        if fill_w > 120:
            d.rounded_rectangle([x0, y0, x0 + fill_w, y1], 60, fill=PINK)
        big = text_img(f"{int(pct * pb)}%", BOLD, 190, YELLOW, stroke=5)
        paste_scaled(img, big, cx, 960, 1, clamp(pb * 3))
        pl = ease_out(prog(t, 0.6, 0.4))
        paste_scaled(img, text_img(f"{vis.get('left', '')}  vs  {vis.get('right', '')}", BOLD, 60, CYAN), cx, 1130, 1, pl)
        paste_scaled(img, icon("live", 190), cx, 1255 + math.sin(t * 5) * 6, 1 + 0.04 * math.sin(t * 8), pl)
    elif kind == "vs":
        # "Which sold more?" Two cards; after `reveal` seconds the winner lights up and values show.
        reveal = float(vis.get("reveal", 1.6))
        paste_scaled(img, text_img(vis.get("title", "WHICH SOLD MORE?"), BOLD, 80, WHITE, stroke=4), W / 2, 380)
        d = ImageDraw.Draw(img)
        win = vis.get("winner", 0)
        for i, side in enumerate(vis.get("sides", [])[:2]):
            x = W / 2 + (-255 if i == 0 else 255)
            on = t >= reveal
            lit = on and i == win
            box = Image.new("RGBA", (470, 640), (0, 0, 0, 0))
            bd = ImageDraw.Draw(box)
            bd.rounded_rectangle([0, 0, 469, 639], 40, fill=(255, 214, 64, 60) if lit else (255, 255, 255, 22),
                                 outline=YELLOW if lit else (255, 255, 255, 90), width=8 if lit else 3)
            sc = 1.06 if lit else (0.94 if on else 1.0)
            al = 0.5 if (on and not lit) else 1.0
            paste_scaled(img, box, x, 860, sc, al)
            paste_scaled(img, icon(side.get("icon", "box"), 220), x, 680, sc, al)
            paste_scaled(img, text_img(side.get("name", ""), BOLD, 46, WHITE, max_w=420, stroke=2), x, 870, 1, al)
            paste_scaled(img, text_img(side.get("price", ""), BOLD, 56, CYAN, max_w=420), x, 990, 1, al)
            if on:
                p = ease_back(prog(t, reveal, 0.35))
                paste_scaled(img, text_img(side.get("result", ""), BOLD, 58, YELLOW if lit else SOFT, max_w=430, stroke=3),
                             x, 1090, p, clamp(p * 2) * al)
        if t < reveal:
            paste_scaled(img, text_img("VS", BOLD, 110, PINK, stroke=5), W / 2, 860, 1 + 0.08 * math.sin(t * 9))
        if vis.get("note") and t >= reveal:
            paste_scaled(img, text_img(vis["note"], REG, 44, CYAN), W / 2, 1230, 1, ease_out(prog(t, reveal + 0.2, 0.3)))
    elif kind == "cta":
        p = ease_back(prog(t, 0.05, 0.45))
        pulse = 1 + 0.05 * math.sin(t * 6)
        paste_scaled(img, text_img(vis.get("big", "FOLLOW"), BOLD, 170, YELLOW, stroke=6), cx, 620, p * pulse, clamp(p * 2))
        ps = ease_out(prog(t, 0.3, 0.4))
        paste_scaled(img, text_img(vis.get("small", ""), BOLD, 64, WHITE, stroke=2), cx, 820, 1, ps)
        paste_scaled(img, icon("phone", 260), cx, 1080 + math.sin(t * 3) * 10, 1, ps)
        if vis.get("source"):
            paste_scaled(img, text_img(vis["source"], REG, 32, SOFT), cx, 1290, 1, ps)


def chunk_words(text, n=3):
    words = text.split()
    return [words[i:i + n] for i in range(0, len(words), n)]


def draw_caption(img, say, t, speech_dur):
    """TikTok-style 3-word captions, current word highlighted, timed by character share."""
    words = say.split()
    if not words or t > speech_dur + 0.2:
        return
    lens = [len(w) + 1 for w in words]
    tot = sum(lens)
    times, acc = [], 0
    for L in lens:
        times.append(acc / tot * speech_dur); acc += L
    idx = max(i for i in range(len(words)) if times[i] <= max(t, 0)) if t >= 0 else 0
    c0 = (idx // 3) * 3
    chunk = words[c0:c0 + 3]
    d = ImageDraw.Draw(img)
    full = " ".join(chunk).upper()
    size = 74
    while size > 44 and d.textlength(full, font=F(BOLD, size)) > W - 100:
        size -= 2
    f = F(BOLD, size)
    x = (W - d.textlength(full, font=f)) / 2
    y = 1400
    for j, w in enumerate(chunk):
        s = w.upper() + (" " if j < len(chunk) - 1 else "")
        col = YELLOW if c0 + j == idx else WHITE
        d.text((x, y), s, font=f, fill=col, stroke_width=6, stroke_fill=(0, 0, 0))
        x += d.textlength(s, font=f)


def draw_text_line(img, text, t):
    """Text mode: the whole on-screen line at once, numbers highlighted, quick pop-in."""
    if not text:
        return
    d = ImageDraw.Draw(img)
    size = 64
    f = F(BOLD, size)
    words, lines, cur = text.upper().split(), [], []
    for w in words:
        if d.textlength(" ".join(cur + [w]), font=f) <= W - 140:
            cur.append(w)
        else:
            lines.append(cur); cur = [w]
    if cur:
        lines.append(cur)
    p = ease_back(prog(t, 0.0, 0.25))
    layer = Image.new("RGBA", (W, 90 * len(lines) + 30), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for i, ln in enumerate(lines):
        s = " ".join(ln)
        x = (W - ld.textlength(s, font=f)) / 2
        for w in ln:
            hot = any(ch.isdigit() for ch in w) or "$" in w or "%" in w
            ld.text((x, 10 + i * 90), w, font=f, fill=YELLOW if hot else WHITE, stroke_width=6, stroke_fill=(0, 0, 0))
            x += ld.textlength(w + " ", font=f)
    paste_scaled(img, layer, W / 2, 1330 + layer.height / 2 - 45, 0.85 + 0.15 * p, clamp(p * 2))


def draw_chrome(img, T, total, kicker):
    """Top progress bar (people watch to the end of a bar) + small series label."""
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 14], fill=(255, 255, 255, 40))
    d.rectangle([0, 0, int(W * clamp(T / total)), 14], fill=PINK)
    if kicker:
        k = text_img(kicker, BOLD, 40, WHITE)
        bb = k.getbbox() or (0, 0, 10, 10)
        pill = Image.new("RGBA", (bb[2] - bb[0] + 60, 70), (0, 0, 0, 0))
        ImageDraw.Draw(pill).rounded_rectangle([0, 0, pill.width - 1, 69], 35, fill=(255, 56, 120, 230))
        crop = k.crop((bb[0], bb[1], bb[2], bb[3]))
        pill.paste(crop, (30, (70 - crop.height) // 2), crop)
        paste_scaled(img, pill, W / 2, 270)


# ---------- audio ----------
def synth_music(seconds, sr=24000, bpm=104):
    t = np.arange(int(seconds * sr)) / sr
    beat = 60 / bpm
    out = np.zeros_like(t)
    chords = [(220.0, 277.18, 329.63), (196.0, 246.94, 293.66), (174.61, 220.0, 261.63), (196.0, 246.94, 311.13)]
    bar = beat * 4
    for i, ch in enumerate(chords * int(seconds / (bar * 4) + 2)):
        s, e = i * bar, (i + 1) * bar
        m = (t >= s) & (t < e)
        if not m.any():
            continue
        tt = t[m] - s
        env = np.minimum(1, tt / 0.4) * np.minimum(1, (bar - tt) / 0.4)
        for fq in ch:
            out[m] += 0.05 * env * np.sin(2 * np.pi * fq * tt) + 0.02 * env * np.sin(2 * np.pi * fq * 2 * tt)
    # soft kick + hat
    for k in np.arange(0, seconds, beat):
        i0 = int(k * sr); n = int(0.25 * sr)
        tt = np.arange(n) / sr
        kick = 0.35 * np.sin(2 * np.pi * (55 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12)
        out[i0:i0 + n] += kick[:len(out[i0:i0 + n])]
        h0 = int((k + beat / 2) * sr); hn = int(0.05 * sr)
        hat = 0.04 * np.random.randn(hn) * np.exp(-np.arange(hn) / sr * 80)
        out[h0:h0 + hn] += hat[:len(out[h0:h0 + hn])]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec"); ap.add_argument("out")
    ap.add_argument("--model-dir", default=os.path.expanduser("~/tts"))
    ap.add_argument("--preview", type=int, default=-1, help="write PNG of scene N (at 70%%) and exit")
    ap.add_argument("--preview-t", type=float, default=-1, help="with --preview: time in seconds within the scene")
    a = ap.parse_args()
    spec = json.load(open(a.spec))
    scenes = spec["scenes"]
    tmp = tempfile.mkdtemp()

    import soundfile as sf
    text_mode = spec.get("mode", "voice") == "text"
    sr = 24000
    if text_mode:
        # No synthetic voice: on-screen text + music. Scene length = reading time unless "dur" is set.
        for s in scenes:
            nw = len(s.get("say", "").split())
            extra = float(s["visual"].get("tease", 0)) + (float(s["visual"].get("reveal", 0)) if s["visual"].get("kind") == "vs" else 0)
            s["_dur"] = float(s.get("dur", max(1.8, 0.7 + 0.27 * nw) + extra))
            s["_speech"] = s["_dur"]
        total = sum(s["_dur"] for s in scenes)
        voice_track = np.zeros(int(total * sr))
    else:
        from kokoro_onnx import Kokoro
        k = Kokoro(os.path.join(a.model_dir, "kokoro-v1.0.onnx"), os.path.join(a.model_dir, "voices-v1.0.bin"))
        voice, speed = spec.get("voice", "af_heart"), spec.get("speed", 1.08)
        clips = []
        for s in scenes:
            audio, sr = k.create(s["say"], voice=voice, speed=speed, lang="en-us")
            s["_speech"] = len(audio) / sr
            s["_dur"] = s["_speech"] + float(s.get("pad", 0.35))
            pad = np.zeros(int(s["_dur"] * sr) - len(audio))
            clips.append(np.concatenate([audio, pad]))
        voice_track = np.concatenate(clips)
        total = len(voice_track) / sr
    kicker = spec.get("kicker", "")

    def caption(img, s, t):
        if text_mode:
            if s["visual"].get("kind") not in ("hook", "cta"):
                draw_text_line(img, s.get("say", ""), t)
        else:
            draw_caption(img, s["say"], t, s["_speech"])

    if a.preview >= 0:
        base, blobs = make_background()
        s = scenes[a.preview]
        img = draw_background(base, blobs, 1.0)
        tt = s["_dur"] * 0.7 if a.preview_t < 0 else a.preview_t
        draw_scene(img, s["visual"], tt, s["_dur"])
        caption(img, s, tt)
        draw_chrome(img, sum(x["_dur"] for x in scenes[:a.preview]) + tt, total, kicker)
        img.save(a.out); print(a.out); return

    music = synth_music(total + 1, sr, spec.get("bpm", 118 if text_mode else 104))[:len(voice_track)]
    mix = voice_track + music * (1.0 if text_mode else 0.55)
    mix = mix / max(1.0, np.abs(mix).max() / 0.95)
    wav = os.path.join(tmp, "mix.wav")
    sf.write(wav, mix, sr)

    base, blobs = make_background()
    vid_tmp = os.path.join(tmp, "v.tmp.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", vid_tmp],
                          stdin=subprocess.PIPE)
    n = int(total * FPS)
    starts, acc = [], 0.0
    for s in scenes:
        starts.append(acc); acc += s["_dur"]
    si = 0
    for fi in range(n):
        T = fi / FPS
        while si < len(scenes) - 1 and T >= starts[si + 1]:
            si += 1
        s = scenes[si]
        t = T - starts[si]
        img = draw_background(base, blobs, T)
        draw_scene(img, s["visual"], t, s["_dur"])
        caption(img, s, t)
        draw_chrome(img, T, total, kicker)
        ff.stdin.write(img.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    os.replace(vid_tmp, a.out)
    json.dump({"total": total, "scenes": [{"start": st, "dur": sc["_dur"]} for st, sc in zip(starts, scenes)]},
              open(a.out + ".timeline.json", "w"))
    print(a.out, f"{total:.1f}s")


if __name__ == "__main__":
    main()
