scoreboard players set #dr.st mini 0
scoreboard players set #dr.ph mini 0
execute as @a[tag=mini.dr.p][tag=mini.in_dr] run tp @s 20013.5 201 20005.5 0 0
tag @a remove mini.dr.alive
tag @a remove mini.dr.winner
tag @a remove mini.dr.moved
tag @a[tag=mini.dr.p] remove mini.playing
tag @a remove mini.dr.p
execute in minecraft:overworld if loaded 20001 201 20013 run fill 20001 201 20013 20025 219 20013 air replace barrier
execute in minecraft:overworld if loaded 20001 201 20016 run fill 20001 201 20016 20025 203 20016 air replace barrier
execute in minecraft:overworld if loaded 20013 202 20072 run data merge entity @e[type=item_display,tag=mini.dr.oni,limit=1] {start_interpolation:0,interpolation_duration:10,transformation:{left_rotation:[0f,1.0000f,0f,0.0000f],right_rotation:[0f,0f,0f,1f],translation:[0f,3.0f,0f],scale:[6f,6f,6f]},item:{id:"minecraft:paper",Count:1b,tag:{CustomModelData:7101}},Glowing:0b}
bossbar set mini:dr players
