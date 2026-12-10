#!/usr/bin/env python3
"""Quality check for a rendered video (tools/studio.py or animate.py). Run after every render, before committing:

    python3 tools/check_video.py specs/DATE-slug.json videos/DATE-slug.mp4 [--sheet OUT.png]

Automatic checks (FAIL = must fix and re-render, WARN = look closely at the sheet):
  - frame 0 shows the hook (not a blank background); length 6-16 s (text mode); audio present
  - icon matches the product named on screen (no phone icon on headphones, etc.)
  - if a voice is used: every scene's narration mentions what that scene shows (name or number)
  - every number in on-screen text is consistent with the scene's visual data, else WARN
  - no "AI" wording on screen, nothing explicit, CTA has a source line
Then it writes a contact sheet (frame 0, plus each scene early and at its end) - OPEN IT AND LOOK:
the words, numbers, icon and product on each frame must all describe the same thing.
"""
import argparse, json, re, subprocess, sys, tempfile, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ICON_RULES = [  # (keywords in product name, allowed icons)
    (r"headphone|earbud|crusher|airpod|speaker", {"headphones"}),
    (r"power station|ecoflow|delta|generator|battery|jump start|noco|boost", {"battery"}),
    (r"\btv\b|television|projector|fire tv|monitor", {"tv"}),
    (r"mattress|topper|pillow|comforter|duvet|sheet|bedding|\bbed\b", {"bed", "blanket"}),
    (r"blanket|throw|hoodie blanket", {"blanket"}),
    (r"serum|toner|skincare|skin care|cream|sunscreen|balm|body care|shampoo|lotion|deodorant", {"bottle"}),
    (r"lipstick|\blip\b|gloss|makeup|concealer|blush", {"lipstick", "bottle"}),
    (r"console|controller|playground|gaming|game", {"controller"}),
    (r"\bdog|\bcat\b|\bpet|litter|treat", {"paw"}),
    (r"shirt|tee|legging|skirt|dress|jacket|hoodie|bra\b|jeans|sweater", {"shirt"}),
    (r"vacuum|mop|robot vac|roborock|navigator", {"home"}),
    (r"phone|iphone|galaxy|charger|case", {"phone"}),
]
BANNED = re.compile(r"\bai\b|a\.i\.|ai-generated|artificial intelligence|sex|nude|naked|porn|xxx|fuck|shit", re.I)


def nums(text):
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*\.?\d*", text or "")}


