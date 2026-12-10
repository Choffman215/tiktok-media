#!/usr/bin/env python3
"""Studio: clean, Apple-style 1080x1920 TikTok videos from a JSON spec. No voice: on-screen text + music.

Usage:
  python3 tools/studio.py spec.json out.mp4
  python3 tools/studio.py spec.json frame.png --preview N [--at SEC]   # full-size still of scene N
Then ALWAYS: python3 tools/check_video.py spec.json out.mp4   (and look at the contact sheet)

Design rules baked in: Inter typeface, lots of space, one accent colour, no outlines/glows/neon,
thin progress line at top, everything inside the TikTok safe zone (x 90-990, y 230-1450),
smooth ease-out motion, the hook is fully visible on frame 0 (it is the thumbnail).

Spec:
{
  "theme": "light" | "dark" | "mist" | "night",      # rotate between videos - never the same twice in a row
  "accent": "blue" | "orange" | "green" | "purple" | "pink" | "teal" | "red",
  "eyebrow": "TIKTOK SHOP",                           # small label above every scene (optional)
  "bpm": 96,                                          # music tempo (optional)
  "scenes": [ {"say": "line shown under the visual (optional)", "dur": 2.5 (optional), "visual": {...}} ]
}
Scene visuals ("kind"):
  hook      {"big": "Headline text", "accent_words": ["catch"], "small": "subline", "icon": "headphones"}
  number    {"label": "above", "value": 1075, "prefix": "$", "suffix": "%", "unit": "below", "icon": "...",
             "tease": 1.2, "tease_hint": "Guess first."}        # tease shows a blurred ? before the count-up
  card      {"icon": "bed", "name": "Product", "price": "$34", "stat": "39,717 sold", "detail": "Nov 2-8"}
  vs        {"title": "Which sold more?", "reveal": 1.6, "winner": 0, "note": "...",
             "sides": [{"icon": "...", "name": "...", "price": "...", "result": "..."}, {...}]}
  bars      {"title": "...", "rows": [{"label": "Beauty", "value": 25, "text": "18-25%"}, ...], "highlight": 0}
  ring      {"pct": 84, "label": "of sales came from LIVE", "title": "..."}
  list      {"title": "...", "items": [{"icon": "check", "text": "..."}, ...]}
  timeline  {"title": "...", "before": {"label": "Before", "value": "$179", "sub": "14 a day"},
             "after": {"label": "After", "value": "$90", "sub": "1,075 a day"}}
  statement {"text": "Big sentence", "accent_words": ["word"], "small": "subline"}
  cta       {"big": "Follow", "small": "for what's selling on TikTok Shop", "source": "Source: ..."}
Icons (line style): headphones, battery, tv, bed, blanket, bottle, lipstick, controller, paw, shirt, home,
  phone, box, gift, bag, search, link, users, check, live, video, chart, dollar, clock, toy, cards, sparkle.
Writes OUT.timeline.json for check_video.py.
"""
import argparse, json, math, os, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
FD = "/usr/share/fonts/opentype/inter/"
FONT = {"display": FD + "InterDisplay-Bold.otf", "semi": FD + "InterDisplay-SemiBold.otf",
        "med": FD + "Inter-Medium.otf", "reg": FD + "Inter-Regular.otf", "bold": FD + "Inter-Bold.otf"}
ACCENTS = {"blue": (0, 113, 227), "orange": (255, 149, 0), "green": (52, 199, 89), "purple": (175, 82, 222),
           "pink": (255, 55, 95), "teal": (48, 176, 199), "red": (255, 59, 48)}
ACCENTS_DARK = {"blue": (41, 151, 255), "orange": (255, 159, 10), "green": (48, 209, 88), "purple": (191, 90, 242),
                "pink": (255, 55, 95), "teal": (100, 210, 255), "red": (255, 69, 58)}
