execute in minecraft:overworld run forceload add 20000 20000 20026 20080
execute in minecraft:overworld run forceload add 20000 20200 20046 20252
scoreboard players set #b.step mini 0
scoreboard players set #b.wait mini 0
bossbar add mini:build "建築中"
bossbar set mini:build color yellow
bossbar set mini:build max 16
bossbar set mini:build players @a
tellraw @a ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"部屋を建てています…（数秒かかります）","color":"yellow"}]
schedule function mini:build/step 10t
