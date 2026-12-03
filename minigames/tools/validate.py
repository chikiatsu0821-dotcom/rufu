"""生成したデータパック/リソースパックの静的チェック（Minecraft 1.20.1 向け）。

minecraft-data（npm）の 1.20 のブロック/エンティティ/パーティクル/効果音の一覧を使って
・全コマンドの構文（execute の連鎖・セレクター・座標・範囲）
・ブロックID と状態 / エンティティID / パーティクル / 効果音
・JSON テキスト・SNBT の括弧
・function 参照・スコアボード目的・fill の体積
・リソースパック（フォント文字・モデル・テクスチャ・音）の参照
を検査する。

    python3 tools/validate.py [minecraft-data の data/pc ディレクトリ]
"""
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DP = os.path.join(ROOT, "datapack", "rufu_minigames")
RP = os.path.join(ROOT, "resourcepack", "rufu_minigames_rp")
MCD = sys.argv[1] if len(sys.argv) > 1 else "/home/user/mcdata/x/package/minecraft-data/data/pc"

errors = []
warn = []


def err(where, m):
    errors.append(f"{where}: {m}")


# ------------------------------------------------------------------ 公式データ
blocks = {b["name"]: b for b in json.load(open(f"{MCD}/1.20/blocks.json"))}
entities = {e["name"] for e in json.load(open(f"{MCD}/1.20/entities.json"))}
particles = {p["name"] for p in json.load(open(f"{MCD}/1.20/particles.json"))}
sounds = {s["name"] for s in json.load(open(f"{MCD}/1.20.1/sounds.json"))}
effects = {re.sub(r"(?<!^)(?=[A-Z])", "_", e["name"]).lower() for e in json.load(open(f"{MCD}/1.20/effects.json"))}
items = {i["name"] for i in json.load(open(f"{MCD}/1.20/items.json"))}

ROOTS = {"advancement", "attribute", "bossbar", "clear", "clone", "damage", "data", "datapack", "difficulty",
         "effect", "enchant", "execute", "experience", "fill", "fillbiome", "forceload", "function", "gamemode",
         "gamerule", "give", "item", "kill", "list", "locate", "loot", "me", "msg", "particle", "place",
         "playsound", "recipe", "reload", "ride", "say", "schedule", "scoreboard", "setblock", "spawnpoint",
         "spectate", "spreadplayers", "stopsound", "summon", "tag", "team", "teleport", "tell", "tellraw",
         "time", "title", "tp", "trigger", "weather", "worldborder", "xp"}
SEL_KEYS = {"x", "y", "z", "dx", "dy", "dz", "distance", "scores", "tag", "team", "limit", "sort", "level",
            "gamemode", "name", "x_rotation", "y_rotation", "type", "nbt", "advancements", "predicate"}

# ------------------------------------------------------------------ 読み込み
functions = {}
for base, _, files in os.walk(os.path.join(DP, "data")):
    for f in files:
        if f.endswith(".mcfunction"):
            p = os.path.join(base, f)
            rel = os.path.relpath(p, DP).replace(os.sep, "/")
            m = re.match(r"data/([^/]+)/functions/(.+)\.mcfunction$", rel)
            if not m:
                err(rel, "function の場所が 1.20.1 の形式（functions/）ではない")
                continue
            functions[f"{m.group(1)}:{m.group(2)}"] = open(p, encoding="utf-8").read().splitlines()

for tag in ("load", "tick"):
    p = os.path.join(DP, f"data/minecraft/tags/functions/{tag}.json")
    if not os.path.exists(p):
        err(tag, "タグがない")
    else:
        for v in json.load(open(p))["values"]:
            if v not in functions:
                err(tag, f"存在しない関数 {v}")
mcmeta = json.load(open(os.path.join(DP, "pack.mcmeta")))
if mcmeta["pack"]["pack_format"] != 15:
    err("pack.mcmeta", "1.20.1 の pack_format は 15")

declared_obj = set()
for line in functions.get("mini:load", []):
    m = re.match(r"scoreboard objectives add (\S+)", line)
    if m:
        declared_obj.add(m.group(1))