THEMES = {
    "light": dict(bg=((251, 251, 253), (242, 242, 247)), fg=(29, 29, 31), sub=(110, 110, 115), card=(255, 255, 255),
                  line=(210, 210, 215), dark=False),
    "mist": dict(bg=((236, 240, 247), (250, 250, 252)), fg=(29, 29, 31), sub=(99, 99, 104), card=(255, 255, 255),
                 line=(205, 210, 220), dark=False),
    "dark": dict(bg=((0, 0, 0), (12, 12, 14)), fg=(245, 245, 247), sub=(134, 134, 139), card=(28, 28, 30),
                 line=(58, 58, 60), dark=True),
    "night": dict(bg=((10, 14, 28), (2, 2, 6)), fg=(245, 245, 247), sub=(142, 142, 150), card=(24, 28, 40),
                  line=(60, 64, 80), dark=True),
}
X0, X1 = 100, 980  # safe content width
_f = {}


def F(k, s):
    if (k, s) not in _f:
        _f[(k, s)] = ImageFont.truetype(FONT[k], s)
    return _f[(k, s)]


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):  # ease-out cubic
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_io(x):
    x = clamp(x)
    return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2


def p(t, start, dur):
    return ease((t - start) / dur)


class Ctx:
    def __init__(self, theme, accent):
        th = THEMES[theme]
        self.th = th
        self.fg, self.sub, self.card, self.line, self.dark = th["fg"], th["sub"], th["card"], th["line"], th["dark"]
        self.acc = (ACCENTS_DARK if th["dark"] else ACCENTS)[accent]
        self.bg = self._bg(th["bg"])
        self.icons = {}

    def _bg(self, cols):
        a, b = np.array(cols[0], np.float32), np.array(cols[1], np.float32)
        y = np.linspace(0, 1, H)[:, None, None]
        arr = a + (b - a) * y
        arr = np.repeat(arr, W, axis=1)
        # very soft accent wash in the upper area
        yy, xx = np.mgrid[0:H, 0:W]
        d = np.sqrt(((xx - W * 0.5) / 900) ** 2 + ((yy - 520) / 700) ** 2)
        wash = np.clip(1 - d, 0, 1)[..., None] ** 2 * (0.16 if self.dark else 0.08)
        acc = np.array(self.acc, np.float32)
        arr = arr * (1 - wash) + acc * wash
        return Image.fromarray(arr.clip(0, 255).astype(np.uint8)).convert("RGBA")


# ---------- drawing helpers ----------
def layer():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def put(dst, src, alpha=1.0, dy=0.0, scale=1.0, origin=None):
    """Composite a full-size RGBA layer with fade, vertical offset and scale about origin."""
    if alpha <= 0.01:
        return
    if abs(scale - 1) > 0.002:
        ox, oy = origin or (W / 2, H / 2)
        nw, nh = int(W * scale), int(H * scale)
        s = src.resize((nw, nh), Image.BILINEAR)
        src = layer()
        src.paste(s, (int(ox - ox * scale), int(oy - oy * scale)))
    if alpha < 0.99:
        a = src.getchannel("A").point(lambda v: int(v * alpha))
        src = src.copy(); src.putalpha(a)
    if abs(dy) > 0.5:
        s2 = layer(); s2.paste(src, (0, int(dy)), src); src = s2
    dst.alpha_composite(src)


def wrap(text, font, maxw):
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur:
        lines.append(cur)
    return lines


def text_block(L, text, key, size, color, y, align="center", maxw=X1 - X0, lh=1.12, accent_words=(), acc=None,
               x=None):
    """Draw wrapped text; words in accent_words (or containing digits when accent_words == 'digits') use acc."""
    f = F(key, size)
    d = ImageDraw.Draw(L)
    lines = wrap(text, f, maxw)
    aw = {w.lower().strip(".,!?:") for w in accent_words} if accent_words != "digits" else None
    for ln in lines:
        lw = d.textlength(ln, font=f)
        cx = (x if x is not None else (X0 if align == "left" else (W - lw) / 2))
        for w in ln.split(" "):
            hot = (aw is not None and w.lower().strip(".,!?:") in aw) or \
                  (aw is None and (any(c.isdigit() for c in w) or "$" in w or "%" in w))
            d.text((cx, y), w, font=f, fill=(acc if hot and acc else color))
            cx += d.textlength(w + " ", font=f)
        y += int(size * lh)
    return y


def shadow_card(L, box, r, fill, dark):
    x0, y0, x1, y1 = box
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0, y0 + 18, x1, y1 + 18], r, fill=(0, 0, 0, 120 if dark else 38))
    sh = sh.filter(ImageFilter.GaussianBlur(28))
    L.alpha_composite(sh)
    ImageDraw.Draw(L).rounded_rectangle(box, r, fill=fill)


