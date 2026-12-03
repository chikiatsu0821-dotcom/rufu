scoreboard players set #ic.st mini 0
scoreboard players set #ic.ph mini 0
execute as @a[tag=mini.ic.p][tag=mini.in_ic] run function mini:ic/to_deck
tag @a remove mini.ic.alive
tag @a[tag=mini.ic.p] remove mini.playing
tag @a remove mini.ic.p
execute in minecraft:overworld if loaded 20023 214 20220 if entity @e[type=marker,tag=mini.ic.tile] run function mini:ic/reset_floor
bossbar set mini:ic players
