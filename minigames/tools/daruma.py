"""② だるまさんがころんだ（和風の大広間）"""
from common import Room, interaction, msg, snd, text_display
from mc import OBJ, Datapack, Vox, clear_cmds, chunks, jtext, title, actionbar, tellraw
from hud import S, T

O = OBJ
ROOM = Room("dr", "だるまさんがころんだ", (20000, 200, 20000), (26, 22, 80), (13.5, 1, 5.5), 0)
A = ROOM.A

# ---- 難易度（ここを変えると調整できる）
TIME_LIMIT = 45 * 20                 # 制限時間（tick）
CHANT_T = [10, 13, 16, 20, 24, 28, 34, 40, 48, 60]   # 「だるまさんがころんだ」を言い切る時間（0.5〜3秒）
STOPS = [10] * 8 + [5, 6, 7, 8]      # 10=最後まで言う / 5〜8=途中でいきなり振り向く
FEINTS = [0] * 6 + [3, 4, 5, 6]      # 0=なし / n=n文字目で振り向くフリ
WATCH = [30, 34, 40, 46, 52, 58, 64, 72]   # 見ている時間（1.5〜3.6秒）
TURN_T = 7                            # 振り向き（判定開始までの猶予）
POS_TH = 60                           # 位置のゆるさ（1/1000ブロック）
ROT_TH = 300                          # 視点のゆるさ（1/100度）

SYL = list("だるまさんがころんだ")
IN = "@a[tag=mini.in_dr]"
ALIVE = "@a[tag=mini.dr.alive]"
PLAYERS = "@a[tag=mini.dr.p]"         # 参加者（アウトも含む）


ONI_ALL = "@e[type=block_display,tag=mini.dr.oni]"
ONI_POS = (13.5, 2, 72.5)          # 鬼の足もと（ここを中心に回る）


def _q(axis, deg):
    import math
    r = math.radians(deg) / 2
    v = [0.0, 0.0, 0.0]
    v["xyz".index(axis)] = math.sin(r)
    return v + [math.cos(r)]


def _rotz(p, deg):
    import math
    a = math.radians(deg)
    return (p[0] * math.cos(a) - p[1] * math.sin(a), p[0] * math.sin(a) + p[1] * math.cos(a), p[2])


def _f(v):
    return f"{v:.4f}".rstrip("0").rstrip(".") + "f" if v else "0f"


def part_tf(x0, y0, z0, x1, y1, z1, rz=0.0):
    """直方体（鬼の足もと基準・ブロック単位）。rz は正面から見た傾き（度、中心まわり）"""
    sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
    c = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    h = _rotz((sx / 2, sy / 2, sz / 2), rz)
    t = (c[0] - h[0], c[1] - h[1], c[2] - h[2])
    q = _q("z", rz)
    return (f"transformation:{{left_rotation:[{','.join(_f(v) for v in q)}],right_rotation:[0f,0f,0f,1f],"
            f"translation:[{_f(t[0])},{_f(t[1])},{_f(t[2])}],scale:[{_f(sx)},{_f(sy)},{_f(sz)}]}}")


def oni_parts():
    """マイクラのブロックだけで組んだ だるま鬼（顔は -Z 側。向き0で参加者の方を向く）"""
    P = []   # (block, box, tags, rz)

    def add(block, box, tags=(), rz=0.0):
        P.append((block, box, tags, rz))

    layers = [(0, 0.4, 1.9), (0.4, 1.1, 2.45), (1.1, 3.75, 2.8), (3.75, 4.7, 2.6), (4.7, 5.45, 2.25),
              (5.45, 5.8, 1.7), (5.8, 6.0, 1.1)]
    for (y0, y1, r) in layers:
        k = r * 0.62
        add("red_concrete", (-r, y0, -k, r, y1, k))
        add("red_concrete", (-k, y0, -r, k, y1, r))
    # 金の帯
    add("gold_block", (-2.82, 3.62, -1.75, 2.82, 3.74, 1.75))
    add("gold_block", (-1.75, 3.62, -2.82, 1.75, 3.74, 2.82))
    # 背中の金の模様
    add("gold_block", (-0.9, 1.6, 2.78, 0.9, 1.75, 2.84))
    add("gold_block", (-0.6, 2.1, 2.78, 0.6, 2.25, 2.84))
    # 顔（金ぶち＋白）
    add("gold_block", (-1.6, 2.55, -2.88, 1.6, 5.15, -2.6))
    add("white_concrete", (-1.45, 2.7, -2.92, 1.45, 5.0, -2.6))
    for sx in (-1, 1):
        cx = 0.68 * sx
        add("black_concrete", (cx - 0.42, 3.69, -2.95, cx + 0.42, 4.41, -2.9))
        add("white_concrete", (cx - 0.32, 3.78, -2.97, cx + 0.32, 4.32, -2.93))
        add("black_concrete", (cx - 0.16, 3.89, -2.99, cx + 0.16, 4.21, -2.95), ("mini.dr.pupil",))
        add("black_concrete", (cx - 0.45, 4.64, -2.97, cx + 0.45, 4.8, -2.93),
            ("mini.dr.brow", "mini.dr.brow" + ("L" if sx < 0 else "R")), -10 * sx)
        add("black_concrete", (sx * 0.42 - 0.36, 3.24, -2.97, sx * 0.42 + 0.36, 3.37, -2.93), (), 20 * sx)
    add("red_concrete", (-0.12, 3.5, -2.98, 0.12, 3.72, -2.92))       # 鼻
    for bx in (-0.22, 0, 0.22):                                          # あごひげ
        add("black_concrete", (bx - 0.04, 2.8, -2.96, bx + 0.04, 3.1, -2.93))
    return P


