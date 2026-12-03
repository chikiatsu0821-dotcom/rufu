"""共通システム：読み込み・毎tick・テレポート（行き/帰り）・メニュー・建築の進行。"""
from mc import NS, OBJ, Datapack, jtext, tellraw, snbt_str

PREFIX = [{"text": "[", "color": "dark_gray"}, {"text": "るふのミニゲーム", "color": "gold", "bold": True},
          {"text": "] ", "color": "dark_gray"}]


def msg(sel, *parts):
    return tellraw(sel, ["", *PREFIX, *parts])


def snd(sel, sound, vol=1.0, pitch=1.0):
    """各プレイヤーの位置で鳴らす（遠くで鳴って聞こえない事故を防ぐ）"""
    return f"execute as {sel} at @s run playsound {sound} master @s ~ ~ ~ {vol} {pitch}"


def text_display(pos, comp, tags, scale=1.0, bg=0x80000000, line_width=200, billboard="vertical",
                 extra=""):
    """text_display を召喚するコマンド"""
    b = bg - (1 << 32) if bg >= (1 << 31) else bg
    nbt = (f"{{Tags:[{','.join(chr(34) + t + chr(34) for t in tags)}],billboard:\"{billboard}\","
           f"text:{snbt_str(jtext(comp))},background:{b},line_width:{line_width},"
           f"transformation:{{left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f],"
           f"translation:[0f,0f,0f],scale:[{scale}f,{scale}f,{scale}f]}}{extra}}}")
    return f"summon text_display {pos} {nbt}"


def interaction(pos, tags, w, h):
    t = ",".join('"' + x + '"' for x in tags)
    return f"summon interaction {pos} {{Tags:[{t}],width:{w}f,height:{h}f,response:1b}}"


class Room:
    """ゲーム部屋の共通情報"""

    def __init__(self, key, label, origin, size, arrival, yaw):
        self.key = key                # "dr" / "ic"
        self.label = label
        self.o = origin               # (x,y,z)
        self.size = size              # (dx,dy,dz)
        self.arrival = arrival        # 相対 (x,y,z)
        self.yaw = yaw

    def A(self, x, y, z):
        """相対 → 絶対座標文字列"""
        def f(v, o):
            r = o + v
            return str(int(r)) if float(r).is_integer() else f"{r:g}"
        return f"{f(x, self.o[0])} {f(y, self.o[1])} {f(z, self.o[2])}"

    def box_sel(self):
        x, y, z = self.o
        dx, dy, dz = self.size
        return f"x={x},y={y},z={z},dx={dx},dy={dy},dz={dz}"

    @property
    def in_tag(self):
        return f"mini.in_{self.key}"

    def tp_arrival(self, sel="@s"):
        x, y, z = self.arrival
        return f"execute in minecraft:overworld run tp {sel} {self.A(x, y, z)} {self.yaw} 0"


