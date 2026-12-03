tag @s add mini.dr.p
tag @a[tag=mini.dr.p] add mini.dr.alive
tag @a[tag=mini.dr.p] add mini.playing
tag @a[tag=mini.dr.p] remove mini.dr.placed
scoreboard players set #dr.st mini 1
scoreboard players set #dr.t mini 0
scoreboard players set #dr.left mini 900
fill 20001 201 20013 20025 219 20013 barrier
fill 20001 201 20016 20025 203 20016 barrier
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tp @s 20007.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tp @s 20019.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tp @s 20010.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tp @s 20016.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tp @s 20004.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tp @s 20022.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tp @s 20013.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tp @s 20002.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tp @s 20024.5 201 20015.5 0 0
execute as @a[tag=mini.dr.p,tag=!mini.dr.placed,limit=1] run tag @s add mini.dr.placed
tp @a[tag=mini.dr.p,tag=!mini.dr.placed] 20013.5 201 20015.5 0 0
scoreboard players set #dr.ty mini 180
scoreboard players set #dr.ys mini 360
scoreboard players set #dr.tp mini 0
scoreboard players set #dr.ps mini 8
execute as @e[type=block_display,tag=mini.dr.pupil] run data merge entity @s {block_state:{Name:"minecraft:black_concrete"},brightness:{sky:15,block:0}}
execute as @e[type=block_display,tag=mini.dr.browL] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,0.0872f,0.9962f],right_rotation:[0f,0f,0f,1f],translation:[-1.1093f,4.5631f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute as @e[type=block_display,tag=mini.dr.browR] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,-0.0872f,0.9962f],right_rotation:[0f,0f,0f,1f],translation:[0.2229f,4.7194f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute as @e[type=block_display,tag=mini.dr.oni] run data merge entity @s {Glowing:0b}
execute as @e[type=block_display,tag=mini.dr.pupil] run data remove entity @s brightness
bossbar set mini:dr color yellow
bossbar set mini:dr value 900
bossbar set mini:dr name ["",{"text":"残り ","color":"white"},{"text":"45","color":"yellow","bold":true},{"text":" 秒","color":"white"}]
bossbar set mini:dr players @a[tag=mini.in_dr]
title @a[tag=mini.in_dr] times 0 22 4