# ---------- line icons (drawn 4x, cached) ----------
def icon(ctx, name, size, color=None, bg=True):
    color = color or ctx.acc
    k = (name, size, color, bg)
    if k in ctx.icons:
        return ctx.icons[k]
    S = size * 4
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = S / 100
    lw = int(5.2 * u)
    c = color + (255,)
    if bg:
        d.ellipse([0, 0, S - 1, S - 1], fill=color + (38 if ctx.dark else 28,))

    def L_(*pts):
        d.line([(x * u, y * u) for x, y in pts], fill=c, width=lw, joint="curve")
        for x, y in (pts[0], pts[-1]):
            d.ellipse([x * u - lw / 2, y * u - lw / 2, x * u + lw / 2, y * u + lw / 2], fill=c)

    def R(x0, y0, x1, y1, r=6, fill=None):
        d.rounded_rectangle([x0 * u, y0 * u, x1 * u, y1 * u], r * u, outline=c, width=lw, fill=fill)

    def O(x0, y0, x1, y1, fill=None):
        d.ellipse([x0 * u, y0 * u, x1 * u, y1 * u], outline=c, width=lw, fill=fill)

    def A(x0, y0, x1, y1, a0, a1):
        d.arc([x0 * u, y0 * u, x1 * u, y1 * u], a0, a1, fill=c, width=lw)

    n = name
    if n == "headphones":
        A(28, 26, 72, 70, 180, 360); R(26, 50, 38, 72, 5); R(62, 50, 74, 72, 5)
    elif n == "battery":
        R(28, 34, 72, 74, 6); L_((40, 34), (40, 28), (60, 28), (60, 34)); L_((52, 42), (45, 55), (55, 55), (48, 66))
    elif n == "tv":
        R(24, 30, 76, 64, 5); L_((42, 72), (58, 72)); L_((50, 64), (50, 72))
    elif n == "bed":
        L_((24, 70), (24, 40)); L_((24, 58), (76, 58), (76, 70)); R(30, 46, 44, 54, 3); L_((48, 52), (74, 52))
    elif n == "blanket":
        R(26, 30, 74, 70, 6); L_((26, 44), (74, 44)); L_((26, 57), (74, 57))
    elif n == "bottle":
        R(38, 40, 62, 74, 6); L_((44, 40), (44, 32), (56, 32), (56, 40)); L_((44, 26), (56, 26))
    elif n == "lipstick":
        R(40, 54, 60, 74, 3); L_((42, 54), (42, 36), (58, 30), (58, 54))
    elif n == "controller":
        R(24, 38, 76, 66, 13); L_((36, 52), (46, 52)); L_((41, 47), (41, 57)); O(58, 46, 62, 50); O(64, 53, 68, 57)
    elif n == "paw":
        O(38, 50, 62, 72); O(28, 38, 36, 48); O(40, 28, 48, 38); O(52, 28, 60, 38); O(64, 38, 72, 48)
    elif n == "shirt":
        L_((40, 28), (28, 36), (32, 46), (38, 44), (38, 72), (62, 72), (62, 44), (68, 46), (72, 36), (60, 28))
        A(42, 22, 58, 36, 0, 180)
    elif n == "home":
        L_((26, 50), (50, 30), (74, 50)); L_((32, 46), (32, 72), (68, 72), (68, 46)); R(44, 56, 56, 72, 2)
    elif n == "phone":
        R(36, 24, 64, 76, 7); L_((46, 68), (54, 68))
    elif n == "box":
        L_((26, 38), (50, 28), (74, 38), (74, 64), (50, 74), (26, 64), (26, 38)); L_((26, 38), (50, 48), (74, 38))
        L_((50, 48), (50, 74))
    elif n == "gift":
        R(28, 44, 72, 74, 4); R(24, 36, 76, 46, 3); L_((50, 36), (50, 74)); A(36, 24, 50, 38, 90, 360); A(50, 24, 64, 38, 180, 90)
    elif n == "bag":
        R(28, 38, 72, 76, 6); A(40, 24, 60, 46, 180, 360)
    elif n == "search":
        O(28, 28, 60, 60); L_((56, 56), (72, 72))
    elif n == "link":
        R(24, 42, 52, 58, 8); R(48, 42, 76, 58, 8)
    elif n == "users":
        O(32, 28, 48, 44); A(24, 50, 56, 82, 180, 360); O(56, 32, 68, 44); A(54, 52, 78, 76, 200, 360)
    elif n == "check":
        L_((30, 52), (44, 66), (72, 36))
    elif n == "live":
        O(42, 42, 58, 58, fill=c); A(30, 30, 70, 70, 300, 60); A(30, 30, 70, 70, 120, 240)
    elif n == "video":
        R(24, 34, 62, 66, 6); L_((62, 46), (76, 38), (76, 62), (62, 54))
    elif n == "chart":
        L_((26, 74), (74, 74)); L_((34, 66), (34, 52)); L_((48, 66), (48, 38)); L_((62, 66), (62, 28))
    elif n == "dollar":
        O(24, 24, 76, 76); L_((58, 40), (54, 37), (46, 37), (42, 42), (46, 49), (54, 51), (58, 56), (54, 63), (46, 63), (42, 60))
        L_((50, 31), (50, 69))
    elif n == "clock":
        O(26, 26, 74, 74); L_((50, 36), (50, 50), (60, 56))
    elif n == "toy":
        O(34, 36, 66, 68); O(30, 26, 40, 36); O(60, 26, 70, 36); O(43, 46, 47, 50); O(53, 46, 57, 50)
    elif n == "cards":
        R(30, 30, 58, 70, 5); R(44, 26, 72, 66, 5)
    else:  # sparkle
        L_((50, 24), (50, 76)); L_((24, 50), (76, 50)); L_((36, 36), (64, 64)); L_((64, 36), (36, 64))
    im = im.resize((size, size), Image.LANCZOS)
    ctx.icons[k] = im
    return im