BROW_BOX = {"L": (-0.68 - 0.45, 4.64, -2.97, -0.68 + 0.45, 4.8, -2.93),
            "R": (0.68 - 0.45, 4.64, -2.97, 0.68 + 0.45, 4.8, -2.93)}


def oni(yaw, steps=1, pitch=0, pstep=8):
    """鬼の向きを yaw（0=参加者の方 / 180=後ろ向き）へ steps tick かけて回す"""
    step = max(1, -(-180 // max(1, steps))) if steps > 1 else 360
    if steps > 1 and yaw not in (0, 180):
        step = max(1, -(-70 // steps))
    return [f"scoreboard players set #dr.ty {O} {yaw}", f"scoreboard players set #dr.ys {O} {step}",
            f"scoreboard players set #dr.tp {O} {pitch}", f"scoreboard players set #dr.ps {O} {pstep}"]


def eyes(angry):
    pupil = "redstone_block" if angry else "black_concrete"
    out = [f'execute as @e[type=block_display,tag=mini.dr.pupil] run data merge entity @s '
           f'{{block_state:{{Name:"minecraft:{pupil}"}},brightness:{{sky:15,block:{15 if angry else 0}}}}}']
    for side, sx in (("L", -1), ("R", 1)):
        rz = 25 * sx if angry else -10 * sx
        out.append(f"execute as @e[type=block_display,tag=mini.dr.brow{side}] run data merge entity @s "
                   f"{{start_interpolation:0,interpolation_duration:3,{part_tf(*BROW_BOX[side], rz=rz)}}}")
    out.append(f"execute as {ONI_ALL} run data merge entity @s {{Glowing:{'1b' if angry else '0b'}}}")
    if not angry:
        out.append(f"execute as @e[type=block_display,tag=mini.dr.pupil] run data remove entity @s brightness")
    return out


# ======================================================================== 建築
def build_vox():
    v = Vox()
    X1, X2, Z1, Z2, H = 0, 26, 0, 80, 20
    # 床
    for x in range(X1, X2 + 1):
        for z in range(Z1, Z2 + 1):
            if z <= 13:
                blk = "dark_oak_planks" if (x + z) % 2 else "spruce_planks"
            elif z <= 62:
                if 10 <= x <= 16:
                    blk = "stone_bricks" if x in (10, 16) or z % 5 == 0 else "polished_andesite"
                else:
                    blk = "calcite"
            else:
                blk = "dark_oak_planks"
            v.set(x, 0, z, blk)
    # 天井
    v.box(X1, H, Z1, X2, H, Z2, "dark_oak_planks")
    for z in range(3, Z2, 6):
        v.box(1, H - 1, z, X2 - 1, H - 1, z, "stripped_dark_oak_log[axis=x]")
        for x in (5, 21):
            v.set(x, H - 2, z, "chain[axis=y]")
            v.set(x, H - 3, z, "lantern[hanging=true]")

    # 壁（障子の格子）
    def wall(px, pz, along_z):
        k = pz if along_z else px
        for y in range(0, H):
            if y == 0:
                b = "dark_oak_planks"
            elif k % 6 == 0:
                b = "dark_oak_log[axis=y]"
            elif y == 1 or y >= 15:
                b = "dark_oak_planks"
            elif y in (5, 9, 13, 14):
                b = "stripped_spruce_log[axis=z]" if along_z else "stripped_spruce_log[axis=x]"
            elif k % 3 == 0:
                b = "stripped_spruce_log[axis=y]"
            else:
                b = "white_concrete"
            v.set(px, y, pz, b)

    for z in range(Z1, Z2 + 1):
        wall(X1, z, True)
        wall(X2, z, True)
    for x in range(X1 + 1, X2):
        wall(x, 0, False)
        wall(x, Z2, False)

    # スタートライン（紅白のしめ縄）
    for x in range(1, 26):
        v.set(x, 1, 14, "red_carpet" if x % 2 else "white_carpet")
    # ロビーの赤じゅうたん
    v.box(11, 1, 2, 15, 1, 12, "red_carpet")

    # 鳥居
    for tz in (26, 40, 54):
        for px in (8, 18):
            v.set(px, 1, tz, "polished_blackstone")
            v.box(px, 2, tz, px, 10, tz, "red_concrete")
        v.box(7, 8, tz, 19, 8, tz, "red_concrete")
        v.box(6, 10, tz, 20, 10, tz, "red_concrete")
        v.box(5, 11, tz, 21, 11, tz, "black_concrete")
        v.set(4, 11, tz, "blackstone_slab[type=bottom]")
        v.set(22, 11, tz, "blackstone_slab[type=bottom]")
        v.set(13, 9, tz, "black_concrete")

    # 桜の木と苔
    for tz in (20, 33, 47, 59):
        for tx in (4, 22):
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    if abs(dx) + abs(dz) <= 3:
                        v.set(tx + dx, 0, tz + dz, "moss_block")
                        if (dx, dz) != (0, 0) and (dx * 7 + dz * 3 + tz) % 3 == 0:
                            v.set(tx + dx, 1, tz + dz, "pink_petals[facing=north,flower_amount=4]")
            v.box(tx, 1, tz, tx, 5, tz, "cherry_log[axis=y]")
            for dx in range(-3, 4):
                for dy in range(4, 9):
                    for dz in range(-3, 4):
                        d = dx * dx + (dy - 6) ** 2 * 1.6 + dz * dz
                        x = tx + dx
                        if d <= 9.5 and 1 <= x <= 25 and (dx, dz) != (0, 0) or (dx, dz) == (0, 0) and dy >= 6 and d <= 9:
                            if 1 <= x <= 25:
                                v.set(x, dy, tz + dz, "cherry_leaves[persistent=true]")

    # 灯籠（参道の両わき）
    for lz in (18, 31, 36, 45, 50):
        for lx in (7, 19):
            v.set(lx, 1, lz, "polished_andesite")
            v.set(lx, 2, lz, "andesite_wall")
            v.set(lx, 3, lz, "lantern[hanging=false]")
            v.set(lx, 4, lz, "stone_brick_slab[type=bottom]")

    # 舞台（z 63 が階段、64〜79 が高さ1の台）
    for x in range(1, 26):
        v.set(x, 1, 63, "dark_oak_stairs[facing=south,half=bottom]")
        for z in range(64, 80):
            v.set(x, 1, z, "dark_oak_planks" if (x + z) % 2 else "spruce_planks")
    v.box(11, 2, 70, 15, 2, 74, "purple_carpet")      # 鬼の座布団
    # 金屏風と日の丸
    for x in range(3, 24):
        for y in range(2, 15):
            if y in (2, 14) or x in (3, 23) or (x - 3) % 4 == 0:
                b = "black_concrete"
            else:
                b = "gold_block" if (x + y) % 5 else "yellow_concrete"
            if (x - 13) ** 2 + (y - 9) ** 2 <= 13 and not (y in (2, 14) or x in (3, 23)):
                b = "red_concrete"
            v.set(x, y, 77, b)
    # 提灯
    for px in (5, 21):
        for pz in (67, 74):
            v.set(px, 2, pz, "dark_oak_fence")
            v.set(px, 3, pz, "black_concrete")
            v.box(px, 4, pz, px, 6, pz, "red_wool")
            v.set(px, 7, pz, "black_concrete")
            v.set(px, 8, pz, "lantern[hanging=false]")

    # 見えない照明
    for x in range(3, 25, 5):
        for z in range(3, 78, 5):
            for y in (7, 14):
                v.set_if_empty(x, y, z, "light[level=15]")
    return v


def build_parts():
    ox, oy, oz = ROOM.o
    clear = clear_cmds(ox, oy, oz, ox + 26, oy + 22, oz + 80)
    fills = build_vox().to_fills(ox, oy, oz)
    parts = [("だるま: 整地", ["kill @e[tag=mini.dr]"] + clear)]
    for i, c in enumerate(chunks(fills, 250)):
        parts.append((f"だるま: 建築{i}", c))
    parts.append(("だるま: 仕掛け", ["function mini:dr/spawn"]))
    return parts


def oni_summon():
    out = []
    for block, box, tags, rz in oni_parts():
        t = ",".join(f'"{x}"' for x in ("mini", "mini.dr", "mini.dr.oni", *tags))
        out.append(f'summon block_display {A(*ONI_POS)} {{Tags:[{t}],block_state:{{Name:"minecraft:{block}"}},'
                   f'Rotation:[180f,0f],view_range:3f,{part_tf(*box, rz=rz)}}}')
    return out


# ======================================================================== ゲーム
def build(dp: Datapack):
    # ---------------------------------------------------- 仕掛けの召喚
    rules = ["", {"text": "だるまさんがころんだ\n\n", "color": "gold", "bold": True},
             {"text": "鬼が後ろを向いている間だけ動ける\n", "color": "white"},
             {"text": "見られたらアウト（視点もNG）\n", "color": "red"},
             {"text": f"{TIME_LIMIT // 20}秒以内に鬼をクリック", "color": "yellow", "bold": True}]
    spawn = [
        "kill @e[tag=mini.dr]",
        *oni_summon(),
        interaction(A(13.5, 2, 72.5), ["mini", "mini.dr", "mini.dr.hit"], 5, 6.5),
        text_display(A(13.5, 9.6, 72.5), {"text": "鬼", "color": "red", "bold": True}, ["mini", "mini.dr",
                     "mini.dr.label"], scale=2.0, bg=0x00000000, billboard="center"),
        # ロビー
        text_display(A(2.2, 2.2, 7.5), rules, ["mini", "mini.dr"], scale=0.9, line_width=230),
        text_display(A(24.3, 2.2, 7.5), ["", {"text": "▶ スタート\n", "color": "green", "bold": True},
                                         {"text": "右クリック", "color": "gray"}],
                     ["mini", "mini.dr", "mini.dr.startlbl"], scale=1.3, bg=0xC0003010),
        interaction(A(24.3, 1, 7.5), ["mini", "mini.dr", "mini.dr.start"], 1.6, 3),
        text_display(A(13.5, 2.4, 1.5), ["", {"text": "◀ もどる\n", "color": "yellow", "bold": True},
                                         {"text": "右クリック", "color": "gray"}],
                     ["mini", "mini.dr"], scale=1.1, bg=0xC0302000),
        interaction(A(13.5, 1, 1.6), ["mini", "mini.dr", "mini.dr.back"], 2, 2.8),
        text_display(A(13.5, 13, 14), {"text": "だるまさんがころんだ", "color": "gold", "bold": True},
                     ["mini", "mini.dr"], scale=3.0, bg=0x00000000, billboard="center"),
    ]
    for z, m in ((29, 40), (39, 30), (49, 20), (59, 10)):
        for x in (3.5, 23.5):
            spawn.append(text_display(A(x, 2.6, z + 0.5), {"text": f"あと {m}m", "color": "white", "bold": True},
                                      ["mini", "mini.dr"], scale=1.4, bg=0x60000000))
    # 乱数プール（sort=random で1つ選ぶ）
    for pool, vals in (("T", CHANT_T), ("S", STOPS), ("F", FEINTS), ("W", WATCH)):
        for val in vals:
            spawn.append(f'summon marker {A(13.5, 1, 78.5)} {{Tags:["mini","mini.dr","mini.rng.dr{pool}","mini.new"]}}')
            spawn.append(f"scoreboard players set @e[type=marker,tag=mini.new] mini.v {val}")
            spawn.append("tag @e[type=marker,tag=mini.new] remove mini.new")
    spawn += [f"scoreboard players set #dr.yaw {O} 180", f"scoreboard players set #dr.pit {O} 0",
              *oni(180, 1)]
    dp.fn("dr/spawn", spawn)

    # 鬼の回転（向きを1tickずつ目標へ近づける）
    dp.fn("dr/oni_anim", [
        f"execute unless score #dr.yaw {O} = #dr.ty {O} run function mini:dr/oni_step",
        f"execute unless score #dr.pit {O} = #dr.tp {O} run function mini:dr/oni_step",
    ])
    step = []
    for cur, tgt, st in (("#dr.yaw", "#dr.ty", "#dr.ys"), ("#dr.pit", "#dr.tp", "#dr.ps")):
        step += [
            f"scoreboard players operation #dr.d {O} = {tgt} {O}",
            f"scoreboard players operation #dr.d {O} -= {cur} {O}",
            f"scoreboard players operation #dr.nd {O} = {st} {O}",
            f"scoreboard players operation #dr.nd {O} *= #-1 {O}",
            f"execute if score #dr.d {O} > {st} {O} run scoreboard players operation {cur} {O} += {st} {O}",
            f"execute if score #dr.d {O} < #dr.nd {O} run scoreboard players operation {cur} {O} -= {st} {O}",
            f"execute if score #dr.d {O} <= {st} {O} if score #dr.d {O} >= #dr.nd {O} run "
            f"scoreboard players operation {cur} {O} = {tgt} {O}",
        ]
    step += [
        f"execute as {ONI_ALL} store result entity @s Rotation[0] float 1 run scoreboard players get #dr.yaw {O}",
        f"execute as {ONI_ALL} store result entity @s Rotation[1] float 1 run scoreboard players get #dr.pit {O}",
    ]
    dp.fn("dr/oni_step", step)

    def pick(pool, var):
        return (f"execute as @e[type=marker,tag=mini.rng.dr{pool},sort=random,limit=1] run "
                f"scoreboard players operation {var} {O} = @s mini.v")

    # ---------------------------------------------------- load / 部屋にいる間
    dp.fn("dr/load", [
        'bossbar add mini:dr {"text":"だるまさんがころんだ"}',
        f"bossbar set mini:dr max {TIME_LIMIT}",
        "function mini:dr/stop",
    ])
    dp.fn("dr/tick_room", [
        "execute as @e[type=interaction,tag=mini.dr.start] if data entity @s interaction run function mini:dr/click_start",
        "execute as @e[type=interaction,tag=mini.dr.start] if data entity @s attack run function mini:dr/click_start",
        "execute as @e[type=interaction,tag=mini.dr.back] if data entity @s interaction run function mini:dr/click_back",
        "execute as @e[type=interaction,tag=mini.dr.back] if data entity @s attack run function mini:dr/click_back",
        f"execute unless score #dr.st {O} matches 2 as @e[type=interaction,tag=mini.dr.hit] run "
        "data remove entity @s interaction",
        f"execute unless score #dr.st {O} matches 2 as @e[type=interaction,tag=mini.dr.hit] run "
        "data remove entity @s attack",
        "function mini:dr/oni_anim",
        f"scoreboard players add #dr.amb {O} 1",
        f"execute if score #dr.amb {O} matches 6.. run function mini:dr/ambient",
    ])
    dp.fn("dr/ambient", [
        f"scoreboard players set #dr.amb {O} 0",
        f"particle minecraft:cherry_leaves {A(13, 10, 40)} 10 4 22 0 4 normal {IN}",
    ])
    dp.fn("dr/click_start", [
        "execute on target run function mini:dr/start",
        "execute on attacker run function mini:dr/start",
        "data remove entity @s interaction",
        "data remove entity @s attack",
    ])
    dp.fn("dr/click_back", [
        "execute on target run function mini:tp/back",
        "execute on attacker run function mini:tp/back",
        "data remove entity @s interaction",
        "data remove entity @s attack",
    ])

    # ---------------------------------------------------- 開始
    dp.fn("dr/start", [
        f"execute unless score #dr.st {O} matches 0 run " + tellraw("@s", {"text": "プレイ中です",
                                                                         "color": "red"}),
        f"execute if score #dr.st {O} matches 0 run function mini:dr/begin",
    ])
    slots = [7.5, 19.5, 10.5, 16.5, 4.5, 22.5, 13.5, 2.5, 24.5]
    begin = [
        "tag @s add mini.dr.p",
        f"tag {PLAYERS} add mini.dr.alive",
        f"tag {PLAYERS} add mini.playing",
        f"tag {PLAYERS} remove mini.dr.placed",
        f"scoreboard players set #dr.st {O} 1",
        f"scoreboard players set #dr.t {O} 0",
        f"scoreboard players set #dr.left {O} {TIME_LIMIT}",
        f"fill {A(1, 1, 13)} {A(25, 19, 13)} barrier",
        f"fill {A(1, 1, 16)} {A(25, 3, 16)} barrier",
    ]
    for sx in slots:
        begin.append(f"execute as {PLAYERS}[tag=!mini.dr.placed,limit=1] run tp @s {A(sx, 1, 15.5)} 0 0")
        begin.append(f"execute as {PLAYERS}[tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed")
    begin += [
        f"tp {PLAYERS}[tag=!mini.dr.placed] {A(13.5, 1, 15.5)} 0 0",
        *oni(180, 1), *eyes(False),
        "bossbar set mini:dr color yellow",
        f"bossbar set mini:dr value {TIME_LIMIT}",
        f'bossbar set mini:dr name ["",{{"text":"残り ","color":"white"}},{{"text":"{TIME_LIMIT // 20}","color":"yellow","bold":true}},{{"text":" 秒","color":"white"}}]',
        f"bossbar set mini:dr players {IN}",
        f"title {IN} times 0 22 4",
    ]
    dp.fn("dr/begin", begin)

    # ---------------------------------------------------- 毎tick（ゲーム中）
    dp.fn("dr/tick", [
        f"execute if score #dr.st {O} matches 1 run function mini:dr/st_count",
        f"execute if score #dr.st {O} matches 2 run function mini:dr/st_play",
        f"execute if score #dr.st {O} matches 3 run function mini:dr/st_result",
    ])
    cd = []
    for t, key, sound, pitch in ((0, "3", "minecraft:block.note_block.hat", 0.8), (20, "2", "minecraft:block.note_block.hat", 0.9),
                                 (40, "1", "minecraft:block.note_block.hat", 1.0)):
        cd.append(f"execute if score #dr.t {O} matches {t} run " + title(IN, "title", T[key]))
        cd.append(f"execute if score #dr.t {O} matches {t} run " + title(IN, "subtitle", {"text": "鬼にタッチ！",
                                                                                         "color": "white"}))
        cd.append(f"execute if score #dr.t {O} matches {t} run " + snd(IN, S["mini:don"], 1, 1.2))
        cd.append(f"execute if score #dr.t {O} matches {t} run " + snd(IN, sound, 1, pitch))
    cd += [
        f"execute if score #dr.t {O} matches 60 run " + title(IN, "title", T["GO"]),
        f"execute if score #dr.t {O} matches 60 run " + title(IN, "subtitle", {"text": ""}),
        f"execute if score #dr.t {O} matches 60 run " + snd(IN, S["mini:don_big"], 1, 1),
        f"execute if score #dr.t {O} matches 60 run " + snd(IN, "minecraft:entity.firework_rocket.launch", 1, 1),
        f"execute if score #dr.t {O} matches 60 run fill {A(1, 1, 16)} {A(25, 3, 16)} air replace barrier",
        f"execute if score #dr.t {O} matches 60 run scoreboard players set #dr.st {O} 2",
        f"execute if score #dr.t {O} matches 60 run function mini:dr/chant_begin",
        f"scoreboard players add #dr.t {O} 1",
    ]
    dp.fn("dr/st_count", cd)

    dp.fn("dr/st_play", [
        # 部屋から出た人は脱落
        f"execute as {ALIVE}[tag=!mini.in_dr] run function mini:dr/leave",
        # 残り時間
        f"scoreboard players remove #dr.left {O} 1",
        f"execute store result bossbar mini:dr value run scoreboard players get #dr.left {O}",
        f"scoreboard players operation #dr.r {O} = #dr.left {O}",
        f"scoreboard players operation #dr.r {O} %= #20 {O}",
        f"execute if score #dr.r {O} matches 0 run function mini:dr/sec",
        # フェーズ
        f"execute if score #dr.ph {O} matches 1 run function mini:dr/chant_tick",
        f"execute if score #dr.ph {O} matches 2 run function mini:dr/turn_tick",
        f"execute if score #dr.ph {O} matches 3 run function mini:dr/watch_tick",
        f"execute if score #dr.ph {O} matches 4 run function mini:dr/back_tick",
        f"scoreboard players add #dr.pt {O} 1",
        # タッチ判定
        "execute as @e[type=interaction,tag=mini.dr.hit] if data entity @s attack run function mini:dr/hit",
        "execute as @e[type=interaction,tag=mini.dr.hit] if data entity @s interaction run function mini:dr/hit",
        # 終了判定
        f"execute if score #dr.st {O} matches 2 unless entity {ALIVE} run function mini:dr/lose_all",
        f"execute if score #dr.st {O} matches 2 if score #dr.left {O} matches ..0 run function mini:dr/timeup",
    ])
    dp.fn("dr/sec", [
        f"scoreboard players operation #dr.sec {O} = #dr.left {O}",
        f"scoreboard players operation #dr.sec {O} /= #20 {O}",
        'bossbar set mini:dr name ["",{"text":"残り ","color":"white"},{"score":{"name":"#dr.sec","objective":"mini"},'
        '"color":"yellow","bold":true},{"text":" 秒","color":"white"}]',
        f"execute if score #dr.sec {O} matches ..10 run bossbar set mini:dr color red",
        f"execute if score #dr.sec {O} matches ..5 if score #dr.sec {O} matches 1.. run " + snd(IN, "minecraft:block.note_block.pling", 0.6, 2),
    ])

    # ---- 1: 唱える（鬼は後ろ向き＝動いてOK）
    dp.fn("dr/chant_begin", [
        f"scoreboard players set #dr.ph {O} 1",
        f"scoreboard players set #dr.pt {O} 0",
        f"scoreboard players set #dr.idx {O} 0",
        f"scoreboard players set #dr.fs {O} 0",
        pick("T", "#dr.T"),
        pick("S", "#dr.stop"),
        pick("F", "#dr.feint"),
        # 速すぎる時はフリをしない／途中で止まる回はフリなし
        f"execute if score #dr.T {O} matches ..19 run scoreboard players set #dr.feint {O} 0",
        f"execute if score #dr.stop {O} matches ..9 run scoreboard players set #dr.feint {O} 0",
        "bossbar set mini:dr color green",
        f"execute if score #dr.left {O} matches ..200 run bossbar set mini:dr color red",
    ])
    chant = [
        # nidx = pt*10/T + 1
        f"scoreboard players operation #dr.n {O} = #dr.pt {O}",
        f"scoreboard players operation #dr.n {O} *= #10 {O}",
        f"scoreboard players operation #dr.n {O} /= #dr.T {O}",
        f"scoreboard players add #dr.n {O} 1",
        f"execute if score #dr.n {O} > #dr.stop {O} run function mini:dr/turn_begin",
        f"execute if score #dr.ph {O} matches 1 if score #dr.n {O} > #dr.idx {O} run function mini:dr/syl",
        f"execute if score #dr.fs {O} matches 1.. run function mini:dr/feint_tick",
    ]
    dp.fn("dr/chant_tick", chant)
    syl = [f"scoreboard players operation #dr.idx {O} = #dr.n {O}"]
    for k in range(1, 11):
        comp = ["", {"text": "".join(SYL[:k]), "color": "#ffb347" if k < 10 else "#ff5050", "bold": True},
                {"text": "・" * (10 - k), "color": "dark_gray"}]
        syl.append(f"execute if score #dr.idx {O} matches {k} run " + title(IN, "subtitle", comp))
    syl += [
        title(IN, "title", {"text": ""}),
        f"execute if score #dr.idx {O} matches ..9 run " + snd(IN, S["mini:don"], 0.9, 1),
        f"execute if score #dr.idx {O} matches 10 run " + snd(IN, S["mini:don_big"], 1, 0.9),
        f"execute if score #dr.feint {O} matches 1.. if score #dr.idx {O} = #dr.feint {O} run scoreboard players set #dr.fs {O} 1",
    ]
    dp.fn("dr/syl", syl)
    dp.fn("dr/feint_tick", [
        *[f"execute if score #dr.fs {O} matches 1 run " + c for c in oni(110, 3)],
        f"execute if score #dr.fs {O} matches 1 run " + snd(IN, S["mini:turn"], 0.6, 1.4),
        *[f"execute if score #dr.fs {O} matches 6 run " + c for c in oni(180, 3)],
        f"scoreboard players add #dr.fs {O} 1",
        f"execute if score #dr.fs {O} matches 8.. run scoreboard players set #dr.fs {O} -100",
    ])

    # ---- 2: 振り向き
    dp.fn("dr/turn_begin", [
        f"scoreboard players set #dr.ph {O} 2",
        f"scoreboard players set #dr.pt {O} -1",
        *oni(0, 5),
        snd(IN, S["mini:turn"], 1, 1),
        f"execute if score #dr.stop {O} matches ..9 run " + snd(IN, S["mini:don_big"], 1, 1.3),
        f"execute if score #dr.stop {O} matches ..9 run " + title(IN, "subtitle", ["", {"text": "".join(SYL[:4]), "color": "#ffb347", "bold": True},
                                                                                 {"text": "…！？", "color": "red", "bold": True}]),
        "bossbar set mini:dr color red",
    ])
    dp.fn("dr/turn_tick", [
        f"execute if score #dr.pt {O} matches {TURN_T} run function mini:dr/watch_begin",
    ])

    # ---- 3: 見ている（動いたらアウト）
    snap = []
    for ax, path, scale in (("x", "Pos[0]", 1000), ("y", "Pos[1]", 1000), ("z", "Pos[2]", 1000),
                            ("r", "Rotation[0]", 100), ("p", "Rotation[1]", 100)):
        snap.append(f"execute store result score @s mini.s{ax} run data get entity @s {path} {scale}")
    dp.fn("dr/snap", snap)
    dp.fn("dr/watch_begin", [
        f"scoreboard players set #dr.ph {O} 3",
        f"scoreboard players set #dr.pt {O} -1",
        pick("W", "#dr.wd"),
        f"execute as {ALIVE} run function mini:dr/snap",
        *eyes(True),
        snd(IN, S["mini:ka"], 1, 1),
        title(IN, "title", T["EYE"]),
        title(IN, "subtitle", {"text": "動くな！", "color": "red", "bold": True}),
    ])
    chk = []
    for ax, path, scale in (("x", "Pos[0]", 1000), ("y", "Pos[1]", 1000), ("z", "Pos[2]", 1000),
                            ("r", "Rotation[0]", 100), ("p", "Rotation[1]", 100)):
        th = POS_TH if ax in "xyz" else ROT_TH
        chk += [
            f"execute store result score @s mini.c{ax} run data get entity @s {path} {scale}",
            f"scoreboard players operation @s mini.c{ax} -= @s mini.s{ax}",
            f"execute if score @s mini.c{ax} matches ..-1 run scoreboard players operation @s mini.c{ax} *= #-1 {O}",
            f"execute if score @s mini.c{ax} matches {th + 1}.. run tag @s add mini.dr.moved",
        ]
    chk.append("execute if entity @s[tag=mini.dr.moved] run function mini:dr/caught")
    dp.fn("dr/check", chk)
    dp.fn("dr/watch_tick", [
        f"execute as {ALIVE} run function mini:dr/check",
        f"execute if score #dr.pt {O} >= #dr.wd {O} run function mini:dr/back_begin",
    ])

    # ---- 4: 後ろを向き直す
    dp.fn("dr/back_begin", [
        f"scoreboard players set #dr.ph {O} 4",
        f"scoreboard players set #dr.pt {O} -1",
        *oni(180, 6), *eyes(False),
        snd(IN, S["mini:turn"], 0.8, 0.8),
        title(IN, "title", {"text": ""}),
        title(IN, "subtitle", {"text": "…", "color": "gray"}),
    ])
    dp.fn("dr/back_tick", [
        f"execute if score #dr.pt {O} matches 6.. run function mini:dr/chant_begin",
    ])

    # ---------------------------------------------------- アウト・タッチ・終了
    dp.fn("dr/caught", [
        "tag @s remove mini.dr.moved",
        "tag @s remove mini.dr.alive",
        "tag @s remove mini.playing",
        f"execute at @s run particle minecraft:large_smoke ~ ~1 ~ 0.3 0.6 0.3 0.02 40 force {IN}",
        f"execute at @s run particle minecraft:angry_villager ~ ~2 ~ 0.4 0.3 0.4 0 6 force {IN}",
        snd(IN, S["mini:caught"], 1, 1),
        "title @s times 0 40 10",
        title("@s", "title", T["OUT"]),
        title("@s", "subtitle", {"text": "動いた！", "color": "red"}),
        f"tp @s {A(13.5, 1, 6.5)} 0 0",
    ])
    dp.fn("dr/hit", [
        "execute on attacker if entity @s[tag=mini.dr.alive] run function mini:dr/win",
        "execute on target if entity @s[tag=mini.dr.alive] run function mini:dr/win",
        "data remove entity @s attack",
        "data remove entity @s interaction",
    ])
    dp.fn("dr/win", [f"execute if score #dr.st {O} matches 2 run function mini:dr/win2"])
    dp.fn("dr/win2", [
        f"scoreboard players set #dr.st {O} 3",
        f"scoreboard players set #dr.t {O} 0",
        "tag @s add mini.dr.winner",
        f"scoreboard players set #dr.time {O} {TIME_LIMIT}",
        f"scoreboard players operation #dr.time {O} -= #dr.left {O}",
        f"scoreboard players operation #dr.s {O} = #dr.time {O}",
        f"scoreboard players operation #dr.s {O} /= #20 {O}",
        f"scoreboard players operation #dr.c {O} = #dr.time {O}",
        f"scoreboard players operation #dr.c {O} %= #20 {O}",
        f"scoreboard players operation #dr.c {O} *= #5 {O}",
        # 自己ベスト
        f"scoreboard players set #dr.pb {O} 0",
        f"execute unless score @s mini.best matches 1.. run scoreboard players set #dr.pb {O} 1",
        f"execute if score @s mini.best matches 1.. if score #dr.time {O} < @s mini.best run scoreboard players set #dr.pb {O} 1",
        f"execute if score #dr.pb {O} matches 1 run scoreboard players operation @s mini.best = #dr.time {O}",
        # 演出
        *oni(0, 3, pitch=-40, pstep=4), *eyes(False),
        "title @a[tag=mini.in_dr] times 0 60 15",
        title(IN, "title", T["CLEAR"]),
        f"execute if score #dr.c {O} matches 10.. run " + title(IN, "subtitle", ["", {"text": "タイム ", "color": "white"},
            {"score": {"name": "#dr.s", "objective": O}, "color": "yellow", "bold": True},
            {"text": ".", "color": "yellow", "bold": True},
            {"score": {"name": "#dr.c", "objective": O}, "color": "yellow", "bold": True},
            {"text": " 秒", "color": "white"}]),
        f"execute if score #dr.c {O} matches ..9 run " + title(IN, "subtitle", ["", {"text": "タイム ", "color": "white"},
            {"score": {"name": "#dr.s", "objective": O}, "color": "yellow", "bold": True},
            {"text": ".0", "color": "yellow", "bold": True},
            {"score": {"name": "#dr.c", "objective": O}, "color": "yellow", "bold": True},
            {"text": " 秒", "color": "white"}]),
        f"execute if score #dr.pb {O} matches 1 run " + msg(IN, {"text": "★ ベスト更新", "color": "gold", "bold": True}),
        snd(IN, "minecraft:ui.toast.challenge_complete", 1, 1),
        snd(IN, S["mini:don_big"], 1, 0.7),
        f"particle minecraft:totem_of_undying {A(13.5, 5, 72.5)} 2 3 2 0.6 300 force {IN}",
        f'summon firework_rocket {A(9.5, 3, 70.5)} {{LifeTime:22,FireworksItem:{{id:"minecraft:firework_rocket",Count:1b,tag:{{Fireworks:{{Explosions:[{{Type:1b,Colors:[I;16711680,16766720],FadeColors:[I;16777215],Flicker:1b}}]}}}}}}}}',
        f'summon firework_rocket {A(17.5, 3, 70.5)} {{LifeTime:26,FireworksItem:{{id:"minecraft:firework_rocket",Count:1b,tag:{{Fireworks:{{Explosions:[{{Type:4b,Colors:[I;16766720,16777215],FadeColors:[I;16711680],Trail:1b}}]}}}}}}}}',
        "bossbar set mini:dr color green",
        'bossbar set mini:dr name {"text":"CLEAR!","color":"gold","bold":true}',
    ])
    dp.fn("dr/lose_all", [
        f"scoreboard players set #dr.st {O} 3",
        f"scoreboard players set #dr.t {O} 0",
        "title @a[tag=mini.in_dr] times 0 60 15",
        title(IN, "title", T["FAILED"]),
        title(IN, "subtitle", {"text": "見つかった", "color": "red"}),
        snd(IN, "minecraft:entity.witch.celebrate", 1, 0.8),
        *oni(0, 4), *eyes(True),
        'bossbar set mini:dr name {"text":"FAILED","color":"red","bold":true}',
    ])
    dp.fn("dr/timeup", [
        f"scoreboard players set #dr.st {O} 3",
        f"scoreboard players set #dr.t {O} 0",
        "title @a[tag=mini.in_dr] times 0 60 15",
        title(IN, "title", T["TIMEUP"]),
        title(IN, "subtitle", {"text": "時間切れ", "color": "red"}),
        snd(IN, "minecraft:entity.witch.celebrate", 1, 0.8),
        snd(IN, "minecraft:block.bell.use", 1, 0.6),
        *oni(0, 4), *eyes(True),
        'bossbar set mini:dr name {"text":"TIME UP","color":"red","bold":true}',
    ])
    dp.fn("dr/st_result", [
        f"scoreboard players add #dr.t {O} 1",
        f"execute if score #dr.t {O} matches 100.. run function mini:dr/stop",
    ])
    dp.fn("dr/leave", [
        "tag @s remove mini.dr.alive",
        "tag @s remove mini.dr.p",
        "tag @s remove mini.playing",
    ])
    dp.fn("dr/stop", [
        f"scoreboard players set #dr.st {O} 0",
        f"scoreboard players set #dr.ph {O} 0",
        f"execute as {PLAYERS}[tag=mini.in_dr] run tp @s {A(13.5, 1, 5.5)} 0 0",
        "tag @a remove mini.dr.alive",
        "tag @a remove mini.dr.winner",
        "tag @a remove mini.dr.moved",
        f"tag {PLAYERS} remove mini.playing",
        "tag @a remove mini.dr.p",
        f"execute in minecraft:overworld if loaded {A(1, 1, 13)} run fill {A(1, 1, 13)} {A(25, 19, 13)} air replace barrier",
        f"execute in minecraft:overworld if loaded {A(1, 1, 16)} run fill {A(1, 1, 16)} {A(25, 3, 16)} air replace barrier",
        *oni(180, 1),
        *[f"execute in minecraft:overworld if loaded {A(13, 2, 72)} run " + c for c in eyes(False)],
        "bossbar set mini:dr players",
    ])
