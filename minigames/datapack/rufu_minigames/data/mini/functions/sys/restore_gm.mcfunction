execute if score @s mini.gm matches 0 run gamemode survival @s
execute if score @s mini.gm matches 1 run gamemode creative @s
execute if score @s mini.gm matches 2 run gamemode adventure @s
execute if score @s mini.gm matches 3 run gamemode spectator @s
scoreboard players reset @s mini.gm
tag @s remove mini.in_any
execute as @s at @s run playsound minecraft:entity.enderman.teleport master @s ~ ~ ~ 0.7 1.0