# リソースパック
rp_sounds = set(json.load(open(os.path.join(RP, "assets/mini/sounds.json"))).keys())
font = json.load(open(os.path.join(RP, "assets/mini/font/hud.json")))
glyphs = set()
for pv in font["providers"]:
    for row in pv["chars"]:
        glyphs.update(row)
    ns, path = pv["file"].split(":")
    if not os.path.exists(os.path.join(RP, f"assets/{ns}/textures/{path}")):
        err("font", f"画像がない {pv['file']}")
    if pv["ascent"] > pv["height"]:
        err("font", f"ascent > height {pv['file']}")


# ------------------------------------------------------------------ 字句
def split_top(s):
    """空白で区切る（括弧・引用符の中は区切らない）"""
    out, cur, depth, q = [], "", 0, None
    i = 0
    while i < len(s):
        c = s[i]
        if q:
            cur += c
            if c == "\\" and i + 1 < len(s):
                cur += s[i + 1]
                i += 2
                continue
            if c == q:
                q = None
        elif c in "\"'":
            q = c
            cur += c
        elif c in "[{(":
            depth += 1
            cur += c
        elif c in "]})":
            depth -= 1
            cur += c
        elif c == " " and depth == 0:
            if cur:
                out.append(cur)
            cur = ""
        else:
            cur += c
        i += 1
    if cur:
        out.append(cur)
    if depth != 0 or q:
        raise ValueError("括弧/引用符が閉じていない")
    return out


def check_snbt(s, where):
    depth = []
    q = None
    i = 0
    pairs = {"]": "[", "}": "{", ")": "("}
    while i < len(s):
        c = s[i]
        if q:
            if c == "\\":
                i += 2
                continue
            if c == q:
                q = None
        elif c in "\"'":
            q = c
        elif c in "[{":
            depth.append(c)
        elif c in "]}":
            if not depth or depth.pop() != pairs[c]:
                err(where, f"SNBT 括弧の対応が壊れている: {s[:80]}")
                return
        i += 1
    if depth or q:
        err(where, f"SNBT が閉じていない: {s[:80]}")
    # text:'...' の中身が JSON か
    for m in re.finditer(r"text:'((?:[^'\\]|\\.)*)'", s):
        raw = m.group(1).replace("\\'", "'").replace("\\\\", "\\")
        check_json_text(raw, where)


def check_json_text(raw, where):
    try:
        obj = json.loads(raw)
    except Exception as e:
        err(where, f"JSON テキストが壊れている ({e}): {raw[:80]}")
        return

    def walk(o):
        if isinstance(o, list):
            for x in o:
                walk(x)
        elif isinstance(o, dict):
            if "font" in o and o["font"] == "mini:hud":
                for ch in o.get("text", ""):
                    if ch not in glyphs:
                        err(where, f"フォントにない文字 U+{ord(ch):04X}")
            if "score" in o:
                ob = o["score"].get("objective")
                if ob not in declared_obj:
                    err(where, f"未定義のスコア {ob}")
            if "color" in o:
                c = o["color"]
                if not (re.fullmatch(r"#[0-9A-Fa-f]{6}", c) or c in {
                    "black", "dark_blue", "dark_green", "dark_aqua", "dark_red", "dark_purple", "gold", "gray",
                        "dark_gray", "blue", "green", "aqua", "red", "light_purple", "yellow", "white"}):
                    err(where, f"色が不正 {c}")
            if "clickEvent" in o:
                v = o["clickEvent"]["value"]
                if o["clickEvent"]["action"] == "run_command":
                    check_cmd(v.lstrip("/"), where + " (click)")
            for k in ("extra", "with"):
                if k in o:
                    walk(o[k])
            if "contents" in o.get("hoverEvent", {}):
                walk(o["hoverEvent"]["contents"])
    walk(obj)