def build_common(dp: Datapack, rooms, build_parts):
    """rooms: Room のリスト / build_parts: [(説明, [commands]), ...]"""
    o = OBJ
    # ------------------------------------------------ load
    load = [
        f"scoreboard objectives add {o} dummy",
        "scoreboard objectives add mini.pid dummy",
        "scoreboard objectives add mini.gm dummy",
        'scoreboard objectives add mini.go trigger {"text":"ミニゲーム"}',
        "scoreboard objectives add mini.v dummy",
        "scoreboard objectives add mini.y dummy",
        'scoreboard objectives add mini.best dummy {"text":"だるまさん ベスト"}',
    ]
    for ax in "xyzrp":
        load.append(f"scoreboard objectives add mini.s{ax} dummy")
        load.append(f"scoreboard objectives add mini.c{ax} dummy")
    for c in (-1, 2, 5, 10, 20, 100):
        load.append(f"scoreboard players set #{c} {o} {c}")
    for r in rooms:
        load.append(f"function {NS}:{r.key}/load")
    load.append(msg("@a", {"text": "読み込みました。", "color": "white"},
                    {"text": "[メニューを開く]", "color": "aqua", "underlined": True,
                     "clickEvent": {"action": "run_command", "value": "/trigger mini.go set 1"}}))
    load.append(f"execute unless score #built {o} matches 1 run " + tellraw("@a", [
        "", *PREFIX, {"text": "まだ部屋が建っていません。OPの人が ", "color": "yellow"},
        {"text": "/function mini:setup", "color": "aqua", "underlined": True,
         "clickEvent": {"action": "suggest_command", "value": "/function mini:setup"}},
        {"text": " を実行してください。", "color": "yellow"}]))
    dp.fn("load", load)

    # ------------------------------------------------ tick
    tick = [
        "scoreboard players enable @a mini.go",
        "execute as @a[scores={mini.go=1..}] run function mini:sys/go",
        "tag @a remove mini.in_any",
    ]
    for r in rooms:
        tick += [f"tag @a remove {r.in_tag}",
                 f"execute in minecraft:overworld run tag @a[{r.box_sel()}] add {r.in_tag}",
                 f"tag @a[tag={r.in_tag}] add mini.in_any"]
    tick += [
        f"scoreboard players add #gt {o} 1",
        f"execute if score #gt {o} matches 40.. run function mini:sys/slow",
    ]
    for r in rooms:
        tick.append(f"execute if entity @a[tag={r.in_tag}] run function mini:{r.key}/tick_room")
        tick.append(f"execute if score #{r.key}.st {o} matches 1.. run function mini:{r.key}/tick")
    dp.fn("tick", tick)
    dp.fn("sys/slow", [
        f"scoreboard players set #gt {o} 0",
        "effect give @a[tag=mini.in_any] saturation 3 0 true",
        "effect give @a[tag=mini.in_any] resistance 3 4 true",
    ])
    dp.add_json(f"data/minecraft/tags/functions/load.json", {"values": [f"{NS}:load"]})
    dp.add_json(f"data/minecraft/tags/functions/tick.json", {"values": [f"{NS}:tick"]})

    # ------------------------------------------------ メニュー / トリガー
    dp.fn("sys/go", [
        f"execute if score @s mini.go matches 1 run function mini:menu",
        f"execute if score @s mini.go matches 2 run function mini:tp/daruma",
        f"execute if score @s mini.go matches 3 run function mini:tp/iro",
        f"execute if score @s mini.go matches 4 run " + msg("@s", {"text": "「犬から逃げろ」は準備中です。",
                                                                   "color": "yellow"}),
        f"execute if score @s mini.go matches 9 run function mini:tp/back",
        "scoreboard players set @s mini.go 0",
    ])

    def btn(label, color, val, hover):
        return {"text": f" [{label}] ", "color": color, "bold": True,
                "clickEvent": {"action": "run_command", "value": f"/trigger mini.go set {val}"},
                "hoverEvent": {"action": "show_text", "contents": hover}}

    dp.fn("menu", [
        tellraw("@s", {"text": "\n━━━━━━━━━━━━━━━━━━━━━━", "color": "gold"}),
        tellraw("@s", ["", {"text": " るふのミニゲーム ", "color": "gold", "bold": True},
                       {"text": "（クリックで移動）", "color": "gray"}]),
        tellraw("@s", ["", btn("① 犬から逃げろ", "gray", 4, "準備中"),
                       {"text": "準備中", "color": "dark_gray"}]),
        tellraw("@s", ["", btn("② だるまさんがころんだ", "red", 2, "和風の大広間へテレポート"),
                       {"text": "45秒以内に鬼にタッチ", "color": "gray"}]),
        tellraw("@s", ["", btn("③ 色床サバイバル", "aqua", 3, "色床アリーナへテレポート"),
                       {"text": "5ラウンド生き残れ", "color": "gray"}]),
        tellraw("@s", ["", btn("◀ もとの場所にもどる", "yellow", 9, "テレポートする前の場所へ")]),
        tellraw("@s", {"text": "━━━━━━━━━━━━━━━━━━━━━━", "color": "gold"}),
    ])

    # ------------------------------------------------ 行き
    dp.fn("sys/pid", [
        f"execute unless score @s mini.pid matches 1.. run scoreboard players add #pid {o} 1",
        f"execute unless score @s mini.pid matches 1.. run scoreboard players operation @s mini.pid = #pid {o}",
    ])
    dp.fn("sys/find_ret", [
        "function mini:sys/pid",
        f"scoreboard players operation #me {o} = @s mini.pid",
        "tag @e[type=marker,tag=mini.ret.sel] remove mini.ret.sel",
        f"execute as @e[type=marker,tag=mini.ret] if score @s mini.pid = #me {o} run tag @s add mini.ret.sel",
    ])
    dp.fn("sys/make_ret", [
        'summon marker ~ ~ ~ {Tags:["mini.ret","mini.ret.new"]}',
        f"scoreboard players operation @e[type=marker,tag=mini.ret.new] mini.pid = #me {o}",
        "data modify entity @e[type=marker,tag=mini.ret.new,limit=1] Rotation set from entity @s Rotation",
        "forceload add ~ ~",
        "execute store result score @s mini.gm run data get entity @s playerGameType",
        "tag @e[type=marker,tag=mini.ret.new] remove mini.ret.new",
    ])
    for r in rooms:
        name = {"dr": "daruma", "ic": "iro"}[r.key]
        dp.fn(f"tp/{name}", [
            f"execute if entity @s[tag=mini.playing] run " + msg("@s", {"text": "ゲーム中は移動できません。",
                                                                        "color": "red"}),
            f"execute unless entity @s[tag=mini.playing] run function mini:tp/{name}_go",
        ])
        dp.fn(f"tp/{name}_go", [
            "function mini:sys/find_ret",
            "execute unless entity @s[tag=mini.in_any] unless entity @e[type=marker,tag=mini.ret.sel] "
            "at @s run function mini:sys/make_ret",
            "tag @e[type=marker,tag=mini.ret.sel] remove mini.ret.sel",
            "gamemode adventure @s[gamemode=!creative,gamemode=!spectator]",
            "gamemode adventure @s[gamemode=spectator]",
            r.tp_arrival(),
            f"tag @s add {r.in_tag}",
            "tag @s add mini.in_any",
            "title @s times 5 40 10",
            f"title @s title " + jtext({"text": r.label, "color": "gold", "bold": True}),
            f"title @s subtitle " + jtext({"text": "スタートパネルを右クリックで開始", "color": "white"}),
            snd("@s", "minecraft:entity.enderman.teleport", 0.7, 1.2),
        ])

    # ------------------------------------------------ 帰り
    dp.fn("tp/back", [
        "execute if entity @s[tag=mini.dr.alive] run function mini:dr/leave",
        "execute if entity @s[tag=mini.ic.alive] run function mini:ic/leave",
        "function mini:sys/find_ret",
        "execute if entity @e[type=marker,tag=mini.ret.sel] run function mini:sys/back_marker",
        "execute unless entity @e[type=marker,tag=mini.ret.sel] if entity @e[type=marker,tag=mini.home] "
        "run function mini:sys/back_home",
        "execute unless entity @e[type=marker,tag=mini.ret.sel] unless entity @e[type=marker,tag=mini.home] run "
        + msg("@s", {"text": "もどり先が見つかりません。OPの人が戻したい場所で ", "color": "yellow"},
              {"text": "/function mini:admin/set_return", "color": "aqua"},
              {"text": " を実行してください。", "color": "yellow"}),
        "tag @e[type=marker,tag=mini.ret.sel] remove mini.ret.sel",
    ])
    dp.fn("sys/back_marker", [
        "tp @s @e[type=marker,tag=mini.ret.sel,limit=1]",
        "execute as @e[type=marker,tag=mini.ret.sel] at @s unless entity @e[type=marker,tag=mini.ret,"
        "tag=!mini.ret.sel,distance=..24] unless entity @e[type=marker,tag=mini.home,distance=..24] "
        "run forceload remove ~ ~",
        "kill @e[type=marker,tag=mini.ret.sel]",
        "function mini:sys/restore_gm",
    ])
    dp.fn("sys/back_home", [
        "tp @s @e[type=marker,tag=mini.home,limit=1]",
        "function mini:sys/restore_gm",
    ])
    dp.fn("sys/restore_gm", [
        "execute if score @s mini.gm matches 0 run gamemode survival @s",
        "execute if score @s mini.gm matches 1 run gamemode creative @s",
        "execute if score @s mini.gm matches 2 run gamemode adventure @s",
        "execute if score @s mini.gm matches 3 run gamemode spectator @s",
        "scoreboard players reset @s mini.gm",
        "tag @s remove mini.in_any",
        snd("@s", "minecraft:entity.enderman.teleport", 0.7, 1.0),
    ])

    # ------------------------------------------------ 管理用
    dp.fn("admin/set_return", [
        "execute as @e[type=marker,tag=mini.home] at @s run forceload remove ~ ~",
        "kill @e[type=marker,tag=mini.home]",
        'summon marker ~ ~ ~ {Tags:["mini.home"]}',
        "execute as @e[type=marker,tag=mini.home] at @s run forceload add ~ ~",
        "execute if entity @s run data modify entity @e[type=marker,tag=mini.home,limit=1] Rotation set from entity @s Rotation",
        msg("@s", {"text": "ここを「もどる」の予備の行き先にしました。", "color": "green"}),
    ])

    # 建築：forceload → 読み込み待ち → 1tick に1パートずつ
    fl = []
    for r in rooms:
        x, y, z = r.o
        dx, dy, dz = r.size
        fl.append(f"execute in minecraft:overworld run forceload add {x} {z} {x + dx} {z + dz}")
    dp.fn("setup", [
        *fl,
        f"scoreboard players set #b.step {o} 0",
        f"scoreboard players set #b.wait {o} 0",
        "bossbar add mini:build \"建築中\"",
        "bossbar set mini:build color yellow",
        f"bossbar set mini:build max {len(build_parts)}",
        "bossbar set mini:build players @a",
        msg("@a", {"text": "部屋を建てています…（数秒かかります）", "color": "yellow"}),
        "schedule function mini:build/step 10t",
    ])
    checks = []
    for r in rooms:
        x, y, z = r.o
        dx, dy, dz = r.size
        for (a, b) in ((x, z), (x + dx, z + dz), (x, z + dz), (x + dx, z)):
            checks.append(f"if loaded {a} {y} {b}")
    dp.fn("build/step", [
        f"scoreboard players add #b.wait {o} 1",
        f"execute in minecraft:overworld {' '.join(checks)} run function mini:build/do",
        f"execute if score #b.step {o} matches ..{len(build_parts) - 1} if score #b.wait {o} matches ..400 "
        f"run schedule function mini:build/step 1t",
        f"execute if score #b.wait {o} matches 401.. run "
        + msg("@a", {"text": "読み込みが終わらず建築できませんでした。もう一度 /function mini:setup を試してください。",
                     "color": "red"}),
        f"execute if score #b.wait {o} matches 401.. run bossbar remove mini:build",
    ])
    do = []
    for i, (desc, cmds) in enumerate(build_parts):
        dp.fn(f"build/part_{i}", ["execute in minecraft:overworld run function mini:build/part_{i}_".format(i=i)])
        dp.fn(f"build/part_{i}_", cmds)
        do.append(f"execute if score #b.step {o} matches {i} run function mini:build/part_{i}")
    do += [
        f"scoreboard players add #b.step {o} 1",
        f"scoreboard players set #b.wait {o} 0",
        f"execute store result bossbar mini:build value run scoreboard players get #b.step {o}",
        f"execute if score #b.step {o} matches {len(build_parts)} run function mini:build/finish",
    ]
    dp.fn("build/do", do)
    dp.fn("build/finish", [
        "bossbar remove mini:build",
        f"scoreboard players set #built {o} 1",
        msg("@a", {"text": "完成しました！ ", "color": "green", "bold": True},
            {"text": "[メニュー]", "color": "aqua", "underlined": True,
             "clickEvent": {"action": "run_command", "value": "/trigger mini.go set 1"}}),
        msg("@a", {"text": "※ リソースパック「rufu_minigames_rp」を入れると鬼の3Dモデル・大きな文字・効果音が出ます。",
                   "color": "gray"}),
        snd("@a", "minecraft:ui.toast.challenge_complete", 0.8, 1.0),
    ])

    stop_all = [f"function mini:{r.key}/stop" for r in rooms]
    dp.fn("admin/stop_all", stop_all)
    un = [*stop_all, "kill @e[tag=mini]", "execute as @e[type=marker,tag=mini.ret] at @s run forceload remove ~ ~",
          "kill @e[type=marker,tag=mini.ret]", "execute as @e[type=marker,tag=mini.home] at @s run forceload remove ~ ~",
          "kill @e[type=marker,tag=mini.home]"]
    for r in rooms:
        x, y, z = r.o
        dx, dy, dz = r.size
        un.append(f"execute in minecraft:overworld run forceload remove {x} {z} {x + dx} {z + dz}")
        un.append(f"bossbar remove mini:{r.key}")
    for ob in [o, "mini.pid", "mini.gm", "mini.go", "mini.v", "mini.y", "mini.best"] + \
              [f"mini.{p}{a}" for p in "sc" for a in "xyzrp"]:
        un.append(f"scoreboard objectives remove {ob}")
    un.append('tellraw @s {"text":"ミニゲームのデータを消しました（ブロックはそのまま）。データパックを外してください。","color":"yellow"}')
    dp.fn("admin/uninstall", un)
