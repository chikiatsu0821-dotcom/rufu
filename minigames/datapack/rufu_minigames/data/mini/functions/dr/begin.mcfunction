tag @a[tag=mini.in_dr][gamemode=!spectator] add mini.dr.p
tag @a[tag=mini.dr.p] add mini.dr.alive
tag @a[tag=mini.dr.p] add mini.playing
tag @a[tag=mini.dr.p] remove mini.dr.placed
scoreboard players set #dr.st mini 1
scoreboard players set #dr.t mini 0
scoreboard players set #dr.left mini 900
fill 20001 201 20013 20025 219 20013 barrier
fill 20001 201 20016 20025 203 20016 barrier
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tp @s 20007.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tp @s 20019.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tp @s 20010.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tp @s 20016.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tp @s 20004.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tp @s 20022.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tp @s 20013.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tp @s 20002.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tp @s 20024.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p][tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
tp @a[tag=mini.dr.p][tag=!mini.dr.placed] 20013.5 201 20015.5 0 0
data merge entity @e[type=item_display,tag=mini.dr.oni,limit=1] {start_interpolation:0,interpolation_duration:1,transformation:{left_rotation:[0f,1.0000f,0f,0.0000f],right_rotation:[0f,0f,0f,1f],translation:[0f,3.0f,0f],scale:[6f,6f,6f]},item:{id:"minecraft:paper",Count:1b,tag:{CustomModelData:7101}},Glowing:0b}
bossbar set mini:dr color yellow
bossbar set mini:dr value 900
bossbar set mini:dr name ["",{"text":"残り ","color":"white"},{"text":"45","color":"yellow","bold":true},{"text":" 秒","color":"white"}]
bossbar set mini:dr players @a[tag=mini.in_dr]
title @a[tag=mini.in_dr] times 0 22 4
tellraw @a[tag=mini.in_dr] ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"だるまさんがころんだ スタート！ 参加: ","color":"white"},{"selector":"@a[tag=mini.dr.p]","color":"yellow"}]
