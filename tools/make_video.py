#!/usr/bin/env python3
"""Build a vertical 1080x1920 slideshow video from a JSON spec.

Usage: python3 make_video.py spec.json out.mp4

Spec format:
{
  "kicker": "WHAT'S SELLING - WEEK OF DEC 7",
  "slides": [
    {"type": "hook", "title": "...", "sub": "...", "secs": 2.5},
    {"type": "item", "rank": "1", "title": "...", "stat": "...", "sub": "...", "secs": 3.5},
    {"type": "cta", "title": "...", "sub": "...", "secs": 2.5}
  ]
}
"""
import json, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BG_TOP, BG_BOT = (14, 14, 22), (34, 18, 48)
ACCENT = (255, 64, 129)
ACCENT2 = (37, 244, 238)
WHITE, GREY = (255, 255, 255), (190, 190, 205)


def font(path, size):
    return ImageFont.truetype(path, size)


def wrap(draw, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def block(draw, text, path, size, y, color, max_w=920, gap=1.18):
    fnt = font(path, size)
    lines = wrap(draw, text, fnt, max_w)
    while len(lines) > 4 and size > 40:
        size -= 6
        fnt = font(path, size)
        lines = wrap(draw, text, fnt, max_w)
    for ln in lines:
        tw = draw.textlength(ln, font=fnt)
        draw.text(((W - tw) / 2, y), ln, font=fnt, fill=color)
        y += int(size * gap)
    return y


def background():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for yy in range(H):
        t = yy / H
        c = tuple(int(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * t) for i in range(3))
        d.line([(0, yy), (W, yy)], fill=c)
    return img, d


def render_slide(s, kicker, idx, total):
    img, d = background()
    # kicker + progress dots
    block(d, kicker, BOLD, 34, 150, ACCENT2)
    dot_w = 60
    x0 = (W - total * dot_w) / 2
    for i in range(total):
        col = ACCENT if i <= idx else (70, 70, 90)
        d.rounded_rectangle([x0 + i * dot_w + 8, 220, x0 + (i + 1) * dot_w - 8, 230], 5, fill=col)
    # safe zone: keep text between y=300 and y=1450 (TikTok UI covers the bottom)
    t = s.get("type", "item")
    if t == "item":
        rank = s.get("rank", "")
        y = 380
        if rank:
            block(d, "#" + rank, BOLD, 220, y, ACCENT)
            y += 300
        y = block(d, s.get("title", ""), BOLD, 78, y, WHITE) + 40
        if s.get("stat"):
            y = block(d, s["stat"], BOLD, 64, y, ACCENT2) + 30
        if s.get("sub"):
            block(d, s["sub"], REG, 46, y, GREY)
    else:
        y = 560 if t == "hook" else 640
        y = block(d, s.get("title", ""), BOLD, 96, y, WHITE) + 50
        if s.get("sub"):
            block(d, s["sub"], REG, 52, y, ACCENT2 if t == "cta" else GREY)
    # small AI disclosure
    block(d, "AI-generated summary of public sales data", REG, 28, 1460, (120, 120, 140))
    return img


def main(spec_path, out_path):
    spec = json.load(open(spec_path))
    slides, kicker = spec["slides"], spec.get("kicker", "")
    tmp = tempfile.mkdtemp()
    parts = []
    for i, s in enumerate(slides):
        png = os.path.join(tmp, f"s{i}.png")
        render_slide(s, kicker, i, len(slides)).save(png)
        secs = float(s.get("secs", 3))
        part = os.path.join(tmp, f"p{i}.mp4")
        part_tmp = os.path.join(tmp, f"p{i}.tmp.mp4")
        vf = (f"format=yuv420p,loop=-1:1,trim=duration={secs},"
              f"zoompan=z='min(1+0.0006*on,1.04)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},"
              f"fade=t=in:st=0:d=0.25")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", png,
                        "-vf", vf, "-t", str(secs), "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                        "-pix_fmt", "yuv420p", "-r", str(FPS), part_tmp], check=True)
        os.rename(part_tmp, part)
        parts.append(part)
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for p in parts:
            f.write(f"file '{p}'\n")
    total = sum(float(s.get("secs", 3)) for s in slides)
    # silent stereo track: some players and uploaders expect an audio stream
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-f", "lavfi", "-t", str(total), "-i", "anullsrc=r=44100:cl=stereo",
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-shortest",
                    "-movflags", "+faststart", out_path + ".tmp.mp4"], check=True)
    os.rename(out_path + ".tmp.mp4", out_path)
    print(out_path)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