def check_selector(s, where):
    if "][" in s or s.count("[") != s.count("]"):
        err(where, f"セレクターの [ ] が不正: {s}")
        return
    m = re.fullmatch(r"@([aeprs])(\[(.*)\])?", s, re.S)
    if not m:
        # プレイヤー名 / #偽プレイヤー
        if not re.fullmatch(r"[#A-Za-z0-9_.\-]+", s):
            err(where, f"ターゲットが不正: {s}")
        return
    if not m.group(3):
        return
    body = m.group(3)
    # トップレベルのカンマで分割
    parts, cur, d = [], "", 0
    for c in body:
        if c in "{[":
            d += 1
        elif c in "}]":
            d -= 1
        if c == "," and d == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += c
    parts.append(cur)
    for p in parts:
        if "=" not in p:
            err(where, f"セレクターの書き方: {s}")
            continue
        k, v = p.split("=", 1)
        if k not in SEL_KEYS:
            err(where, f"セレクターのキー {k}")
        if k == "type" and v.lstrip("!").replace("minecraft:", "") not in entities:
            err(where, f"エンティティ {v}")
        if k == "gamemode" and v.lstrip("!") not in ("survival", "creative", "adventure", "spectator"):
            err(where, f"gamemode {v}")
        if k == "sort" and v not in ("nearest", "furthest", "random", "arbitrary"):
            err(where, f"sort {v}")
        if k == "scores":
            for sm in re.finditer(r"([A-Za-z0-9_.\-+]+)=([-0-9.]+)", v):
                if sm.group(1) not in declared_obj:
                    err(where, f"未定義のスコア {sm.group(1)}")
        if k in ("x", "y", "z", "dx", "dy", "dz") and not re.fullmatch(r"-?\d+(\.\d+)?", v):
            err(where, f"{k}={v}")


def is_coord(t):
    return re.fullmatch(r"[~^]?-?\d*(\.\d+)?", t) is not None and t != ""


def check_block(b, where):
    m = re.fullmatch(r"(?:minecraft:)?([a-z0-9_]+)(\[(.*)\])?", b)
    if not m:
        err(where, f"ブロック表記 {b}")
        return
    name = m.group(1)
    if name not in blocks:
        err(where, f"存在しないブロック {name}")
        return
    if m.group(3):
        st = {s["name"]: s for s in blocks[name].get("states", [])}
        for kv in m.group(3).split(","):
            k, v = kv.split("=")
            if k not in st:
                err(where, f"{name} に状態 {k} はない")
                continue
            s = st[k]
            if s["type"] == "bool":
                ok = v in ("true", "false")
            elif s["type"] == "int":
                ok = v in s.get("values", [])
            else:
                ok = v in s.get("values", [])
            if not ok:
                err(where, f"{name}[{k}={v}] は不正")


def check_sound(sn, where):
    if sn.startswith("mini:"):
        if sn[5:] not in rp_sounds:
            err(where, f"リソースパックにない音 {sn}")
    else:
        if sn.replace("minecraft:", "") not in sounds:
            err(where, f"存在しない音 {sn}")


def need_obj(o, where):
    if o not in declared_obj:
        err(where, f"未定義のスコア {o}")


