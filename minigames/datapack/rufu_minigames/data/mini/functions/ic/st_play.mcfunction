execute as @a[tag=mini.ic.alive][tag=!mini.in_ic] run function mini:ic/leave
execute as @a[tag=mini.ic.alive] store result score @s mini.y run data get entity @s Pos[1] 100
execute as @a[tag=mini.ic.alive][scores={mini.y=..21450}] run function mini:ic/out
execute if score #ic.ph mini matches 1 run function mini:ic/prep_tick
execute if score #ic.ph mini matches 2 run function mini:ic/show_tick
execute if score #ic.ph mini matches 3 run function mini:ic/drop_tick
scoreboard players add #ic.pt mini 1
execute if score #ic.st mini matches 2 unless entity @a[tag=mini.ic.alive] run function mini:ic/lose_all
