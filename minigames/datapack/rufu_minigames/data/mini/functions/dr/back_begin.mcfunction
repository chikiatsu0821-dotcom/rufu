scoreboard players set #dr.ph mini 4
scoreboard players set #dr.pt mini -1
scoreboard players set #dr.ty mini 180
scoreboard players set #dr.ys mini 30
scoreboard players set #dr.tp mini 0
scoreboard players set #dr.ps mini 8
execute as @e[type=block_display,tag=mini.dr.pupil] run data merge entity @s {block_state:{Name:"minecraft:black_concrete"},brightness:{sky:15,block:0}}
execute as @e[type=block_display,tag=mini.dr.browL] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,0.0872f,0.9962f],right_rotation:[0f,0f,0f,1f],translation:[-1.1093f,4.5631f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute as @e[type=block_display,tag=mini.dr.browR] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,-0.0872f,0.9962f],right_rotation:[0f,0f,0f,1f],translation:[0.2229f,4.7194f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute as @e[type=block_display,tag=mini.dr.oni] run data merge entity @s {Glowing:0b}
execute as @e[type=block_display,tag=mini.dr.pupil] run data remove entity @s brightness
execute as @a[tag=mini.in_dr] at @s run playsound minecraft:entity.player.attack.sweep master @s ~ ~ ~ 0.8 0.8
title @a[tag=mini.in_dr] title {"text":""}
title @a[tag=mini.in_dr] subtitle {"text":"…","color":"gray"}