# ---------- scenes ----------
def eyebrow(ctx, L, text, y=300):
    if not text:
        return
    f = F("bold", 34)
    d = ImageDraw.Draw(L)
    tw = d.textlength(text, font=f)
    d.text(((W - tw) / 2, y), text, font=f, fill=ctx.acc)


def draw_scene(ctx, img, vis, t, dur, say, eb, first):
    kind = vis.get("kind", "hook")
    say_y = 1270
    k_in = 1.0 if first and kind == "hook" else p(t, 0, 0.45)  # hook on frame 0 is fully visible
    L = layer()
    if kind == "hook":
        y = 560 if not vis.get("icon") else 700
        if vis.get("icon"):
            L.alpha_composite(icon(ctx, vis["icon"], 190), (int(W / 2 - 95), 440))
        y = text_block(L, vis.get("big", ""), "display", 112, ctx.fg, y, maxw=880, lh=1.04,
                       accent_words=vis.get("accent_words", []), acc=ctx.acc)
        if vis.get("small"):
            text_block(L, vis["small"], "med", 48, ctx.sub, y + 34, maxw=820)
        put(img, L, k_in, (1 - k_in) * 40)
        return
    if kind == "statement":
        y = text_block(L, vis.get("text", ""), "display", 96, ctx.fg, 620, maxw=860, lh=1.08,
                       accent_words=vis.get("accent_words", []), acc=ctx.acc)
        if vis.get("small"):
            text_block(L, vis["small"], "med", 46, ctx.sub, y + 34, maxw=820)
        put(img, L, k_in, (1 - k_in) * 40)
    elif kind == "number":
        y = 470
        if vis.get("icon"):
            L.alpha_composite(icon(ctx, vis["icon"], 150), (int(W / 2 - 75), 400)); y = 590
        if vis.get("label"):
            y = text_block(L, vis["label"], "semi", 54, ctx.fg, y, maxw=860)
        put(img, L, k_in, (1 - k_in) * 40)
        N = layer()
        tease = float(vis.get("tease", 0))
        if t < tease:
            q = Image.new("RGBA", (W, 300), (0, 0, 0, 0))
            ImageDraw.Draw(q).text((W / 2, 150), "?", font=F("display", 260), fill=ctx.acc, anchor="mm")
            N.alpha_composite(q.filter(ImageFilter.GaussianBlur(2 + 2 * math.sin(t * 6) ** 2)), (0, y + 10))
            if vis.get("tease_hint"):
                text_block(N, vis["tease_hint"], "med", 46, ctx.sub, y + 340)
            put(img, N, k_in)
            return
        t2 = t - tease
        pc = ease_io(clamp((t2 - 0.1) / 1.0))
        v = float(vis.get("value", 0)) * pc
        s = fmt(v, vis.get("prefix", ""), vis.get("suffix", ""), float(vis.get("value", 0)))
        f = F("display", 230 if len(s) <= 6 else (190 if len(s) <= 8 else 150))
        ImageDraw.Draw(N).text((W / 2, y + 160), s, font=f, fill=ctx.acc, anchor="mm")
        say_y = y + 330
        if vis.get("unit"):
            say_y = text_block(N, vis["unit"], "med", 50, ctx.sub, y + 310, maxw=860) + 50
        put(img, N, clamp(t2 / 0.25) if tease else k_in, 0, 0.94 + 0.06 * ease(t2 / 0.5), (W / 2, y + 160))
    elif kind == "card":
        M = layer()  # measure pass
        ym = text_block(M, vis.get("name", ""), "display", 70, ctx.fg, 760, maxw=700, lh=1.08)
        ym += 120 if vis.get("price") else 0
        if vis.get("stat"):
            ym = text_block(M, vis["stat"], "semi", 58, ctx.acc, ym + 20, maxw=700)
        if vis.get("detail"):
            ym = text_block(M, vis["detail"], "reg", 40, ctx.sub, ym + 6, maxw=700)
        box = (140, 430, 940, ym + 70)
        shadow_card(L, box, 56, ctx.card, ctx.dark)
        L.alpha_composite(icon(ctx, vis.get("icon", "box"), 220), (int(W / 2 - 110), 500))
        y = text_block(L, vis.get("name", ""), "display", 70, ctx.fg, 760, maxw=700, lh=1.08)
        if vis.get("price"):
            d = ImageDraw.Draw(L); f = F("semi", 46)
            tw = d.textlength(vis["price"], font=f)
            d.rounded_rectangle([W / 2 - tw / 2 - 34, y + 20, W / 2 + tw / 2 + 34, y + 96], 38, fill=ctx.acc)
            d.text((W / 2, y + 58), vis["price"], font=f, fill=(255, 255, 255), anchor="mm")
            y += 120
        if vis.get("stat"):
            y = text_block(L, vis["stat"], "semi", 58, ctx.acc, y + 20, maxw=700)
        if vis.get("detail"):
            text_block(L, vis["detail"], "reg", 40, ctx.sub, y + 6, maxw=700)
        put(img, L, k_in, (1 - k_in) * 60, 0.97 + 0.03 * k_in)
        say_y = box[3] + 70
    elif kind == "vs":
        reveal = float(vis.get("reveal", 1.6))
        text_block(L, vis.get("title", "Which sold more?"), "display", 84, ctx.fg, 400, maxw=860)
        put(img, L, k_in, (1 - k_in) * 30)
        on = t >= reveal
        for i, sd in enumerate(vis.get("sides", [])[:2]):
            C = layer()
            x0 = 100 if i == 0 else 560
            box = (x0, 600, x0 + 420, 1180)
            lit = on and i == vis.get("winner", 0)
            shadow_card(C, box, 44, ctx.card, ctx.dark)
            if lit:
                ImageDraw.Draw(C).rounded_rectangle(box, 44, outline=ctx.acc, width=8)
            cx = x0 + 210
            C.alpha_composite(icon(ctx, sd.get("icon", "box"), 150), (int(cx - 75), 650))
            yy = 830
            for ln in wrap(sd.get("name", ""), F("semi", 46), 360)[:3]:
                ImageDraw.Draw(C).text((cx, yy), ln, font=F("semi", 46), fill=ctx.fg, anchor="ma"); yy += 54
            ImageDraw.Draw(C).text((cx, yy + 14), sd.get("price", ""), font=F("med", 44), fill=ctx.sub, anchor="ma")
            if on:
                rp = p(t, reveal, 0.4)
                R = layer()
                ImageDraw.Draw(R).text((cx, 1090), sd.get("result", ""), font=F("display", 54),
                                       fill=ctx.acc if lit else ctx.sub, anchor="mm")
                C.alpha_composite(R if rp > 0.99 else _fade(R, rp))
            ent = p(t, 0.05 + 0.12 * i, 0.5) if not first else 1
            put(img, C, ent * (0.45 if on and not lit else 1), (1 - ent) * 80)
        if not on:
            V = layer()
            ImageDraw.Draw(V).text((W / 2, 890), "vs", font=F("display", 64), fill=ctx.sub, anchor="mm")
            put(img, V, k_in)
        if on and vis.get("note"):
            N = layer(); text_block(N, vis["note"], "reg", 40, ctx.sub, 1225)
            put(img, N, p(t, reveal + 0.2, 0.4))
        return
    elif kind == "bars":
        text_block(L, vis.get("title", ""), "display", 76, ctx.fg, 400, maxw=880)
        put(img, L, k_in, (1 - k_in) * 30)
        rows = vis.get("rows", [])
        mx = max(r["value"] for r in rows) or 1
        y = 640
        gap = min(130, int(620 / max(1, len(rows))))
        for i, r in enumerate(rows):
            B = layer(); d = ImageDraw.Draw(B)
            hi = i == vis.get("highlight", -1)
            d.text((X0, y), r["label"], font=F("semi", 44), fill=ctx.fg)
            d.text((X1, y), r.get("text", str(r["value"])), font=F("semi", 44), fill=ctx.acc if hi else ctx.sub, anchor="ra")
            g = p(t, 0.25 + i * 0.12, 0.8)
            d.rounded_rectangle([X0, y + 62, X1, y + 82], 10, fill=ctx.line)
            wbar = (X1 - X0) * r["value"] / mx * g
            if wbar > 20:
                d.rounded_rectangle([X0, y + 62, X0 + wbar, y + 82], 10, fill=ctx.acc if hi or vis.get("highlight", -1) < 0 else ctx.sub)
            put(img, B, p(t, 0.15 + i * 0.12, 0.4))
            y += gap
        say_y = y + 30
    elif kind == "ring":
        if vis.get("title"):
            text_block(L, vis["title"], "display", 76, ctx.fg, 400, maxw=880)
        put(img, L, k_in, (1 - k_in) * 30)
        Rg = layer(); d = ImageDraw.Draw(Rg)
        cx, cy, r, wdt = W / 2, 900, 270, 54
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=ctx.line, width=wdt)
        g = ease_io(clamp((t - 0.2) / 1.2)) * vis.get("pct", 50) / 100
        if g > 0.005:
            d.arc([cx - r, cy - r, cx + r, cy + r], -90, -90 + 360 * g, fill=ctx.acc, width=wdt)
        d.text((cx, cy - 10), f"{int(round(g * 100))}%", font=F("display", 150), fill=ctx.fg, anchor="mm")
        say_y = text_block(Rg, vis.get("label", ""), "med", 48, ctx.sub, cy + r + 70, maxw=820) + 60
        put(img, Rg, k_in)
    elif kind == "list":
        text_block(L, vis.get("title", ""), "display", 76, ctx.fg, 400, maxw=880)
        put(img, L, k_in, (1 - k_in) * 30)
        y = 640
        for i, it in enumerate(vis.get("items", [])):
            I = layer()
            I.alpha_composite(icon(ctx, it.get("icon", "check"), 96), (X0, y))
            yy = text_block(I, it["text"], "semi", 46, ctx.fg, y + 4, align="left", maxw=X1 - X0 - 130, x=X0 + 130,
                            accent_words="digits", acc=ctx.acc)
            e = p(t, 0.3 + i * 0.35, 0.45)
            put(img, I, e, (1 - e) * 40)
            y = max(yy, y + 96) + 54
        say_y = y + 10
    elif kind == "timeline":
        text_block(L, vis.get("title", ""), "display", 76, ctx.fg, 400, maxw=880)
        put(img, L, k_in, (1 - k_in) * 30)
        for i, key in enumerate(("before", "after")):
            s = vis.get(key, {})
            T = layer(); d = ImageDraw.Draw(T)
            cx = 290 if i == 0 else 790
            d.text((cx, 660), s.get("label", ""), font=F("semi", 44), fill=ctx.sub, anchor="mm")
            d.text((cx, 800), s.get("value", ""), font=F("display", 140), fill=ctx.fg if i == 0 else ctx.acc, anchor="mm")
            d.text((cx, 940), s.get("sub", ""), font=F("med", 46), fill=ctx.sub if i == 0 else ctx.fg, anchor="mm")
            e = p(t, 0.2 + i * 0.7, 0.5)
            put(img, T, e, (1 - e) * 40)
        say_y = 1040
        A_ = layer(); d = ImageDraw.Draw(A_)
        a = p(t, 0.6, 0.4)
        d.line([(470, 800), (470 + 140 * a, 800)], fill=ctx.acc, width=8)
        if a > 0.9:
            d.polygon([(610, 800), (588, 784), (588, 816)], fill=ctx.acc)
        put(img, A_, 1)
    elif kind == "cta":
        y = text_block(L, vis.get("big", "Follow"), "display", 150, ctx.fg, 620)
        text_block(L, vis.get("small", ""), "med", 52, ctx.sub, y + 20, maxw=820)
        d = ImageDraw.Draw(L); f = F("semi", 50)
        d.rounded_rectangle([W / 2 - 200, 1010, W / 2 + 200, 1110], 50, fill=ctx.acc)
        d.text((W / 2, 1060), "+ Follow", font=f, fill=(255, 255, 255), anchor="mm")
        if vis.get("source"):
            text_block(L, vis["source"], "reg", 32, ctx.sub, 1330, maxw=860)
        put(img, L, k_in, (1 - k_in) * 40)
        return
    if say:
        S = layer()
        text_block(S, say, "semi", 56, ctx.fg, say_y, maxw=860, lh=1.18, accent_words="digits", acc=ctx.acc)
        e = p(t, 0.2, 0.45)
        put(img, S, e, (1 - e) * 24)


