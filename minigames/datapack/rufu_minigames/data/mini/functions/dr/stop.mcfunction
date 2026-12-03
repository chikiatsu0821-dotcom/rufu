scoreboard players set #dr.st mini 0
scoreboard players set #dr.ph mini 0
execute as @a[tag=mini.dr.p,tag=mini.in_dr] run tp @s 20013.5 201 20005.5 0 0
tag @a remove mini.dr.alive
tag @a remove mini.dr.winner
tag @a remove mini.dr.moved
tag @a[tag=mini.dr.p] remove mini.playing
tag @a remove mini.dr.p
execute in minecraft:overworld if loaded 20001 201 20013 run fill 20001 201 20013 20025 219 20013 air replace barrier
execute in minecraft:overworld if loaded 20001 201 20016 run fill 20001 201 20016 20025 203 20016 air replace barrier
scoreboard players set #dr.ty mini 180
scoreboard players set #dr.ys mini 360
scoreboard players set #dr.tp mini 0
scoreboard players set #dr.ps mini 8
execute in minecraft:overworld if loaded 20013 202 20072 run execute as @e[type=block_display,tag=mini.dr.pupil] run data merge entity @s {block_state:{Name:"minecraft:black_concrete"},brightness:{sky:15,block:0}}
execute in minecraft:overworld if loaded 20013 202 20072 run execute as @e[type=block_display,tag=mini.dr.browL] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,0.0872f,0.9962f],right_rotation:[0f,0f,0f,1f],translation:[-1.1093f,4.5631f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute in minecraft:overworld if loaded 20013 202 20072 run execute as @e[type=block_display,tag=mini.dr.browR] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,-0.0872f,0.9962f],right_rotation:[0f,0f,0f,1f],translation:[0.2229f,4.7194f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute in minecraft:overworld if loaded 20013 202 20072 run execute as @e[type=block_display,tag=mini.dr.oni] run data merge entity @s {Glowing:0b}
execute in minecraft:overworld if loaded 20013 202 20072 run execute as @e[type=block_display,tag=mini.dr.pupil] run data remove entity @s brightness
bossbar set mini:dr players