def fmt_forms(v, prefix):
    out = {str(int(v)), f"{v:,.0f}".replace(",", "")}
    if v >= 1_000_000:
        out |= {f"{v/1e6:.1f}", f"{v/1e6:.0f}"}
    if v >= 1000:
        out |= {f"{v/1e3:.0f}", f"{v/1e3:.1f}"}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec"); ap.add_argument("video"); ap.add_argument("--sheet")
    a = ap.parse_args()
    spec = json.load(open(a.spec))
    scenes = spec["scenes"]
    text_mode = spec.get("mode") == "text" or "voice" not in spec  # studio specs have no voice
    fails, warns = [], []

    # ---- probe ----
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", a.video],
                                   capture_output=True, text=True).stdout)
    dur = float(pr["format"]["duration"])
    if text_mode and not 6 <= dur <= 17:
        fails.append(f"length {dur:.1f}s is outside 6-16s")
    if not any(s["codec_type"] == "audio" for s in pr["streams"]):
        fails.append("no audio track")
    else:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", a.video, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                             capture_output=True).stdout
        pcm = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
        if pcm.size == 0 or np.sqrt((pcm ** 2).mean()) < 0.005:
            fails.append("audio is silent")

    # ---- timeline ----
    tl_path = a.video + ".timeline.json"
    if os.path.exists(tl_path):
        tl = json.load(open(tl_path))["scenes"]
    else:
        warns.append("no timeline file; frames sampled evenly")
        step = dur / len(scenes)
        tl = [{"start": i * step, "dur": step} for i in range(len(scenes))]

    # ---- frames ----
    tmp = tempfile.mkdtemp()

    def frame(t, name):
        p = os.path.join(tmp, name + ".png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0, t):.2f}", "-i", a.video, "-frames:v", "1", p])
        return Image.open(p).convert("RGB")

    shots = [("frame 0 (thumbnail)", frame(0, "f0"))]
    lum = np.asarray(shots[0][1].convert("L"), np.float32)[330:1450]
    if (np.abs(lum - np.median(lum)) > 60).mean() < 0.01:
        fails.append("frame 0 looks blank: hook text not visible at t=0")
    for i, (s, t) in enumerate(zip(scenes, tl)):
        shots.append((f"scene {i} early", frame(t["start"] + min(0.5, t["dur"] * 0.2), f"s{i}a")))
        shots.append((f"scene {i} end", frame(t["start"] + t["dur"] - 0.15, f"s{i}b")))

    # ---- content rules ----
    for i, s in enumerate(scenes):
        v = s.get("visual", {})
        kind = v.get("kind")
        KNOWN = {"hook", "number", "card", "vs", "bars", "ring", "list", "timeline", "statement", "cta", "stat", "badge", "split"}
        if kind not in KNOWN:
            fails.append(f"scene {i}: unknown visual kind {kind!r}")
        onscreen = " ".join(str(x) for x in [s.get("say", ""), v.get("big", ""), v.get("small", ""), v.get("name", ""),
                                             v.get("label", ""), v.get("text", ""), v.get("stat", ""), v.get("detail", ""),
                                             " ".join(r.get("label", "") + " " + str(r.get("text", "")) for r in v.get("rows", [])),
                                             " ".join(it.get("text", "") for it in v.get("items", [])),
                                             v.get("unit", ""), v.get("title", ""), v.get("left", ""), v.get("right", ""),
                                             v.get("badge", ""), v.get("note", ""), v.get("tease_hint", "")])
        for side in v.get("sides", []):
            onscreen += " " + " ".join(str(side.get(k, "")) for k in ("name", "price", "result"))
        if BANNED.search(onscreen):
            fails.append(f"scene {i}: banned wording on screen: {BANNED.search(onscreen).group(0)!r}")
        # icon vs product
        items = [(v.get("name", "") + " " + v.get("big", ""), v.get("icon"))] if v.get("icon") else []
        items += [(sd.get("name", ""), sd.get("icon", "box")) for sd in v.get("sides", [])]
        for name, ic in items:
            for pat, allowed in ICON_RULES:
                if re.search(pat, name, re.I):
                    if ic not in allowed:
                        fails.append(f"scene {i}: icon '{ic}' does not match '{name.strip()}' (use {sorted(allowed)})")
                    break
            else:
                if ic == "phone" and not re.search(r"phone", name, re.I):
                    fails.append(f"scene {i}: phone icon used for '{name.strip()}'")
        # numbers on screen vs visual data
        if kind in ("stat", "number"):
            vals = fmt_forms(float(v.get("value", 0)), v.get("prefix", ""))
            if nums(s.get("say", "")) and not (nums(s.get("say", "")) & vals) and not v.get("tease"):
                warns.append(f"scene {i}: line mentions {sorted(nums(s.get('say','')))} but the big number is {v.get('value')} - check they describe the same thing")
        if kind == "ring" and nums(s.get("say", "")) and str(v.get("pct")) not in nums(s.get("say", "")):
            fails.append(f"scene {i}: line says {sorted(nums(s.get('say','')))} but the ring shows {v.get('pct')}%")
        if kind == "split" and nums(s.get("say", "")) and str(v.get("left_pct")) not in nums(s.get("say", "")):
            fails.append(f"scene {i}: line says {sorted(nums(s.get('say','')))} but the bar shows {v.get('left_pct')}%")
        # voice must match what is shown
        if not text_mode and kind in ("stat", "badge", "split", "vs"):
            said = s.get("say", "").lower()
            name_hit = any(w.lower() in said for w in re.findall(r"[A-Za-z]{4,}", v.get("name", "") + " " + v.get("title", "")))
            if not name_hit:
                fails.append(f"scene {i}: narration does not mention what is on screen ({v.get('name') or v.get('title')})")
        if kind == "cta" and not v.get("source"):
            fails.append("CTA scene has no source line")

    # ---- sheet ----
    cols = 4
    tw, th = 270, 480
    rows = (len(shots) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (th + 30)), (20, 20, 20))
    dr = ImageDraw.Draw(sheet)
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
    for k, (lab, im) in enumerate(shots):
        x, y = (k % cols) * tw, (k // cols) * (th + 30)
        sheet.paste(im.resize((tw, th)), (x, y + 30))
        dr.text((x + 6, y + 6), lab, font=f, fill=(255, 255, 255))
    sheet_path = a.sheet or a.video.rsplit(".", 1)[0] + ".check.png"
    sheet.save(sheet_path)

    print(f"{a.video}: {dur:.1f}s, {len(scenes)} scenes. Contact sheet: {sheet_path}")
    for w in warns:
        print("WARN:", w)
    for x in fails:
        print("FAIL:", x)
    print("RESULT:", "FAIL" if fails else "PASS (now look at the contact sheet)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
