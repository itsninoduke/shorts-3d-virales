#!/usr/bin/env python3
"""Generate 26 reference style stills for docs/img/ — one per format style."""
import os, math, random
from PIL import Image, ImageDraw, ImageFont
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

W, H = 640, 360
OUT = os.path.join(os.path.dirname(__file__), "img")
os.makedirs(OUT, exist_ok=True)

random.seed(42)

def save(img, name):
    img.save(os.path.join(OUT, name))
    print(f"  {name}")

def get_font(size=20):
    for p in ["/System/Library/Fonts/Helvetica.ttc",
              "/System/Library/Fonts/SFNSMono.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
        if os.path.exists(p):
            try: return ImageFont.truetype(p, size)
            except: pass
    return ImageFont.load_default()

font_sm = get_font(14)
font_md = get_font(20)
font_lg = get_font(28)
font_xl = get_font(36)

def label(draw, text, x, y, font=None, fill="white"):
    f = font or font_md
    draw.text((x, y), text, fill=fill, font=f)

def lowpoly_face(draw, cx, cy, r, bg_color, face_color="#FFD5B8"):
    pts = []
    for i in range(6):
        a = math.radians(60 * i - 90)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    draw.polygon(pts, fill=face_color, outline="#C9A07B")
    ey = cy - r * 0.15
    draw.ellipse([cx - r*0.3 - 5, ey - 5, cx - r*0.3 + 5, ey + 5], fill="#333")
    draw.ellipse([cx + r*0.3 - 5, ey - 5, cx + r*0.3 + 5, ey + 5], fill="#333")
    draw.arc([cx - r*0.2, cy + r*0.1, cx + r*0.2, cy + r*0.35], 0, 180, fill="#333", width=2)

# ── LOW-POLY (pastels, flat) ──────────────────────────────────────

print("Low-poly:")

# face_closeup
img = Image.new("RGB", (W, H), "#A8D8EA")
d = ImageDraw.Draw(img)
lowpoly_face(d, W//2, H//2, 120, "#A8D8EA")
label(d, "LOW-POLY · CLOSE-UP", 20, H - 40, font_sm, "#555")
save(img, "face_closeup.png")

# face_closeup_outdoor
img = Image.new("RGB", (W, H), "#7EC8A0")
d = ImageDraw.Draw(img)
d.rectangle([0, H*0.7, W, H], fill="#5B8C5A")
for i in range(8):
    x = random.randint(0, W)
    h = random.randint(20, 60)
    d.polygon([(x, H*0.7), (x - 15, H*0.7 - h), (x + 15, H*0.7 - h)], fill="#4A7A4A")
lowpoly_face(d, W//2, H//2 - 20, 100, "#7EC8A0")
label(d, "LOW-POLY · OUTDOOR", 20, H - 40, font_sm, "#333")
save(img, "face_closeup_outdoor.png")

# wide_room_gag
img = Image.new("RGB", (W, H), "#F0E6D3")
d = ImageDraw.Draw(img)
d.rectangle([0, H*0.65, W, H], fill="#C4A882")
d.rectangle([0, 0, W, H*0.35], fill="#D4C4A8")
d.line([(0, H*0.35), (W, H*0.35)], fill="#B0A080", width=2)
d.rectangle([50, H*0.3, 150, H*0.65], fill="#8B7355", outline="#6B5335")
d.rectangle([400, H*0.2, 550, H*0.65], fill="#A0522D", outline="#7B3F1E")
lowpoly_face(d, 300, H*0.45, 40, "#F0E6D3")
d.rectangle([280, H*0.55, 320, H*0.65], fill="#4A90D9")
label(d, "LOW-POLY · WIDE ROOM", 20, H - 40, font_sm, "#555")
save(img, "wide_room_gag.png")

# object_label
img = Image.new("RGB", (W, H), "#B8D4E3")
d = ImageDraw.Draw(img)
d.ellipse([W//2 - 60, H//2 - 60, W//2 + 60, H//2 + 60], fill="#E74C3C", outline="#C0392B")
d.rectangle([W//2 - 80, H//2 + 70, W//2 + 80, H//2 + 100], fill="#333")
label(d, "MANZANA", W//2 - 40, H//2 + 73, font_sm, "white")
label(d, "LOW-POLY · OBJECT LABEL", 20, H - 40, font_sm, "#555")
save(img, "object_label.png")

# prop_label_gag
img = Image.new("RGB", (W, H), "#E8D5B7")
d = ImageDraw.Draw(img)
d.rectangle([W//2 - 40, H*0.3, W//2 + 40, H*0.7], fill="#8B4513", outline="#6B3410")
d.ellipse([W//2 - 25, H*0.15, W//2 + 25, H*0.35], fill="#228B22")
d.rectangle([W//2 - 70, H*0.5, W//2 + 70, H*0.6], fill="white", outline="#333")
label(d, '"NO TOCAR"', W//2 - 42, H*0.52, font_sm, "#333")
label(d, "LOW-POLY · PROP LABEL", 20, H - 40, font_sm, "#555")
save(img, "prop_label_gag.png")

# ice_gag
img = Image.new("RGB", (W, H), "#D6EAF8")
d = ImageDraw.Draw(img)
d.rectangle([0, H*0.7, W, H], fill="#AED6F1")
pts = [(W//2 - 50, H*0.7), (W//2, H*0.3), (W//2 + 50, H*0.7)]
d.polygon(pts, fill="#E8F4FD", outline="#85C1E9")
pts2 = [(W//2 - 80, H*0.7), (W//2 - 60, H*0.5), (W//2 - 20, H*0.7)]
d.polygon(pts2, fill="#EBF5FB", outline="#85C1E9")
lowpoly_face(d, W//2 + 150, H*0.5, 35, "#D6EAF8")
d.rectangle([W//2 + 130, H*0.6, W//2 + 170, H*0.7], fill="#4A90D9")
label(d, "LOW-POLY · VISUAL GAG", 20, H - 40, font_sm, "#555")
save(img, "ice_gag.png")

# ── 3D-ANIMATED (dark, cinematic) ────────────────────────────────

print("3D-animated:")

# vessel_seams
img = Image.new("RGB", (W, H), "#1A1A2E")
d = ImageDraw.Draw(img)
d.ellipse([W//2 - 100, H//2 - 60, W//2 + 100, H//2 + 60], fill="#8B0000", outline="#FF4444")
d.ellipse([W//2 - 70, H//2 - 35, W//2 + 70, H//2 + 35], fill="#1A1A2E")
for i in range(5):
    y = H//2 - 50 + i * 25
    d.line([(W//2 - 90, y), (W//2 + 90, y)], fill="#FF666644", width=1)
label(d, "3D-ANIMATED · VESSEL CROSS-SECTION", 20, H - 40, font_sm, "#FF6666")
save(img, "vessel_seams.png")

# xray
img = Image.new("RGB", (W, H), "#0A0A1A")
d = ImageDraw.Draw(img)
for i in range(3):
    cx, cy = W//2 + (i - 1) * 120, H//2
    r = 40 + i * 10
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline="#00FF88", width=2)
    d.ellipse([cx - r + 10, cy - r + 10, cx + r - 10, cy + r - 10], outline="#00AA55", width=1)
d.line([(100, H//2), (540, H//2)], fill="#00FF8844", width=1)
label(d, "3D-ANIMATED · X-RAY VIEW", 20, H - 40, font_sm, "#00FF88")
save(img, "xray.png")

# before_after_shots
img = Image.new("RGB", (W, H), "#111")
d = ImageDraw.Draw(img)
d.rectangle([20, 40, W//2 - 10, H - 40], fill="#2C2C2C")
d.rectangle([W//2 + 10, 40, W - 20, H - 40], fill="#1A1A2E")
d.ellipse([80, 100, 240, 260], fill="#555")
d.ellipse([W//2 + 70, 100, W//2 + 230, 260], fill="#8B0000", outline="#FF4444")
label(d, "BEFORE", 120, 50, font_sm, "#888")
label(d, "AFTER", W//2 + 120, 50, font_sm, "#FF6666")
label(d, "3D-ANIMATED · BEFORE / AFTER", 20, H - 40, font_sm, "#888")
save(img, "before_after_shots.png")

# city_before_after
img = Image.new("RGB", (W, H), "#0D1117")
d = ImageDraw.Draw(img)
for side, x_off, col in [("left", 20, "#334"), ("right", W//2 + 10, "#1A2A3A")]:
    d.rectangle([x_off, 40, x_off + W//2 - 30, H - 40], fill=col)
    for j in range(5):
        bx = x_off + 15 + j * 55
        bh = random.randint(80, 200)
        c = "#555" if side == "left" else "#2980B9"
        d.rectangle([bx, H - 40 - bh, bx + 40, H - 40], fill=c)
        for wy in range(H - 40 - bh + 10, H - 50, 20):
            d.rectangle([bx + 8, wy, bx + 18, wy + 8], fill="#FFD700" if side == "right" else "#888")
label(d, "3D-ANIMATED · CITY COMPARISON", 20, H - 40, font_sm, "#2980B9")
save(img, "city_before_after.png")

# ocean_scene
img = Image.new("RGB", (W, H), "#0C2340")
d = ImageDraw.Draw(img)
for y in range(H//2, H, 3):
    alpha = int(40 + (y - H//2) * 0.5)
    c = (12, 60 + alpha, 120 + min(alpha, 80))
    d.line([(0, y), (W, y)], fill=c)
d.ellipse([W//2 - 30, H//2 + 40, W//2 + 30, H//2 + 100], fill="#1A5276", outline="#2980B9")
d.arc([50, H//3, W - 50, H//3 + 100], 200, 340, fill="#F39C12", width=3)
label(d, "3D-ANIMATED · OCEAN", 20, H - 40, font_sm, "#2980B9")
save(img, "ocean_scene.png")

# sun_direction
img = Image.new("RGB", (W, H), "#1A1A2E")
d = ImageDraw.Draw(img)
d.ellipse([50, 50, 130, 130], fill="#F1C40F")
for a_deg in range(0, 360, 45):
    a = math.radians(a_deg)
    x1, y1 = 90 + 50 * math.cos(a), 90 + 50 * math.sin(a)
    x2, y2 = 90 + 70 * math.cos(a), 90 + 70 * math.sin(a)
    d.line([(x1, y1), (x2, y2)], fill="#F1C40F", width=2)
d.rectangle([300, 150, 500, 300], fill="#2C3E50", outline="#34495E")
d.line([(130, 90), (300, 200)], fill="#F1C40F88", width=2)
label(d, "KEY", 310, 160, font_sm, "#F1C40F")
d.line([(320, 300), (320, 180)], fill="#3498DB88", width=2)
label(d, "FILL", 330, 250, font_sm, "#3498DB")
label(d, "3D-ANIMATED · LIGHTING DIRECTION", 20, H - 40, font_sm, "#F1C40F")
save(img, "sun_direction.png")

# pbr_neutral
img = Image.new("RGB", (W, H), "#2C2C2C")
d = ImageDraw.Draw(img)
for i, (name, col) in enumerate([("Diffuse", "#B0B0B0"), ("Roughness", "#666"),
                                   ("Metallic", "#DDD"), ("Normal", "#8080FF")]):
    x = 40 + i * 150
    d.ellipse([x, 80, x + 100, 180], fill=col, outline="#444")
    label(d, name, x + 10, 190, font_sm, "#AAA")
label(d, "3D-ANIMATED · PBR MATERIALS", 20, H - 40, font_sm, "#AAA")
save(img, "pbr_neutral.png")

# preview_all_shots
img = Image.new("RGB", (W, H), "#111")
d = ImageDraw.Draw(img)
cols, rows = 4, 3
pw, ph = (W - 50) // cols, (H - 60) // rows
for r in range(rows):
    for c in range(cols):
        x, y = 10 + c * (pw + 10), 10 + r * (ph + 10)
        shade = random.randint(30, 80)
        d.rectangle([x, y, x + pw, y + ph], fill=(shade, shade + 20, shade + 40))
        label(d, f"S{r * cols + c + 1}", x + 5, y + 3, font_sm, "#888")
label(d, "3D-ANIMATED · ALL SHOTS PREVIEW", 20, H - 40, font_sm, "#888")
save(img, "preview_all_shots.png")

# ── 3D-DOCUMENTARY (dark studio, neon data) ──────────────────────

print("3D-documentary:")

# template_2d
img = Image.new("RGB", (W, H), "#0D1117")
d = ImageDraw.Draw(img)
d.rectangle([60, 40, W - 60, H - 60], outline="#30363D")
pts = [(80, H - 80)]
for i in range(10):
    pts.append((80 + i * 50, H - 80 - random.randint(20, 200)))
pts.append((W - 80, H - 80))
d.line(pts[1:-1], fill="#58A6FF", width=3)
for x, y in pts[1:-1]:
    d.ellipse([x - 4, y - 4, x + 4, y + 4], fill="#58A6FF")
label(d, "3D-DOC · 2D CHART OVERLAY", 20, H - 40, font_sm, "#58A6FF")
save(img, "template_2d.png")

# template_3d
img = Image.new("RGB", (W, H), "#0D1117")
d = ImageDraw.Draw(img)
bars = [(100, 180, "#FF6B6B"), (200, 250, "#4ECDC4"), (300, 140, "#45B7D1"),
        (400, 220, "#96CEB4"), (500, 160, "#FFEAA7")]
for x, h, c in bars:
    d.polygon([(x, H - 60), (x + 40, H - 60), (x + 60, H - 80), (x + 20, H - 80)], fill="#30363D")
    d.polygon([(x, H - 60), (x, H - 60 - h), (x + 40, H - 60 - h), (x + 40, H - 60)], fill=c)
    d.polygon([(x + 40, H - 60), (x + 40, H - 60 - h), (x + 60, H - 80 - h), (x + 60, H - 80)], fill=c)
label(d, "3D-DOC · 3D DATA VIZ", 20, H - 40, font_sm, "#4ECDC4")
save(img, "template_3d.png")

# chart_bar
img = Image.new("RGB", (W, H), "#0D1117")
d = ImageDraw.Draw(img)
colors = ["#FF6B6B", "#4ECDC4", "#45B7D1", "#96CEB4", "#FFEAA7", "#DDA0DD"]
for i in range(6):
    x = 80 + i * 85
    h = random.randint(60, 230)
    d.rectangle([x, H - 60 - h, x + 60, H - 60], fill=colors[i])
d.line([(70, H - 60), (W - 30, H - 60)], fill="#30363D", width=2)
d.line([(70, 30), (70, H - 60)], fill="#30363D", width=2)
label(d, "3D-DOC · BAR CHART", 20, H - 40, font_sm, "#58A6FF")
save(img, "chart_bar.png")

# chart_earth
img = Image.new("RGB", (W, H), "#0D1117")
d = ImageDraw.Draw(img)
cx, cy, r = W//2, H//2, 130
d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#1A3A5C", outline="#2980B9", width=2)
for _ in range(15):
    ax = cx + random.randint(-r + 20, r - 20)
    ay = cy + random.randint(-r + 20, r - 20)
    if (ax - cx)**2 + (ay - cy)**2 < (r - 10)**2:
        d.ellipse([ax - 3, ay - 3, ax + 3, ay + 3], fill="#E74C3C")
for la in range(-60, 90, 30):
    y = cy + int(r * math.sin(math.radians(la)))
    hw = int(r * math.cos(math.radians(la)))
    d.arc([cx - hw, y - 3, cx + hw, y + 3], 0, 360, fill="#2980B944")
label(d, "3D-DOC · GLOBE MAP", 20, H - 40, font_sm, "#2980B9")
save(img, "chart_earth.png")

# chart_scatter
img = Image.new("RGB", (W, H), "#0D1117")
d = ImageDraw.Draw(img)
d.line([(70, H - 60), (W - 30, H - 60)], fill="#30363D", width=2)
d.line([(70, 30), (70, H - 60)], fill="#30363D", width=2)
for _ in range(40):
    x = random.randint(80, W - 40)
    y = random.randint(40, H - 70)
    r = random.randint(3, 8)
    c = random.choice(["#FF6B6B", "#4ECDC4", "#45B7D1"])
    d.ellipse([x - r, y - r, x + r, y + r], fill=c)
label(d, "3D-DOC · SCATTER PLOT", 20, H - 40, font_sm, "#4ECDC4")
save(img, "chart_scatter.png")

# crowd_grid
img = Image.new("RGB", (W, H), "#0D1117")
d = ImageDraw.Draw(img)
for row in range(6):
    for col in range(12):
        x = 40 + col * 48
        y = 30 + row * 50
        c = "#58A6FF" if random.random() > 0.3 else "#30363D"
        d.ellipse([x + 8, y, x + 24, y + 16], fill=c)
        d.rectangle([x + 10, y + 16, x + 22, y + 36], fill=c)
label(d, "3D-DOC · CROWD GRID", 20, H - 40, font_sm, "#58A6FF")
save(img, "crowd_grid.png")

# ── CARTOON (bright, saturated) ───────────────────────────────────

print("Cartoon:")

# cartoon_character
img = Image.new("RGB", (W, H), "#FFE4B5")
d = ImageDraw.Draw(img)
cx, cy = W//2, H//2 - 20
d.ellipse([cx - 50, cy - 70, cx + 50, cy + 10], fill="#FFDAB9", outline="#E8A87C", width=3)
d.ellipse([cx - 25, cy - 40, cx - 10, cy - 20], fill="white", outline="#333", width=2)
d.ellipse([cx + 10, cy - 40, cx + 25, cy - 20], fill="white", outline="#333", width=2)
d.ellipse([cx - 20, cy - 33, cx - 15, cy - 27], fill="#333")
d.ellipse([cx + 15, cy - 33, cx + 20, cy - 27], fill="#333")
d.arc([cx - 15, cy - 10, cx + 15, cy + 5], 0, 180, fill="#333", width=3)
d.rectangle([cx - 40, cy + 10, cx + 40, cy + 100], fill="#E74C3C", outline="#C0392B", width=2)
d.rectangle([cx - 15, cy + 100, cx - 5, cy + 150], fill="#FFDAB9")
d.rectangle([cx + 5, cy + 100, cx + 15, cy + 150], fill="#FFDAB9")
label(d, "CARTOON · CHARACTER", 20, H - 40, font_sm, "#C0392B")
save(img, "cartoon_character.png")

# cartoon_scene
img = Image.new("RGB", (W, H), "#87CEEB")
d = ImageDraw.Draw(img)
d.rectangle([0, H*0.6, W, H], fill="#2ECC71")
d.ellipse([W - 120, 30, W - 20, 130], fill="#F1C40F")
for i in range(3):
    tx = 100 + i * 200
    d.rectangle([tx - 8, H*0.3, tx + 8, H*0.6], fill="#8B4513")
    d.ellipse([tx - 40, H*0.15, tx + 40, H*0.4], fill="#27AE60")
d.rectangle([250, H*0.35, 380, H*0.6], fill="#E74C3C", outline="#C0392B", width=2)
d.rectangle([290, H*0.4, 340, H*0.6], fill="#8B4513")
d.polygon([(240, H*0.35), (315, H*0.15), (390, H*0.35)], fill="#C0392B")
label(d, "CARTOON · SCENE", 20, H - 40, font_sm, "#2C3E50")
save(img, "cartoon_scene.png")

# cartoon_expression
img = Image.new("RGB", (W, H), "#FFF8DC")
d = ImageDraw.Draw(img)
expressions = ["NEUTRAL", "HAPPY", "ANGRY", "SHOCKED", "SAD"]
for i, expr in enumerate(expressions):
    cx = 60 + i * 120
    cy = H//2 - 20
    r = 35
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#FFDAB9", outline="#E8A87C", width=2)
    if expr == "HAPPY":
        d.arc([cx - 12, cy + 2, cx + 12, cy + 18], 0, 180, fill="#333", width=2)
        d.arc([cx - 15, cy - 15, cx - 5, cy - 5], 200, 340, fill="#333", width=2)
        d.arc([cx + 5, cy - 15, cx + 15, cy - 5], 200, 340, fill="#333", width=2)
    elif expr == "ANGRY":
        d.line([(cx - 15, cy - 18), (cx - 5, cy - 10)], fill="#333", width=2)
        d.line([(cx + 15, cy - 18), (cx + 5, cy - 10)], fill="#333", width=2)
        d.ellipse([cx - 12, cy - 10, cx - 6, cy - 4], fill="#333")
        d.ellipse([cx + 6, cy - 10, cx + 12, cy - 4], fill="#333")
        d.arc([cx - 10, cy + 5, cx + 10, cy + 20], 180, 360, fill="#333", width=2)
    elif expr == "SHOCKED":
        d.ellipse([cx - 14, cy - 16, cx - 4, cy - 2], fill="white", outline="#333", width=2)
        d.ellipse([cx + 4, cy - 16, cx + 14, cy - 2], fill="white", outline="#333", width=2)
        d.ellipse([cx - 10, cy - 11, cx - 8, cy - 7], fill="#333")
        d.ellipse([cx + 8, cy - 11, cx + 10, cy - 7], fill="#333")
        d.ellipse([cx - 6, cy + 5, cx + 6, cy + 18], fill="#333")
    elif expr == "SAD":
        d.arc([cx - 10, cy + 8, cx + 10, cy + 22], 180, 360, fill="#333", width=2)
        d.ellipse([cx - 12, cy - 12, cx - 6, cy - 6], fill="#333")
        d.ellipse([cx + 6, cy - 12, cx + 12, cy - 6], fill="#333")
        d.line([(cx + 12, cy - 6), (cx + 14, cy + 10)], fill="#3498DB", width=2)
    else:
        d.ellipse([cx - 12, cy - 12, cx - 6, cy - 6], fill="#333")
        d.ellipse([cx + 6, cy - 12, cx + 12, cy - 6], fill="#333")
        d.line([(cx - 8, cy + 8), (cx + 8, cy + 8)], fill="#333", width=2)
    label(d, expr, cx - len(expr) * 3.5, cy + r + 8, font_sm, "#666")
label(d, "CARTOON · EXPRESSION SHEET", 20, H - 40, font_sm, "#C0392B")
save(img, "cartoon_expression.png")

# ── ROBLOX (green grass, blue sky, blocky) ────────────────────────

print("Roblox:")

# roblox_scene
img = Image.new("RGB", (W, H), "#5DADE2")
d = ImageDraw.Draw(img)
d.rectangle([0, H*0.55, W, H], fill="#27AE60")
d.ellipse([W - 100, 30, W - 20, 110], fill="#F9E79F")
cx, cy = W//2, H*0.35
d.rectangle([cx - 15, cy - 30, cx + 15, cy], fill="#F1C40F")
d.rectangle([cx - 20, cy, cx + 20, cy + 25], fill="#3498DB")
d.rectangle([cx - 18, cy + 25, cx - 5, cy + 50], fill="#2C3E50")
d.rectangle([cx + 5, cy + 25, cx + 18, cy + 50], fill="#2C3E50")
for bx in [100, 450]:
    d.rectangle([bx - 5, H*0.3, bx + 5, H*0.55], fill="#8B4513")
    d.ellipse([bx - 25, H*0.15, bx + 25, H*0.35], fill="#229954")
for bx in [200, 350, 500]:
    bh = random.randint(60, 120)
    d.rectangle([bx, H*0.55 - bh, bx + 50, H*0.55], fill="#BDC3C7", outline="#95A5A6")
    for wy in range(int(H*0.55 - bh + 10), int(H*0.55 - 10), 20):
        d.rectangle([bx + 10, wy, bx + 20, wy + 10], fill="#AED6F1")
        d.rectangle([bx + 30, wy, bx + 40, wy + 10], fill="#AED6F1")
label(d, "ROBLOX · SUBURBAN SCENE", 20, H - 40, font_sm, "#2C3E50")
save(img, "roblox_scene.png")

# roblox_indoor
img = Image.new("RGB", (W, H), "#F5CBA7")
d = ImageDraw.Draw(img)
d.rectangle([0, H*0.7, W, H], fill="#D4A574")
d.rectangle([0, 0, W, H*0.3], fill="#E8DAEF")
d.rectangle([50, H*0.3, 180, H*0.7], fill="#AED6F1", outline="#85C1E9", width=2)
d.rectangle([350, H*0.1, 550, H*0.6], fill="#D5D8DC", outline="#ABB2B9", width=2)
cx, cy = W//2, H*0.5
d.rectangle([cx - 15, cy - 30, cx + 15, cy], fill="#F1C40F")
d.rectangle([cx - 20, cy, cx + 20, cy + 25], fill="#E74C3C")
d.rectangle([cx - 18, cy + 25, cx - 5, cy + 50], fill="#2C3E50")
d.rectangle([cx + 5, cy + 25, cx + 18, cy + 50], fill="#2C3E50")
label(d, "ROBLOX · INDOOR", 20, H - 40, font_sm, "#8E44AD")
save(img, "roblox_indoor.png")

# ── THUMBNAIL (dark, dramatic) ────────────────────────────────────

print("Thumbnail:")

# thumbnail_example
img = Image.new("RGB", (W, H), "#0A0A0A")
d = ImageDraw.Draw(img)
for i in range(5):
    r = 180 - i * 30
    alpha = 20 + i * 10
    d.ellipse([W//2 - r, H//2 - r, W//2 + r, H//2 + r],
              fill=(alpha, alpha + 10, alpha + 30))
d.ellipse([W//2 - 50, H//2 - 50, W//2 + 50, H//2 + 50], fill="#1A1A3E")
lowpoly_face(d, W//2, H//2, 45, "#1A1A3E")
d.rectangle([20, 20, 300, 70], fill="#E74C3C")
label(d, "¿POR QUÉ...?", 30, 28, font_lg, "white")
d.rectangle([W - 180, H - 70, W - 20, H - 30], fill="#F39C12")
label(d, "THUMBNAIL", W - 170, H - 62, font_md, "#111")
label(d, "THUMBNAIL · DRAMATIC COMPOSITION", 20, H - 25, font_sm, "#F39C12")
save(img, "thumbnail_example.png")

print(f"\nDone: 26 images in {OUT}")