def check_cmd(cmd, where):
    try:
        t = split_top(cmd)
    except ValueError as e:
        err(where, f"{e}: {cmd[:90]}")
        return
    if not t:
        return
    root = t[0]
    if root not in ROOTS:
        err(where, f"不明なコマンド {root}")
        return
    if root == "execute":
        check_execute(t[1:], where)
        return
    a = t[1:]
    if root == "function":
        if a[0] not in functions:
            err(where, f"存在しない関数 {a[0]}")
    elif root == "schedule":
        if a[0] != "function" or a[1] not in functions or not re.fullmatch(r"\d+[tsd]?", a[2]):
            err(where, f"schedule: {cmd}")
    elif root in ("fill", "setblock"):
        n = 6 if root == "fill" else 3
        if not all(is_coord(x) for x in a[:n]):
            err(where, f"{root} の座標: {cmd[:80]}")
        check_block(a[n], where)
        if root == "fill" and all(re.fullmatch(r"-?\d+", x) for x in a[:6]):
            v = 1
            for i in range(3):
                v *= abs(int(a[i]) - int(a[i + 3])) + 1
            if v > 32768:
                err(where, f"fill が大きすぎる ({v})")
        rest = a[n + 1:]
        if rest and rest[0] not in ("replace", "destroy", "keep", "hollow", "outline"):
            err(where, f"{root} の末尾 {rest}")
        if rest and rest[0] == "replace" and len(rest) > 1:
            check_block(rest[1], where)
    elif root == "summon":
        if a[0].replace("minecraft:", "") not in entities:
            err(where, f"存在しないエンティティ {a[0]}")
        if not all(is_coord(x) for x in a[1:4]):
            err(where, f"summon の座標 {a[1:4]}")
        if len(a) > 4:
            check_snbt(a[4], where)
    elif root in ("tp", "teleport"):
        check_selector(a[0], where)
        if len(a) >= 4:
            if not all(is_coord(x) for x in a[1:4]):
                err(where, f"tp の座標 {a}")
        elif len(a) == 2:
            check_selector(a[1], where)
    elif root == "tellraw":
        check_selector(a[0], where)
        check_json_text(" ".join(a[1:]), where)
    elif root == "title":
        check_selector(a[0], where)
        if a[1] in ("title", "subtitle", "actionbar"):
            check_json_text(" ".join(a[2:]), where)
        elif a[1] == "times":
            if len(a) != 5 or not all(x.isdigit() for x in a[2:5]):
                err(where, f"title times: {cmd}")
        elif a[1] not in ("clear", "reset"):
            err(where, f"title: {a[1]}")
    elif root == "playsound":
        check_sound(a[0], where)
        if a[1] not in ("master", "music", "record", "weather", "block", "hostile", "neutral", "player", "ambient",
                        "voice"):
            err(where, f"playsound のカテゴリ {a[1]}")
        check_selector(a[2], where)
    elif root == "particle":
        pn = a[0].replace("minecraft:", "")
        if pn not in particles:
            err(where, f"存在しないパーティクル {pn}")
        i = 1
        if pn in ("block", "block_marker", "falling_dust"):
            check_block(a[1], where)
            i = 2
        elif pn == "dust":
            i = 5
        coords = a[i:i + 6]
        if not all(is_coord(x) for x in coords):
            err(where, f"particle の数値 {coords}")
        rest = a[i + 6:]
        if len(rest) >= 2:
            try:
                float(rest[0]); int(rest[1])
            except ValueError:
                err(where, f"particle speed/count {rest}")
        if len(rest) >= 3 and rest[2] not in ("force", "normal"):
            err(where, f"particle mode {rest[2]}")
        if len(rest) >= 4:
            check_selector(rest[3], where)
    elif root == "scoreboard":
        if a[0] == "objectives":
            if a[1] == "add":
                if a[3] not in ("dummy", "trigger") and not a[3].startswith("minecraft."):
                    err(where, f"criteria {a[3]}")
                if len(a) > 4:
                    check_json_text(" ".join(a[4:]), where)
            elif a[1] in ("remove",):
                pass
            else:
                err(where, f"scoreboard objectives {a[1]}")
        elif a[0] == "players":
            op = a[1]
            if op in ("set", "add", "remove"):
                check_selector(a[2], where)
                need_obj(a[3], where)
                if not re.fullmatch(r"-?\d+", a[4]):
                    err(where, f"数値 {a[4]}")
            elif op in ("reset",):
                check_selector(a[2], where)
                if len(a) > 3:
                    need_obj(a[3], where)
            elif op == "enable":
                check_selector(a[2], where)
                need_obj(a[3], where)
            elif op == "operation":
                check_selector(a[2], where)
                need_obj(a[3], where)
                if a[4] not in ("=", "+=", "-=", "*=", "/=", "%=", "<", ">", "><"):
                    err(where, f"operation {a[4]}")
                check_selector(a[5], where)
                need_obj(a[6], where)
            elif op == "get":
                check_selector(a[2], where)
                need_obj(a[3], where)
            else:
                err(where, f"scoreboard players {op}")
    elif root == "tag":
        check_selector(a[0], where)
        if a[1] not in ("add", "remove", "list"):
            err(where, f"tag {a[1]}")
    elif root == "kill":
        check_selector(a[0], where)
    elif root == "gamemode":
        if a[0] not in ("survival", "creative", "adventure", "spectator"):
            err(where, f"gamemode {a[0]}")
        check_selector(a[1], where)
    elif root == "effect":
        if a[0] == "give":
            check_selector(a[1], where)
            if a[2].replace("minecraft:", "") not in effects:
                err(where, f"エフェクト {a[2]}")
        elif a[0] != "clear":
            err(where, f"effect {a[0]}")
    elif root == "bossbar":
        sub = a[0]
        if sub == "add":
            check_json_text(" ".join(a[2:]), where)
        elif sub == "set":
            k = a[2]
            if k == "name":
                check_json_text(" ".join(a[3:]), where)
            elif k == "color":
                if a[3] not in ("blue", "green", "pink", "purple", "red", "white", "yellow"):
                    err(where, f"bossbar color {a[3]}")
            elif k in ("max", "value"):
                if not a[3].isdigit():
                    err(where, f"bossbar {k} {a[3]}")
            elif k == "players":
                if len(a) > 3:
                    check_selector(a[3], where)
            elif k not in ("visible", "style"):
                err(where, f"bossbar set {k}")
        elif sub not in ("remove", "get", "list"):
            err(where, f"bossbar {sub}")
    elif root == "data":
        if a[0] in ("merge",):
            if a[1] != "entity":
                err(where, f"data merge {a[1]}")
            check_selector(a[2], where)
            check_snbt(a[3], where)
            if "limit=1" not in a[2] and not a[2].startswith("@s") and not a[2].startswith("@p"):
                err(where, f"data merge は1体だけ: {a[2]}")
        elif a[0] == "modify":
            check_selector(a[2], where)
            if a[4] != "set":
                err(where, f"data modify {a[4]}")
        elif a[0] == "remove":
            check_selector(a[2], where)
        elif a[0] == "get":
            check_selector(a[2], where)
        else:
            err(where, f"data {a[0]}")
    elif root == "forceload":
        if a[0] not in ("add", "remove", "query"):
            err(where, f"forceload {a[0]}")
    elif root == "spreadplayers":
        if not (is_coord(a[0]) and is_coord(a[1])):
            err(where, "spreadplayers center")
        if a[4] == "under":
            check_selector(a[7], where)
            if a[6] not in ("true", "false"):
                err(where, "spreadplayers respectTeams")
        else:
            check_selector(a[5], where)


