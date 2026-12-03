"""③ 色床サバイバル（ネオンのアリーナ）"""
from common import Room, interaction, msg, snd, text_display
from mc import COLORS, OBJ, Datapack, Vox, clear_cmds, chunks, jtext, snbt_str, title, tellraw
from rp import G

O = OBJ
ROOM = Room("ic", "色床サバイバル", (20000, 200, 20200), (46, 34, 52), (23.5, 18, 46.5), 180)
A = ROOM.A
FL = 14                                # タイルの高さ（相対）
NT = 7                                 # 7x7 タイル（1枚 3x3）
TX0, TZ0 = 13, 10                      # タイル左上
OUT_Y = (ROOM.o[1] + FL) * 100 + 50    # これより下に落ちたらアウト（Pos[1]*100）

# ---- 難易度
ROUNDS = 5
MOVE = [60, 50, 40, 30, 20]            # 色が出てから床が消えるまで（tick）
PREP = [30, 25, 25, 70, 30]            # ラウンド開始の間（4 は逆ルール説明があるので長め）
TARGET_TILES = [6, 5, 4, 36, 41]       # 指定色のタイル数（4,5 は逆ルール＝指定色が消える）
REVERSE = {4, 5}

IN = "@a[tag=mini.in_ic]"
ALIVE = "@a[tag=mini.ic.alive]"
PLAYERS = "@a[tag=mini.ic.p]"
TILES = "@e[type=marker,tag=mini.ic.tile]"
SCREENS = "@e[type=text_display,tag=mini.ic.screen]"

STRIP_Y = [FL + 7, FL + 15]