def _fade(L, a):
    L = L.copy(); L.putalpha(L.getchannel("A").point(lambda v: int(v * a))); return L


def fmt(v, prefix, suffix, final):
    if prefix == "$" and final >= 1_000_000:
        s = f"{v / 1e6:.1f}M"
    elif final != int(final):
        s = f"{v:.1f}"
    else:
        s = f"{int(round(v)):,}"
    return f"{prefix}{s}{suffix}"


def chrome(ctx, img, T, total):
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([X0, 236, X1, 242], 3, fill=ctx.line)
    d.rounded_rectangle([X0, 236, X0 + max(6, (X1 - X0) * clamp(T / total)), 242], 3, fill=ctx.acc)


# ---------- music: soft, minimal ----------
def music(seconds, sr=44100, bpm=96, seed=0):
    rng = np.random.default_rng(seed)
    n = int(seconds * sr); t = np.arange(n) / sr
    out = np.zeros(n)
    beat = 60 / bpm
    prog = [[261.63, 329.63, 392.0, 493.88], [220.0, 261.63, 329.63, 392.0], [174.61, 220.0, 261.63, 329.63],
            [196.0, 246.94, 293.66, 392.0]]
    rot = int(rng.integers(0, 4)); prog = prog[rot:] + prog[:rot]
    bar = beat * 4
    for i in range(int(seconds / bar) + 2):  # warm pad
        ch = prog[i % 4]; s = i * bar
        m = (t >= s) & (t < s + bar + 0.6)
        if not m.any():
            continue
        tt = t[m] - s
        env = np.minimum(1, tt / 0.6) * np.exp(-np.maximum(0, tt - bar) * 4)
        for fq in ch:
            out[m] += 0.022 * env * (np.sin(2 * np.pi * fq * tt) + 0.3 * np.sin(2 * np.pi * fq * 2.001 * tt))
    k = 0
    for s in np.arange(0, seconds, beat / 2):  # pluck arpeggio
        ch = prog[int(s / bar) % 4]; fq = ch[[0, 2, 1, 3, 2, 1, 3, 2][k % 8]] * 2; k += 1
        i0 = int(s * sr); m = int(0.5 * sr); tt = np.arange(m) / sr
        pl = 0.05 * np.sin(2 * np.pi * fq * tt) * np.exp(-tt * 7)
        out[i0:i0 + m] += pl[:len(out[i0:i0 + m])]
    for s in np.arange(0, seconds, beat):  # soft kick + shaker
        i0 = int(s * sr); m = int(0.22 * sr); tt = np.arange(m) / sr
        kick = 0.16 * np.sin(2 * np.pi * (48 + 60 * np.exp(-tt * 35)) * tt) * np.exp(-tt * 14)
        out[i0:i0 + m] += kick[:len(out[i0:i0 + m])]
        h0 = int((s + beat / 2) * sr); hm = int(0.04 * sr)
        sh = 0.012 * rng.standard_normal(hm) * np.exp(-np.arange(hm) / sr * 90)
        out[h0:h0 + hm] += sh[:len(out[h0:h0 + hm])]
    fade = np.minimum(1, np.minimum(t / 0.05, (seconds - t) / 0.8))
    out *= np.clip(fade, 0, 1)
    return out / max(1e-6, np.abs(out).max()) * 0.5