def check_execute(t, where):
    i = 0
    while i < len(t):
        k = t[i]
        if k in ("as", "at"):
            check_selector(t[i + 1], where)
            i += 2
        elif k == "in":
            if t[i + 1] not in ("minecraft:overworld", "minecraft:the_nether", "minecraft:the_end"):
                err(where, f"execute in {t[i + 1]}")
            i += 2
        elif k == "on":
            if t[i + 1] not in ("attacker", "controller", "leasher", "origin", "owner", "passengers", "target",
                                "vehicle"):
                err(where, f"execute on {t[i + 1]}")
            i += 2
        elif k == "positioned":
            if t[i + 1] == "as":
                check_selector(t[i + 2], where)
                i += 3
            else:
                i += 4
        elif k in ("if", "unless"):
            c = t[i + 1]
            if c == "entity":
                check_selector(t[i + 2], where)
                i += 3
            elif c == "score":
                check_selector(t[i + 2], where)
                need_obj(t[i + 3], where)
                if t[i + 4] == "matches":
                    if not re.fullmatch(r"-?\d*(\.\.)?-?\d*", t[i + 5]) or t[i + 5] in ("", ".."):
                        err(where, f"範囲 {t[i + 5]}")
                    i += 6
                elif t[i + 4] in ("<", "<=", "=", ">=", ">"):
                    check_selector(t[i + 5], where)
                    need_obj(t[i + 6], where)
                    i += 7
                else:
                    err(where, f"if score の比較 {t[i + 4]}")
                    return
            elif c == "data":
                if t[i + 2] != "entity":
                    err(where, "if data は entity のみ想定")
                check_selector(t[i + 3], where)
                i += 5
            elif c == "loaded":
                if not all(is_coord(x) for x in t[i + 2:i + 5]):
                    err(where, "if loaded の座標")
                i += 5
            elif c == "block":
                check_block(t[i + 5], where)
                i += 6
            else:
                err(where, f"if {c}")
                return
        elif k == "store":
            if t[i + 1] not in ("result", "success"):
                err(where, f"store {t[i + 1]}")
            kind = t[i + 2]
            if kind == "score":
                check_selector(t[i + 3], where)
                need_obj(t[i + 4], where)
                i += 5
            elif kind == "bossbar":
                if t[i + 4] not in ("value", "max"):
                    err(where, "store bossbar")
                i += 5
            elif kind == "entity":
                check_selector(t[i + 3], where)
                i += 7
            else:
                err(where, f"store {kind}")
                return
        elif k == "run":
            check_cmd(" ".join(t[i + 1:]), where)
            return
        else:
            err(where, f"execute のサブコマンド {k}")
            return
    # run がない execute（条件だけ）も可


