"""リソースパック生成：HUD 用の大きな文字（フォント画像）、だるま鬼の3Dモデル、効果音。"""
import io
import math
import os
import random
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from mc import COLORS, Pack

F_LATIN = "/usr/share/fonts/opentype/inter/InterDisplay-BlackItalic.otf"
F_LATIN_UP = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
F_JP = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"

# ---------------------------------------------------------------- HUD グリフ
# 文字コード（データパック側でも同じものを使う）
G = {
    "3": "", "2": "", "1": "", "GO": "",
    "CLEAR": "", "FAILED": "", "OUT": "", "TIMEUP": "",
    "TILE": "", "EYE": "", "SAFE": "",
}


def png(img):
    b = io.BytesIO()
    img.save(b, "PNG", optimize=True)
    return b.getvalue()


def styled_text(text, font_path, size, top, bottom, outline=(20, 20, 28), stroke=None, pad=24,
                jp_bold=0):
    """グラデーション＋太い縁取り＋影の文字画像（透過PNG）"""
    font = ImageFont.truetype(font_path, size)
    stroke = stroke if stroke is not None else max(4, size // 9)
    tmp = Image.new("L", (10, 10))
    bbox = ImageDraw.Draw(tmp).textbbox((0, 0), text, font=font, stroke_width=stroke + jp_bold)
    w = bbox[2] - bbox[0] + pad * 2
    h = bbox[3] - bbox[1] + pad * 2
    ox, oy = pad - bbox[0], pad - bbox[1]

    # 文字マスク（jp_bold>0 は細いフォントを太らせる）
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).text((ox, oy), text, font=font, fill=255, stroke_width=jp_bold, stroke_fill=255)
    # 縁取りマスク
    omask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(omask).text((ox, oy), text, font=font, fill=255, stroke_width=stroke + jp_bold,
                               stroke_fill=255)

    # グラデーション
    grad = Image.new("RGBA", (w, h))
    gd = ImageDraw.Draw(grad)
    for y in range(h):
        t = min(1, max(0, (y - pad) / max(1, h - 2 * pad)))
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        gd.line([(0, y), (w, y)], fill=c + (255,))
    # ハイライト（上半分を少し明るく）
    hl = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    hd = ImageDraw.Draw(hl)
    hd.rectangle([0, 0, w, int(pad + (h - 2 * pad) * 0.42)], fill=(255, 255, 255, 55))

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # 影
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 150), (0, 0), omask)
    shadow = shadow.filter(ImageFilter.GaussianBlur(3))
    out.alpha_composite(shadow, (5, 7))
    # 縁
    edge = Image.new("RGBA", (w, h), outline + (255,))
    out.paste(edge, (0, 0), omask)
    # 本体
    body = grad.copy()
    body.alpha_composite(hl)
    out.paste(body, (0, 0), mask)
    return out.crop(out.getbbox())


def tile_glyph():
    """色を乗せるための白い四角（テキスト色で着色される）"""
    s = 128
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([6, 6, s - 6, s - 6], radius=18, fill=(255, 255, 255, 255))
    # 立体感（白で塗るので着色後も残る範囲で明暗をつける）
    d.rounded_rectangle([6, 6, s - 6, s - 6], radius=18, outline=(200, 200, 200, 255), width=8)
    d.rounded_rectangle([20, 18, s - 20, 44], radius=10, fill=(255, 255, 255, 255))
    return img