def durations(scenes):
    for s in scenes:
        v = s["visual"]; nw = len((s.get("say") or "").split())
        base = {"hook": 2.0, "cta": 2.0, "statement": 2.6, "list": 1.2 + 0.9 * len(v.get("items", [])),
                "bars": 2.4 + 0.25 * len(v.get("rows", [])), "vs": 2.2 + float(v.get("reveal", 1.6)),
                "timeline": 3.0, "ring": 2.8, "card": 2.6, "number": 2.4 + float(v.get("tease", 0))}.get(v.get("kind"), 2.5)
        s["_dur"] = float(s.get("dur", max(base, 0.9 + 0.26 * nw + (float(v.get("tease", 0)) if v.get("kind") == "number" else 0))))
    return [s["_dur"] for s in scenes]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec"); ap.add_argument("out")
    ap.add_argument("--preview", type=int, default=-1); ap.add_argument("--at", type=float, default=-1)
    a = ap.parse_args()
    spec = json.load(open(a.spec))
    scenes = spec["scenes"]
    ctx = Ctx(spec.get("theme", "light"), spec.get("accent", "blue"))
    eb = spec.get("eyebrow", "")
    durs = durations(scenes); total = sum(durs)
    starts = list(np.cumsum([0] + durs[:-1]))

    offsets = {}

    def content(si, t):
        C = layer()
        s = scenes[si]
        draw_scene(ctx, C, s["visual"], t, durs[si], s.get("say"), eb, si == 0)
        return C

    def offset(si):
        # centre each scene's finished layout in the safe zone (y 360-1440)
        if si not in offsets:
            bb = content(si, durs[si] - 0.01).getchannel("A").getbbox()
            if not bb:
                offsets[si] = 0
            else:
                top, bot = bb[1], bb[3]
                off = 900 - (top + bot) / 2
                off = min(off, 1440 - bot); off = max(off, 360 - top)
                offsets[si] = int(off)
        return offsets[si]

    def frame(si, t, T):
        img = ctx.bg.copy()
        eyebrow(ctx, img, eb)
        cur = content(si, t)
        if si > 0 and t < 0.18:  # quick crossfade from the previous scene
            prev = layer(); prev.alpha_composite(content(si - 1, durs[si - 1] - 0.01), (0, offset(si - 1)))
            now = layer(); now.alpha_composite(cur, (0, offset(si)))
            img.alpha_composite(Image.blend(prev, now, t / 0.18))
        else:
            img.alpha_composite(cur, (0, offset(si)))
        chrome(ctx, img, T, total)
        return img.convert("RGB")

    if a.preview >= 0:
        si = a.preview; t = a.at if a.at >= 0 else durs[si] * 0.85
        frame(si, t, starts[si] + t).save(a.out); print(a.out); return

    tmp = tempfile.mkdtemp()
    import soundfile as sf
    sr = 44100
    wav = os.path.join(tmp, "m.wav")
    sf.write(wav, music(total, sr, spec.get("bpm", 96), seed=abs(hash(a.spec)) % 1000), sr)
    vid_tmp = os.path.join(tmp, "v.tmp.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
                           vid_tmp], stdin=subprocess.PIPE)
    si = 0
    for fi in range(int(total * FPS)):
        T = fi / FPS
        while si < len(scenes) - 1 and T >= starts[si + 1]:
            si += 1
        ff.stdin.write(frame(si, T - starts[si], T).tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    os.replace(vid_tmp, a.out)
    json.dump({"total": total, "scenes": [{"start": float(s0), "dur": d} for s0, d in zip(starts, durs)]},
              open(a.out + ".timeline.json", "w"))
    print(a.out, f"{total:.1f}s")


if __name__ == "__main__":
    main()