for name, lines in functions.items():
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("/"):
            err(f"{name}:{n}", "先頭の / は関数内では不可")
        check_cmd(s, f"{name}:{n}")

# 呼ばれない関数（警告）
called = set()
for lines in functions.values():
    for l in lines:
        for m in re.finditer(r"function (mini:[\w/]+)", l):
            called.add(m.group(1))
entry = {"mini:load", "mini:tick", "mini:setup", "mini:menu"}
for f in functions:
    if f not in called and f not in entry and not f.startswith("mini:admin/") and not f.startswith("mini:tp/") \
            and not f.startswith("mini:build/part"):
        warn.append(f"呼ばれていない関数 {f}")

# ------------------------------------------------------------------ リソースパック
for base, _, files in os.walk(os.path.join(RP, "assets")):
    for f in files:
        if f.endswith(".json") and "/models/" in base.replace(os.sep, "/"):
            p = os.path.join(base, f)
            m = json.load(open(p))
            for tex in m.get("textures", {}).values():
                if tex.startswith("#"):
                    continue
                ns, path = tex.split(":") if ":" in tex else ("minecraft", tex)
                if ns == "minecraft":
                    continue
                if not os.path.exists(os.path.join(RP, f"assets/{ns}/textures/{path}.png")):
                    err(f, f"テクスチャがない {tex}")
            for ov in m.get("overrides", []):
                ns, path = ov["model"].split(":")
                if not os.path.exists(os.path.join(RP, f"assets/{ns}/models/{path}.json")):
                    err(f, f"モデルがない {ov['model']}")
            for e in m.get("elements", []):
                for v in e["from"] + e["to"]:
                    if not -16 <= v <= 32:
                        err(f, f"要素が範囲外 {v}")
                for face in e["faces"].values():
                    if face["texture"][1:] not in m["textures"]:
                        err(f, f"未定義テクスチャ変数 {face['texture']}")
for name in rp_sounds:
    if not os.path.exists(os.path.join(RP, f"assets/mini/sounds/{name}.ogg")):
        err("sounds.json", f"ogg がない {name}")
if json.load(open(os.path.join(RP, "pack.mcmeta")))["pack"]["pack_format"] != 15:
    err("rp pack.mcmeta", "1.20.1 の pack_format は 15")

# CustomModelData がモデルに登録されているか
paper = json.load(open(os.path.join(RP, "assets/minecraft/models/item/paper.json")))
cmds = {o["predicate"]["custom_model_data"] for o in paper["overrides"]}
for name, lines in functions.items():
    for l in lines:
        for m in re.finditer(r"CustomModelData:(\d+)", l):
            if int(m.group(1)) not in cmds:
                err(name, f"CustomModelData {m.group(1)} がリソースパックにない")

total = sum(len(v) for v in functions.values())
print(f"関数 {len(functions)} / コマンド {total} 行を検査")
for w in warn:
    print("警告:", w)
for e in errors[:80]:
    print("エラー:", e)
print(f"エラー {len(errors)} 件")
sys.exit(1 if errors else 0)
