scoreboard players set #ic.ph mini 3
scoreboard players set #ic.pt mini -1
tag @e[type=marker,tag=mini.ic.tile] remove mini.ic.safe
execute if score #ic.rev mini matches 0 as @e[type=marker,tag=mini.ic.tile] if score @s mini.v = #ic.tgt mini run tag @s add mini.ic.safe
execute if score #ic.rev mini matches 1 as @e[type=marker,tag=mini.ic.tile] unless score @s mini.v = #ic.tgt mini run tag @s add mini.ic.safe
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=0}] at @s run particle minecraft:block minecraft:white_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=1}] at @s run particle minecraft:block minecraft:orange_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=2}] at @s run particle minecraft:block minecraft:magenta_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=3}] at @s run particle minecraft:block minecraft:light_blue_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=4}] at @s run particle minecraft:block minecraft:yellow_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=5}] at @s run particle minecraft:block minecraft:lime_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=6}] at @s run particle minecraft:block minecraft:pink_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=7}] at @s run particle minecraft:block minecraft:gray_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=8}] at @s run particle minecraft:block minecraft:light_gray_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=9}] at @s run particle minecraft:block minecraft:cyan_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=10}] at @s run particle minecraft:block minecraft:purple_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=11}] at @s run particle minecraft:block minecraft:blue_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=12}] at @s run particle minecraft:block minecraft:brown_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=13}] at @s run particle minecraft:block minecraft:green_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=14}] at @s run particle minecraft:block minecraft:red_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe,scores={mini.v=15}] at @s run particle minecraft:block minecraft:black_concrete ~ ~0.6 ~ 0.9 0.1 0.9 0 25 force @a[tag=mini.in_ic]
execute as @e[type=marker,tag=mini.ic.tile,tag=!mini.ic.safe] at @s run fill ~-1 ~ ~-1 ~1 ~ ~1 minecraft:air
execute as @a[tag=mini.in_ic] at @s run playsound minecraft:entity.generic.explode master @s ~ ~ ~ 1 1
execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.glass.break master @s ~ ~ ~ 0.6 0.7
bossbar set mini:ic value 0