# ======================================================================== 建築
def build_vox():
    v = Vox()
    X2, Z2, H = 46, 52, 34
    # 外壁・天井・奈落の底
    for y in range(0, H + 1):
        for x in range(0, X2 + 1):
            v.set(x, y, 0, "black_concrete")
            v.set(x, y, Z2, "black_concrete")
        for z in range(0, Z2 + 1):
            v.set(0, y, z, "black_concrete")
            v.set(X2, y, z, "black_concrete")
    for x in range(1, X2):
        for z in range(1, Z2):
            v.set(x, H, z, "sea_lantern" if x % 5 == 3 and z % 5 == 3 else "black_concrete")
            v.set(x, 0, z, "sea_lantern" if (x * 7 + z * 3) % 23 == 0 else "black_concrete")
    # 色の帯（初期は白）
    for y in STRIP_Y:
        for x in range(1, X2):
            v.set(x, y, 0, "white_concrete")
            v.set(x, y, Z2, "white_concrete")
        for z in range(1, Z2):
            v.set(0, y, z, "white_concrete")
            v.set(X2, y, z, "white_concrete")
    # 帯の上下にふちどり
    for y in (STRIP_Y[0] - 1, STRIP_Y[0] + 1, STRIP_Y[1] - 1, STRIP_Y[1] + 1):
        for x in range(1, X2):
            v.set(x, y, 0, "gray_concrete")
            v.set(x, y, Z2, "gray_concrete")
        for z in range(1, Z2):
            v.set(0, y, z, "gray_concrete")
            v.set(X2, y, z, "gray_concrete")

    # タイル（初期は白黒の市松。ゲームが始まると塗り替える）
    for i in range(NT):
        for j in range(NT):
            b = "white_concrete" if (i + j) % 2 else "light_gray_concrete"
            v.box(TX0 + 3 * i, FL, TZ0 + 3 * j, TX0 + 3 * i + 2, FL, TZ0 + 3 * j + 2, b)
    # アリーナのふち（光る）＋ 見えない壁
    x1, x2 = TX0 - 1, TX0 + 3 * NT
    z1, z2 = TZ0 - 1, TZ0 + 3 * NT
    for x in range(x1, x2 + 1):
        for z in (z1, z2):
            v.set(x, FL, z, "sea_lantern")
            v.box(x, FL + 1, z, x, FL + 18, z, "barrier")
    for z in range(z1, z2 + 1):
        for x in (x1, x2):
            v.set(x, FL, z, "sea_lantern")
            v.box(x, FL + 1, z, x, FL + 18, z, "barrier")
    v.box(x1, FL + 19, z1, x2, FL + 19, z2, "barrier")
    # ふちの下の柱（浮いて見えないように細い柱）
    for (x, z) in ((x1, z1), (x1, z2), (x2, z1), (x2, z2)):
        v.box(x, 1, z, x, FL - 1, z, "polished_blackstone")

    # 観客席＝ロビー（z 36〜51、床 y=FL+3）
    DY = FL + 3
    for x in range(1, X2):
        for z in range(36, Z2):
            if z == 36:
                b = "sea_lantern" if x % 4 == 2 else "polished_blackstone"
            elif (x // 2 + z // 2) % 2:
                b = "white_concrete"
            else:
                b = "black_concrete"
            v.set(x, DY, z, b)
    for x in range(1, X2):
        v.set(x, DY + 1, 36, "light_blue_stained_glass")
        v.box(x, DY + 2, 36, x, DY + 6, 36, "barrier")
    # 観客席の下の支え
    for x in range(1, X2, 6):
        v.box(x, 1, 36, x, DY - 1, 36, "polished_blackstone")

    # 見えない照明
    for x in range(4, X2, 6):
        for z in range(4, Z2, 6):
            for y in (FL + 6, FL + 12, 6):
                v.set_if_empty(x, y, z, "light[level=15]")
    return v


def build_parts():
    ox, oy, oz = ROOM.o
    clear = clear_cmds(ox, oy, oz, ox + 46, oy + 34, oz + 52)
    fills = build_vox().to_fills(ox, oy, oz)
    parts = [("色床: 整地", ["kill @e[tag=mini.ic]"] + clear)]
    for i, c in enumerate(chunks(fills, 250)):
        parts.append((f"色床: 建築{i}", c))
    parts.append(("色床: 仕掛け", ["function mini:ic/spawn"]))
    return parts


# ======================================================================== ゲーム
def screen(comp):
    return f"data merge entity @s {{text:{snbt_str(jtext(comp))}}}"


def build(dp: Datapack):
    rules = ["", {"text": "色床サバイバル\n", "color": "aqua", "bold": True},
             {"text": "画面に出た", "color": "white"}, {"text": "色の床", "color": "yellow", "bold": True},
             {"text": "に乗れ！\nそれ以外の床は消える。\n\n", "color": "white"},
             {"text": "ラウンドごとに時間が短くなる\n", "color": "white"},
             {"text": "3秒 → 2.5秒 → 2秒 → 1.5秒 → 1秒\n\n", "color": "gray"},
             {"text": "⚠ ラウンド4・5は逆ルール！\n", "color": "red", "bold": True},
             {"text": "表示された色", "color": "white"}, {"text": "以外", "color": "red", "bold": True},
             {"text": "に乗れ\n\n", "color": "white"},
             {"text": "5ラウンド生き残ればクリア！", "color": "gold", "bold": True}]
    spawn = [
        "kill @e[tag=mini.ic]",
        text_display(A(8.5, 19.6, 44.5), rules, ["mini", "mini.ic"], scale=0.9, line_width=230),
        text_display(A(38.5, 19.4, 44.5), ["", {"text": "▶ スタート\n", "color": "green", "bold": True},
                                           {"text": "右クリック\n", "color": "white"},
                                           {"text": "観客席にいる全員で開始", "color": "gray"}],
                     ["mini", "mini.ic"], scale=1.3, bg=0xC0003010),
        interaction(A(38.5, 18, 44.5), ["mini", "mini.ic", "mini.ic.start"], 1.6, 3),
        text_display(A(23.5, 19.4, 51.4), ["", {"text": "◀ もどる\n", "color": "yellow", "bold": True},
                                           {"text": "右クリック", "color": "gray"}], ["mini", "mini.ic"],
                     scale=1.1, bg=0xC0302000),
        interaction(A(23.5, 18, 51), ["mini", "mini.ic", "mini.ic.back"], 2, 2.8),
        text_display(A(23.5, FL + 22, 20.5), {"text": "色床サバイバル", "color": "aqua", "bold": True},
                     ["mini", "mini.ic"], scale=4.0, bg=0x00000000, billboard="center"),
    ]
    for pos, sc in ((A(23.5, FL + 9, 1.3), 8.0), (A(1.3, FL + 9, 20.5), 6.0), (A(45.7, FL + 9, 20.5), 6.0)):
        spawn.append(text_display(pos, {"text": "READY", "color": "white", "bold": True},
                                  ["mini", "mini.ic", "mini.ic.screen"], scale=sc, bg=0x50000000))
    for i in range(NT):
        for j in range(NT):
            spawn.append(f'summon marker {A(TX0 + 1.5 + 3 * i, FL, TZ0 + 1.5 + 3 * j)} '
                         f'{{Tags:["mini","mini.ic","mini.ic.tile"]}}')
    for c in range(16):
        spawn.append(f'summon marker {A(23.5, 2, 20.5)} {{Tags:["mini","mini.ic","mini.rng.icC","mini.new"]}}')
        spawn.append(f"scoreboard players set @e[type=marker,tag=mini.new] mini.v {c}")
        spawn.append("tag @e[type=marker,tag=mini.new] remove mini.new")
    spawn.append(f"scoreboard players set #ic.tgt {O} 0")
    spawn.append("function mini:ic/paint_idle")
    dp.fn("ic/spawn", spawn)

    # ---------------------------------------------------- 床の塗り分け
    dp.fn("ic/pick_tgt", [
        f"scoreboard players operation #ic.prev {O} = #ic.tgt {O}",
        f"execute as @e[type=marker,tag=mini.rng.icC,sort=random,limit=1] run scoreboard players operation #ic.tgt {O} = @s mini.v",
        f"execute if score #ic.tgt {O} = #ic.prev {O} run scoreboard players add #ic.tgt {O} 5",
        f"scoreboard players operation #ic.tgt {O} %= #16 {O}",
    ])
    dp.fn("ic/set_tgt", [f"scoreboard players operation @s mini.v = #ic.tgt {O}", "tag @s add mini.ic.done"])
    dp.fn("ic/set_rand", [
        f"execute as @e[type=marker,tag=mini.rng.icC,sort=random,limit=1] run scoreboard players operation #ic.c {O} = @s mini.v",
        f"execute if score #ic.c {O} = #ic.tgt {O} run scoreboard players add #ic.c {O} 1",
        f"scoreboard players operation #ic.c {O} %= #16 {O}",
        f"scoreboard players operation @s mini.v = #ic.c {O}",
    ])
    paint = []
    for n, (cid, _, _) in enumerate(COLORS):
        paint.append(f"execute as {TILES}[scores={{mini.v={n}}}] at @s run fill ~-1 ~ ~-1 ~1 ~ ~1 minecraft:{cid}_concrete")
    dp.fn("ic/paint", paint)

    def paint_k(k):
        return [
            f"tag {TILES} remove mini.ic.done",
            f"execute as @e[type=marker,tag=mini.ic.tile,sort=random,limit={k}] run function mini:ic/set_tgt",
            f"execute as {TILES}[tag=!mini.ic.done] run function mini:ic/set_rand",
            "function mini:ic/paint",
        ]
    for r in range(1, ROUNDS + 1):
        dp.fn(f"ic/paint_r{r}", paint_k(TARGET_TILES[r - 1]))
    dp.fn("ic/paint_idle", paint_k(4))

    # ---------------------------------------------------- 色の表示（帯・スクリーン・タイトル）
    for n, (cid, name, hexc) in enumerate(COLORS):
        cmds = []
        for y in STRIP_Y:
            cmds += [f"fill {A(1, y, 0)} {A(45, y, 0)} minecraft:{cid}_concrete",
                     f"fill {A(1, y, 52)} {A(45, y, 52)} minecraft:{cid}_concrete",
                     f"fill {A(0, y, 1)} {A(0, y, 51)} minecraft:{cid}_concrete",
                     f"fill {A(46, y, 1)} {A(46, y, 51)} minecraft:{cid}_concrete"]
        tile = {"text": G["TILE"], "font": "mini:hud", "color": hexc}
        cmds += [
            f"execute if score #ic.rev {O} matches 0 as {SCREENS} run " + screen(
                ["", {"text": "■ ", "color": hexc}, {"text": name, "color": hexc, "bold": True}]),
            f"execute if score #ic.rev {O} matches 1 as {SCREENS} run " + screen(
                ["", {"text": "✖ ", "color": "red", "bold": True}, {"text": name, "color": hexc, "bold": True},
                 {"text": " 以外", "color": "red", "bold": True}]),
            f"execute if score #ic.rev {O} matches 0 run " + title(IN, "title", ["", tile, {"text": " " + name, "color": hexc, "bold": True}]),
            f"execute if score #ic.rev {O} matches 0 run " + title(IN, "subtitle", {"text": "の床に乗れ！", "color": "white", "bold": True}),
            f"execute if score #ic.rev {O} matches 1 run " + title(IN, "title", ["", {"text": "✖ ", "color": "red", "bold": True}, tile,
                                                                               {"text": " " + name, "color": hexc, "bold": True}]),
            f"execute if score #ic.rev {O} matches 1 run " + title(IN, "subtitle", ["", {"text": "この色 ", "color": "white"},
                                                                                  {"text": "以外", "color": "red", "bold": True},
                                                                                  {"text": " に乗れ！", "color": "white"}]),
        ]
        dp.fn(f"ic/col/c{n}", cmds)
    dp.fn("ic/col/show", [f"execute if score #ic.tgt {O} matches {n} run function mini:ic/col/c{n}" for n in range(16)])
    neutral = []
    for y in STRIP_Y:
        neutral += [f"fill {A(1, y, 0)} {A(45, y, 0)} minecraft:white_concrete",
                    f"fill {A(1, y, 52)} {A(45, y, 52)} minecraft:white_concrete",
                    f"fill {A(0, y, 1)} {A(0, y, 51)} minecraft:white_concrete",
                    f"fill {A(46, y, 1)} {A(46, y, 51)} minecraft:white_concrete"]
    dp.fn("ic/col/neutral", neutral)

    # ---------------------------------------------------- load / 部屋にいる間
    dp.fn("ic/load", [
        f"scoreboard players set #16 {O} 16",
        'bossbar add mini:ic {"text":"色床サバイバル"}',
        "function mini:ic/stop",
    ])
    dp.fn("ic/tick_room", [
        "execute as @e[type=interaction,tag=mini.ic.start] if data entity @s interaction run function mini:ic/click_start",
        "execute as @e[type=interaction,tag=mini.ic.start] if data entity @s attack run function mini:ic/click_start",
        "execute as @e[type=interaction,tag=mini.ic.back] if data entity @s interaction run function mini:ic/click_back",
        "execute as @e[type=interaction,tag=mini.ic.back] if data entity @s attack run function mini:ic/click_back",
        # 待機中にアリーナへ落ちた人は観客席へ戻す
        f"execute unless score #ic.st {O} matches 1..3 as {IN} store result score @s mini.y run data get entity @s Pos[1] 100",
        f"execute unless score #ic.st {O} matches 1..3 as {IN}[scores={{mini.y=..{OUT_Y + 250}}}] run function mini:ic/to_deck",
    ])
    dp.fn("ic/to_deck", [ROOM.tp_arrival()])
    dp.fn("ic/click_start", [
        "execute on target run function mini:ic/start",
        "execute on attacker run function mini:ic/start",
        "data remove entity @s interaction",
        "data remove entity @s attack",
    ])
    dp.fn("ic/click_back", [
        "execute on target run function mini:tp/back",
        "execute on attacker run function mini:tp/back",
        "data remove entity @s interaction",
        "data remove entity @s attack",
    ])

    # ---------------------------------------------------- 開始
    dp.fn("ic/start", [
        f"execute unless score #ic.st {O} matches 0 run " + tellraw("@s", {"text": "いまゲーム中です。終わるまで待ってね。",
                                                                         "color": "red"}),
        f"execute if score #ic.st {O} matches 0 run function mini:ic/begin",
    ])
    dp.fn("ic/begin", [
        f"tag {IN}[gamemode=!spectator] add mini.ic.p",
        f"tag {PLAYERS} add mini.ic.alive",
        f"tag {PLAYERS} add mini.playing",
        f"scoreboard players set #ic.st {O} 1",
        f"scoreboard players set #ic.t {O} 0",
        f"scoreboard players set #ic.r {O} 0",
        f"scoreboard players set #ic.rev {O} 0",
        "function mini:ic/pick_tgt",
        "function mini:ic/paint_idle",
        "function mini:ic/col/neutral",
        f"spreadplayers {ROOM.o[0] + 23.5} {ROOM.o[2] + 20.5} 2 8 under {ROOM.o[1] + FL + 3} false {PLAYERS}",
        f"execute as {SCREENS} run " + screen({"text": "READY?", "color": "white", "bold": True}),
        "bossbar set mini:ic color white",
        'bossbar set mini:ic name {"text":"色床サバイバル","color":"aqua","bold":true}',
        "bossbar set mini:ic max 60",
        "bossbar set mini:ic value 60",
        f"bossbar set mini:ic players {IN}",
        f"title {IN} times 0 22 4",
        msg(IN, {"text": "色床サバイバル スタート！ 参加: ", "color": "white"}, {"selector": PLAYERS, "color": "yellow"}),
    ])

    dp.fn("ic/tick", [
        f"execute if score #ic.st {O} matches 1 run function mini:ic/st_count",
        f"execute if score #ic.st {O} matches 2 run function mini:ic/st_play",
        f"execute if score #ic.st {O} matches 3 run function mini:ic/st_result",
    ])
    cd = []
    for t, key in ((0, "3"), (20, "2"), (40, "1")):
        cd += [f"execute if score #ic.t {O} matches {t} run " + title(IN, "title", {"text": G[key], "font": "mini:hud"}),
               f"execute if score #ic.t {O} matches {t} run " + title(IN, "subtitle", {"text": "指定された色に乗れ！", "color": "white"}),
               f"execute if score #ic.t {O} matches {t} run " + snd(IN, "minecraft:block.note_block.bit", 1, 1),
               f"execute if score #ic.t {O} matches {t} run " + snd(IN, "mini:tick", 1, 1)]
    cd += [
        f"execute if score #ic.t {O} matches 60 run " + title(IN, "title", {"text": G["GO"], "font": "mini:hud"}),
        f"execute if score #ic.t {O} matches 60 run " + title(IN, "subtitle", {"text": ""}),
        f"execute if score #ic.t {O} matches 60 run " + snd(IN, "minecraft:entity.firework_rocket.launch", 1, 1),
        f"execute if score #ic.t {O} matches 60 run " + snd(IN, "minecraft:block.note_block.bit", 1, 2),
        f"execute if score #ic.t {O} matches 60 run scoreboard players set #ic.st {O} 2",
        f"execute if score #ic.t {O} matches 60 run scoreboard players set #ic.r {O} 1",
        f"execute if score #ic.t {O} matches 60 run function mini:ic/prep_begin",
        f"scoreboard players add #ic.t {O} 1",
    ]
    dp.fn("ic/st_count", cd)

    dp.fn("ic/st_play", [
        f"execute as {ALIVE}[tag=!mini.in_ic] run function mini:ic/leave",
        f"execute as {ALIVE} store result score @s mini.y run data get entity @s Pos[1] 100",
        f"execute as {ALIVE}[scores={{mini.y=..{OUT_Y}}}] run function mini:ic/out",
        f"execute if score #ic.ph {O} matches 1 run function mini:ic/prep_tick",
        f"execute if score #ic.ph {O} matches 2 run function mini:ic/show_tick",
        f"execute if score #ic.ph {O} matches 3 run function mini:ic/drop_tick",
        f"scoreboard players add #ic.pt {O} 1",
        f"execute if score #ic.st {O} matches 2 unless entity {ALIVE} run function mini:ic/lose_all",
    ])

    # ---- 1: ラウンド準備（新しい床。色はまだ秘密）
    pb = [
        f"scoreboard players set #ic.ph {O} 1",
        f"scoreboard players set #ic.pt {O} -1",
        "function mini:ic/pick_tgt",
        f"scoreboard players set #ic.rev {O} 0",
    ]
    for r in range(1, ROUNDS + 1):
        rr = f"execute if score #ic.r {O} matches {r} run "
        if r in REVERSE:
            pb.append(rr + f"scoreboard players set #ic.rev {O} 1")
        pb.append(rr + f"function mini:ic/paint_r{r}")
        sub = {"text": f"制限時間 {MOVE[r - 1] / 20:g} 秒", "color": "white"}
        if r == 4:
            sub = ["", {"text": "ここから ", "color": "white"}, {"text": "逆ルール！", "color": "red", "bold": True},
                   {"text": " 表示された色 ", "color": "white"}, {"text": "以外", "color": "red", "bold": True},
                   {"text": " に乗れ", "color": "white"}]
        elif r == 5:
            sub = ["", {"text": "ラストラウンド！ 逆ルール・", "color": "red", "bold": True},
                   {"text": f"{MOVE[r - 1] / 20:g} 秒", "color": "white"}]
        pb.append(rr + title(IN, "title", ["", {"text": "ROUND ", "color": "gold", "bold": True},
                                          {"text": f"{r}", "color": "yellow", "bold": True},
                                          {"text": f" / {ROUNDS}", "color": "gray"}]))
        pb.append(rr + title(IN, "subtitle", sub))
        pb.append(rr + f"execute as {SCREENS} run " + screen(["", {"text": "ROUND ", "color": "gold", "bold": True},
                                                               {"text": f"{r}", "color": "yellow", "bold": True}]))
        pb.append(rr + f"scoreboard players set #ic.plen {O} {PREP[r - 1]}")
        pb.append(rr + f"scoreboard players set #ic.move {O} {MOVE[r - 1]}")
    pb += [
        "function mini:ic/col/neutral",
        snd(IN, "minecraft:block.note_block.chime", 0.8, 1),
        f"execute if score #ic.rev {O} matches 1 run " + snd(IN, "minecraft:block.note_block.didgeridoo", 1, 0.6),
        f"execute if score #ic.r {O} matches 4 run title {IN} times 0 70 6",
        f"execute unless score #ic.r {O} matches 4 run title {IN} times 0 30 4",
        "bossbar set mini:ic color white",
        f'bossbar set mini:ic name ["",{{"text":"ROUND ","color":"gold"}},{{"score":{{"name":"#ic.r","objective":"{O}"}},"color":"yellow"}},{{"text":" / {ROUNDS}","color":"gray"}}]',
    ]
    dp.fn("ic/prep_begin", pb)
    dp.fn("ic/prep_tick", [f"execute if score #ic.pt {O} >= #ic.plen {O} run function mini:ic/show_begin"])

    # ---- 2: 色を表示（この間に移動）
    dp.fn("ic/show_begin", [
        f"scoreboard players set #ic.ph {O} 2",
        f"scoreboard players set #ic.pt {O} -1",
        f"title {IN} times 0 60 4",
        "function mini:ic/col/show",
        snd(IN, "mini:reveal", 1, 1),
        f"execute store result bossbar mini:ic max run scoreboard players get #ic.move {O}",
        f"execute if score #ic.rev {O} matches 0 run bossbar set mini:ic color green",
        f"execute if score #ic.rev {O} matches 1 run bossbar set mini:ic color red",
        'bossbar set mini:ic name {"text":"いそげ！","color":"white","bold":true}',
    ])
    dp.fn("ic/show_tick", [
        f"scoreboard players operation #ic.rem {O} = #ic.move {O}",
        f"scoreboard players operation #ic.rem {O} -= #ic.pt {O}",
        f"execute store result bossbar mini:ic value run scoreboard players get #ic.rem {O}",
        f"scoreboard players operation #ic.m {O} = #ic.pt {O}",
        f"scoreboard players operation #ic.m {O} %= #5 {O}",
        f"execute if score #ic.m {O} matches 0 if score #ic.rem {O} matches 11.. run " + snd(IN, "mini:tick", 0.8, 1),
        f"execute if score #ic.m {O} matches 0 if score #ic.rem {O} matches ..10 run " + snd(IN, "mini:tick", 1, 1.6),
        f"execute if score #ic.pt {O} >= #ic.move {O} run function mini:ic/drop_begin",
    ])

    # ---- 3: 床が消える
    drop = [
        f"scoreboard players set #ic.ph {O} 3",
        f"scoreboard players set #ic.pt {O} -1",
        f"tag {TILES} remove mini.ic.safe",
        f"execute if score #ic.rev {O} matches 0 as {TILES} if score @s mini.v = #ic.tgt {O} run tag @s add mini.ic.safe",
        f"execute if score #ic.rev {O} matches 1 as {TILES} unless score @s mini.v = #ic.tgt {O} run tag @s add mini.ic.safe",
    ]
    for n, (cid, _, _) in enumerate(COLORS):
        drop.append(f"execute as {TILES}[tag=!mini.ic.safe,scores={{mini.v={n}}}] at @s run particle minecraft:block "
                    f"minecraft:{cid}_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force {IN}")
    drop += [
        f"execute as {TILES}[tag=!mini.ic.safe] at @s run fill ~-1 ~ ~-1 ~1 ~ ~1 minecraft:air",
        snd(IN, "mini:drop", 1, 1),
        snd(IN, "minecraft:block.glass.break", 0.6, 0.7),
        "bossbar set mini:ic value 0",
    ]
    dp.fn("ic/drop_begin", drop)
    dp.fn("ic/drop_tick", [
        f"execute if score #ic.pt {O} matches 12 run " + title(ALIVE, "title", {"text": G["SAFE"], "font": "mini:hud"}),
        f"execute if score #ic.pt {O} matches 12 run " + title(ALIVE, "subtitle", {"text": ""}),
        f"execute if score #ic.pt {O} matches 12 run " + snd(ALIVE, "minecraft:entity.experience_orb.pickup", 1, 1.4),
        f"execute if score #ic.pt {O} matches 32 if entity {ALIVE} if score #ic.r {O} matches {ROUNDS}.. run function mini:ic/win",
        f"execute if score #ic.pt {O} matches 32 if entity {ALIVE} if score #ic.r {O} matches ..{ROUNDS - 1} run function mini:ic/next",
    ])
    dp.fn("ic/next", [f"scoreboard players add #ic.r {O} 1", "function mini:ic/prep_begin"])

    # ---------------------------------------------------- アウト・終了
    dp.fn("ic/out", [
        "tag @s remove mini.ic.alive",
        "tag @s remove mini.playing",
        snd(IN, "mini:caught", 0.6, 1.3),
        "title @s times 0 40 10",
        title("@s", "title", {"text": G["OUT"], "font": "mini:hud"}),
        title("@s", "subtitle", {"text": "床が消えた！", "color": "red"}),
        msg(IN, {"selector": "@s", "color": "yellow"}, {"text": " 落下！", "color": "red", "bold": True}),
        ROOM.tp_arrival(),
    ])
    dp.fn("ic/win", [
        f"scoreboard players set #ic.st {O} 3",
        f"scoreboard players set #ic.t {O} 0",
        f"title {IN} times 0 60 15",
        title(ALIVE, "title", {"text": G["CLEAR"], "font": "mini:hud"}),
        title(ALIVE, "subtitle", {"text": "5ラウンド生き残った！", "color": "yellow", "bold": True}),
        title(f"{IN}[tag=!mini.ic.alive]", "title", {"text": G["FAILED"], "font": "mini:hud"}),
        title(f"{IN}[tag=!mini.ic.alive]", "subtitle", ["", {"selector": ALIVE, "color": "yellow"},
                                                        {"text": " がクリア！", "color": "white"}]),
        msg(IN, {"text": "クリア: ", "color": "gold", "bold": True}, {"selector": ALIVE, "color": "yellow"}),
        snd(IN, "minecraft:ui.toast.challenge_complete", 1, 1),
        f"execute as {SCREENS} run " + screen({"text": "CLEAR!", "color": "gold", "bold": True}),
        f"particle minecraft:totem_of_undying {A(23.5, FL + 4, 20.5)} 6 2 6 0.5 400 force {IN}",
        f'summon firework_rocket {A(16.5, FL + 2, 14.5)} {{LifeTime:24,FireworksItem:{{id:"minecraft:firework_rocket",Count:1b,tag:{{Fireworks:{{Explosions:[{{Type:1b,Colors:[I;16711680,65280,255],FadeColors:[I;16777215],Flicker:1b}}]}}}}}}}}',
        f'summon firework_rocket {A(30.5, FL + 2, 26.5)} {{LifeTime:28,FireworksItem:{{id:"minecraft:firework_rocket",Count:1b,tag:{{Fireworks:{{Explosions:[{{Type:4b,Colors:[I;16766720,16711935],FadeColors:[I;65535],Trail:1b}}]}}}}}}}}',
        "bossbar set mini:ic color yellow",
        'bossbar set mini:ic name {"text":"CLEAR!","color":"gold","bold":true}',
    ])
    dp.fn("ic/lose_all", [
        f"scoreboard players set #ic.st {O} 3",
        f"scoreboard players set #ic.t {O} 0",
        f"title {IN} times 0 60 15",
        title(IN, "title", {"text": G["FAILED"], "font": "mini:hud"}),
        title(IN, "subtitle", ["", {"text": "全員落ちた… ラウンド ", "color": "red"},
                               {"score": {"name": "#ic.r", "objective": O}, "color": "yellow"},
                               {"text": " で終了", "color": "red"}]),
        snd(IN, "minecraft:entity.wither.death", 0.5, 1.4),
        f"execute as {SCREENS} run " + screen({"text": "GAME OVER", "color": "red", "bold": True}),
        "bossbar set mini:ic color red",
        'bossbar set mini:ic name {"text":"FAILED","color":"red","bold":true}',
    ])
    dp.fn("ic/st_result", [
        f"scoreboard players add #ic.t {O} 1",
        f"execute if score #ic.t {O} matches 20 run " + msg(IN, {"text": "もう一度遊ぶ時はスタートパネルを右クリック！", "color": "gray"}),
        f"execute if score #ic.t {O} matches 100.. run function mini:ic/stop",
    ])
    dp.fn("ic/leave", [
        "tag @s remove mini.ic.alive",
        "tag @s remove mini.ic.p",
        "tag @s remove mini.playing",
        msg(IN, {"selector": "@s", "color": "gray"}, {"text": " が抜けました。", "color": "gray"}),
    ])
    dp.fn("ic/stop", [
        f"scoreboard players set #ic.st {O} 0",
        f"scoreboard players set #ic.ph {O} 0",
        f"execute as {PLAYERS}[tag=mini.in_ic] run function mini:ic/to_deck",
        "tag @a remove mini.ic.alive",
        f"tag {PLAYERS} remove mini.playing",
        "tag @a remove mini.ic.p",
        f"execute in minecraft:overworld if loaded {A(23, FL, 20)} if entity {TILES} run function mini:ic/reset_floor",
        "bossbar set mini:ic players",
    ])
    dp.fn("ic/reset_floor", [
        f"scoreboard players set #ic.rev {O} 0",
        "function mini:ic/pick_tgt",
        "function mini:ic/paint_idle",
        "function mini:ic/col/neutral",
        f"execute as {SCREENS} run " + screen({"text": "色床サバイバル", "color": "aqua", "bold": True}),
    ])