def eye_glyph():
    s = 128
    img = Image.new("RGBA", (s, s + 0), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([4, 30, s - 4, s - 30], fill=(20, 20, 24, 255))
    d.ellipse([12, 38, s - 12, s - 38], fill=(255, 255, 255, 255))
    d.ellipse([40, 40, s - 40, s - 40], fill=(220, 30, 30, 255))
    d.ellipse([54, 54, s - 54, s - 54], fill=(20, 0, 0, 255))
    return img


def build_font(rp: Pack):
    providers = []

    def add(key, img, height, ascent, name):
        rp.add(f"assets/mini/textures/font/{name}.png", png(img))
        providers.append({"type": "bitmap", "file": f"mini:font/{name}.png",
                          "height": height, "ascent": ascent, "chars": [G[key]]})

    gold = ((255, 245, 160), (255, 160, 20))
    for d in "321":
        add(d, styled_text(d, F_LATIN, 220, (255, 255, 255), (120, 200, 255)), 26, 22, f"count_{d}")
    add("GO", styled_text("GO!", F_LATIN, 200, (200, 255, 140), (40, 190, 60)), 24, 21, "go")
    add("CLEAR", styled_text("CLEAR!", F_LATIN, 180, *gold), 22, 19, "clear")
    add("FAILED", styled_text("FAILED", F_LATIN, 180, (255, 150, 140), (190, 20, 30)), 22, 19, "failed")
    add("TIMEUP", styled_text("TIME UP", F_LATIN, 170, (255, 200, 150), (200, 60, 20)), 20, 17, "timeup")
    add("OUT", styled_text("アウト！", F_JP, 170, (255, 150, 140), (190, 20, 30), jp_bold=5), 24, 20, "out")
    add("SAFE", styled_text("セーフ！", F_JP, 170, (180, 255, 200), (30, 170, 80), jp_bold=5), 22, 19, "safe")
    add("TILE", tile_glyph(), 22, 19, "tile")
    add("EYE", eye_glyph(), 14, 12, "eye")
    rp.add_json("assets/mini/font/hud.json", {"providers": providers})


# ---------------------------------------------------------------- だるま鬼

def tex_plain(color, noise=10, seed=1):
    r = random.Random(seed)
    img = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(16):
            k = r.randint(-noise, noise) - (y // 4)
            img.putpixel((x, y), tuple(max(0, min(255, c + k)) for c in color) + (255,))
    return img


RED = (196, 30, 36)
GOLD = (236, 184, 40)
INK = (22, 18, 18)


def tex_face(watch=False):
    """顔パネル（幅8 x 高さ6.5 → 256 x 208 を 256 四方に配置）"""
    W, H = 1024, 832      # 4倍で描いて縮小
    img = Image.new("RGBA", (1024, 1024), RED + (255,))
    d = ImageDraw.Draw(img)
    # 金の縁と白い顔
    d.rounded_rectangle([0, 0, W - 1, H - 1], radius=180, fill=GOLD + (255,))
    d.rounded_rectangle([34, 34, W - 35, H - 35], radius=150, fill=(250, 244, 230, 255))
    # 頬
    cheek = (255, 150, 160, 255) if not watch else (255, 110, 110, 255)
    d.ellipse([120, 470, 300, 600], fill=cheek)
    d.ellipse([W - 300, 470, W - 120, 600], fill=cheek)
    # 眉（鶴の形をイメージした太い曲線）
    if not watch:
        for sx in (1, -1):
            cx = W // 2 - sx * 250
            pts = [(cx - sx * 190, 250), (cx - sx * 60, 150), (cx + sx * 160, 180), (cx + sx * 190, 230),
                   (cx + sx * 40, 215), (cx - sx * 120, 250)]
            d.polygon(pts, fill=INK + (255,))
    else:
        for sx in (1, -1):
            cx = W // 2 - sx * 250
            pts = [(cx - sx * 200, 140), (cx + sx * 190, 250), (cx + sx * 170, 300), (cx - sx * 210, 210)]
            d.polygon(pts, fill=INK + (255,))
    # 目
    for sx in (1, -1):
        cx = W // 2 - sx * 230
        cy = 390
        d.ellipse([cx - 150, cy - 125, cx + 150, cy + 125], fill=INK + (255,))
        d.ellipse([cx - 125, cy - 102, cx + 125, cy + 102], fill=(255, 255, 255, 255))
        if watch:
            d.ellipse([cx - 95, cy - 95, cx + 95, cy + 95], fill=(255, 40, 30, 255))
            d.ellipse([cx - 50, cy - 50, cx + 50, cy + 50], fill=(255, 220, 60, 255))
            d.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], fill=(40, 0, 0, 255))
        else:
            d.ellipse([cx - 80, cy - 80, cx + 80, cy + 80], fill=INK + (255,))
            d.ellipse([cx - 40, cy - 60, cx - 5, cy - 25], fill=(255, 255, 255, 255))
    # 鼻
    d.ellipse([W // 2 - 40, 470, W // 2 + 40, 540], fill=(150, 30, 30, 255))
    # ひげ（口）
    if not watch:
        # 渦巻きの口ひげ（太い筆の曲線）
        import math as _m
        for sx in (1, -1):
            pts = []
            for k in range(60):
                t = k / 59
                ang = _m.pi * 0.15 + t * _m.pi * 1.55
                r = 150 * (1 - t * 0.72)
                cx = W // 2 + sx * 170
                pts.append((cx - sx * r * _m.cos(ang), 600 + r * _m.sin(ang) * 0.6 - 30 * t))
            for k in range(len(pts) - 1):
                wdt = int(48 * (1 - k / len(pts)) + 12)
                d.line([pts[k], pts[k + 1]], fill=INK + (255,), width=wdt)
                d.ellipse([pts[k][0] - wdt / 2, pts[k][1] - wdt / 2, pts[k][0] + wdt / 2, pts[k][1] + wdt / 2],
                          fill=INK + (255,))
        # あごひげ
        for i in range(-2, 3):
            x0 = W // 2 + i * 46
            d.line([(x0, 700), (x0 + i * 14, 790)], fill=INK + (255,), width=22)
    else:
        # 大きく開いた口
        d.chord([W // 2 - 190, 560, W // 2 + 190, 790], 0, 180, fill=(110, 0, 0, 255), outline=INK + (255,),
                width=20)
        for i in range(-3, 4):
            x = W // 2 + i * 48
            d.polygon([(x - 18, 578), (x + 18, 578), (x, 630)], fill=(255, 255, 255, 255))
    return img.resize((256, 256), Image.LANCZOS)


def tex_kanji(ch, h_ratio, ring=True):
    """胴の正面/背面（幅9 x 高さ7）：赤地に金の漢字"""
    S = 1024
    H = int(S * h_ratio)
    img = Image.new("RGBA", (S, S), RED + (255,))
    d = ImageDraw.Draw(img)
    # 縁の金ライン
    d.rectangle([0, 0, S - 1, 26], fill=GOLD + (255,))
    d.rectangle([0, H - 27, S - 1, H - 1], fill=GOLD + (255,))
    font = ImageFont.truetype(F_JP, int(H * 0.62))
    if ch == "福":
        cy = int(H * 0.73)     # 顔パネルの下（お腹）に描く
        size = int(H * 0.40)
        font = ImageFont.truetype(F_JP, size)
    else:
        cy = int(H * 0.52)
    cx = S // 2
    if ring:
        r = int(font.size * 0.66)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=GOLD + (255,), width=max(10, r // 10))
    d.text((cx, cy), ch, font=font, fill=GOLD + (255,), anchor="mm", stroke_width=max(6, font.size // 25),
           stroke_fill=GOLD + (255,))
    # 金の模様（波）
    for i in range(0, S, 128):
        d.arc([i - 40, H - 120, i + 88, H - 30], 180, 360, fill=GOLD + (255,), width=14)
    return img.resize((256, 256), Image.LANCZOS)


def daruma_model(face_tex):
    layers = [  # (y0, y1, r)
        (0, 1, 5.0), (1, 3, 6.5), (3, 10, 7.5), (10, 12.5, 7.0), (12.5, 14.5, 6.0), (14.5, 15.5, 4.5),
        (15.5, 16, 3.0)]
    els = []
    for (y0, y1, r) in layers:
        k = 0.62
        main = (y0, y1) == (3, 10)
        for kind in ("A", "B"):
            if kind == "A":
                fr = [8 - r, y0, 8 - r * k]
                to = [8 + r, y1, 8 + r * k]
            else:
                fr = [8 - r * k, y0, 8 - r]
                to = [8 + r * k, y1, 8 + r]
            faces = {f: {"texture": "#red", "uv": [0, 0, 16, 16]} for f in
                     ("north", "south", "east", "west", "up", "down")}
            if main and kind == "B":
                ar = 16 * (y1 - y0) / (2 * r * k)
                faces["south"] = {"texture": "#belly", "uv": [0, 0, 16, round(ar, 3)]}
                faces["north"] = {"texture": "#back", "uv": [0, 0, 16, round(ar, 3)]}
            els.append({"from": [round(v, 3) for v in fr], "to": [round(v, 3) for v in to], "faces": faces})
    # 金の帯（頭と胴の境目）
    els.append({"from": [8 - 4.8, 12.3, 8 - 7.05], "to": [8 + 4.8, 12.6, 8 + 7.05],
                "faces": {f: {"texture": "#gold", "uv": [0, 0, 16, 16]} for f in
                          ("north", "south", "east", "west", "up", "down")}})
    # 顔パネル（南面＝鬼の正面。item_display は描画時に180度回るので、北＝プレイヤー側を向く）
    els.append({"from": [4, 7, 14.6], "to": [12, 13.5, 15.9],
                "faces": {"south": {"texture": "#face", "uv": [0, 0, 16, 13]},
                          "east": {"texture": "#gold", "uv": [0, 0, 16, 16]},
                          "west": {"texture": "#gold", "uv": [0, 0, 16, 16]},
                          "up": {"texture": "#gold", "uv": [0, 0, 16, 16]},
                          "down": {"texture": "#gold", "uv": [0, 0, 16, 16]}}})
    return {
        "textures": {"particle": "mini:item/daruma_red", "red": "mini:item/daruma_red",
                     "gold": "mini:item/daruma_gold", "belly": "mini:item/daruma_belly",
                     "back": "mini:item/daruma_back", "face": face_tex},
        "elements": els,
        "display": {"gui": {"rotation": [20, 200, 0], "scale": [0.6, 0.6, 0.6]},
                    "ground": {"scale": [0.4, 0.4, 0.4]},
                    "fixed": {"rotation": [0, 180, 0]}},
    }


def build_daruma(rp: Pack):
    rp.add("assets/mini/textures/item/daruma_red.png", png(tex_plain(RED, 8, 3)))
    rp.add("assets/mini/textures/item/daruma_gold.png", png(tex_plain(GOLD, 10, 5)))
    rp.add("assets/mini/textures/item/daruma_face.png", png(tex_face(False)))
    rp.add("assets/mini/textures/item/daruma_face_watch.png", png(tex_face(True)))
    ar = 7 / 9.3
    rp.add("assets/mini/textures/item/daruma_belly.png", png(tex_kanji("福", ar)))
    rp.add("assets/mini/textures/item/daruma_back.png", png(tex_kanji("鬼", ar)))
    rp.add_json("assets/mini/models/item/daruma.json", daruma_model("mini:item/daruma_face"))
    rp.add_json("assets/mini/models/item/daruma_watch.json", daruma_model("mini:item/daruma_face_watch"))
    # paper の CustomModelData で差し替え（7101 = 通常、7102 = 見ている）
    rp.add_json("assets/minecraft/models/item/paper.json", {
        "parent": "minecraft:item/generated",
        "textures": {"layer0": "minecraft:item/paper"},
        "overrides": [
            {"predicate": {"custom_model_data": 7101}, "model": "mini:item/daruma"},
            {"predicate": {"custom_model_data": 7102}, "model": "mini:item/daruma_watch"},
        ]})


# ---------------------------------------------------------------- 効果音（ffmpeg で合成）

SOUNDS = {
    # 名前: (ffmpeg aevalsrc 式, 秒数, 追加フィルタ)
    "don": ("0.95*sin(2*PI*(58+70*exp(-t*28))*t)*exp(-t*7)+0.35*sin(2*PI*(116+60*exp(-t*30))*t)*exp(-t*12)"
            "+0.25*(random(0)*2-1)*exp(-t*45)", 0.7, "lowpass=f=1800"),
    "don_big": ("1.0*sin(2*PI*(50+80*exp(-t*20))*t)*exp(-t*4)+0.4*sin(2*PI*(100+60*exp(-t*25))*t)*exp(-t*8)"
                "+0.3*(random(0)*2-1)*exp(-t*30)", 1.2, "lowpass=f=1500"),
    "ka": ("0.8*sin(2*PI*1650*t)*exp(-t*55)+0.5*sin(2*PI*2470*t)*exp(-t*70)+0.3*(random(0)*2-1)*exp(-t*90)",
           0.25, "highpass=f=500"),
    "turn": ("(random(0)*2-1)*sin(PI*t/0.45)*sin(PI*t/0.45)*0.9", 0.45, "bandpass=f=900:width_type=q:w=0.7"),
    "caught": ("0.5*sin(2*PI*174*t)*exp(-t*1.6)+0.35*sin(2*PI*262*t)*exp(-t*2.2)+0.3*sin(2*PI*348*t)*exp(-t*2.8)"
               "+0.22*sin(2*PI*497*t)*exp(-t*3.5)+0.15*sin(2*PI*703*t)*exp(-t*5)+0.4*(random(0)*2-1)*exp(-t*25)",
               2.6, "lowpass=f=4000"),
    "tick": ("0.7*sin(2*PI*1320*t)*exp(-t*60)+0.3*sin(2*PI*2640*t)*exp(-t*80)", 0.15, "anull"),
    "drop": ("0.9*sin(2*PI*(45+40*exp(-t*6))*t)*exp(-t*2.5)+0.5*(random(0)*2-1)*exp(-t*4)", 1.4,
             "lowpass=f=700"),
    "reveal": ("0.4*sin(2*PI*523*t)*exp(-t*5)+0.4*sin(2*PI*784*t)*exp(-t*5)*gt(t,0.08)"
               "+0.4*sin(2*PI*1047*t)*exp(-t*4)*gt(t,0.16)", 0.9, "anull"),
}


def synth(expr, dur, flt):
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "o.ogg")
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
               f"aevalsrc='{expr}':s=44100:d={dur}", "-af", f"{flt},afade=t=out:st={dur * 0.8}:d={dur * 0.2},"
                                                         f"alimiter=limit=0.95",
               "-ac", "1", "-c:a", "libvorbis", "-q:a", "5", out]
        subprocess.run(cmd, check=True)
        return open(out, "rb").read()


def build_sounds(rp: Pack):
    sj = {}
    for name, (expr, dur, flt) in SOUNDS.items():
        rp.add(f"assets/mini/sounds/{name}.ogg", synth(expr, dur, flt))
        sj[name] = {"sounds": [{"name": f"mini:{name}"}]}
    rp.add_json("assets/mini/sounds.json", sj)


# ---------------------------------------------------------------- パック情報

def pack_icon(title_txt):
    img = Image.new("RGBA", (128, 128), (30, 24, 40, 255))
    d = ImageDraw.Draw(img)
    for i, (cid, _, hexc) in enumerate(COLORS):
        c = tuple(int(hexc[k:k + 2], 16) for k in (1, 3, 5))
        x, y = (i % 4) * 32, (i // 4) * 32
        d.rectangle([x + 2, y + 2, x + 29, y + 29], fill=c + (255,))
    d.ellipse([22, 18, 106, 110], fill=RED + (255,), outline=GOLD + (255,), width=5)
    d.rounded_rectangle([40, 38, 88, 76], radius=12, fill=(250, 244, 230, 255))
    d.ellipse([47, 48, 61, 62], fill=INK + (255,))
    d.ellipse([67, 48, 81, 62], fill=INK + (255,))
    f = ImageFont.truetype(F_JP, 18)
    d.text((64, 93), title_txt, font=f, fill=GOLD + (255,), anchor="mm")
    return img


def build_rp():
    rp = Pack()
    rp.add_json("pack.mcmeta", {"pack": {"pack_format": 15, "description": [
        {"text": "るふのミニゲーム ", "color": "gold", "bold": True},
        {"text": "リソースパック / 1.20.1", "color": "gray"}]}})
    rp.add("pack.png", png(pack_icon("RP")))
    build_font(rp)
    build_daruma(rp)
    build_sounds(rp)
    return rp
