scoreboard players set #dr.ph mini 3
scoreboard players set #dr.pt mini -1
execute as @e[type=marker,tag=mini.rng.drW,sort=random,limit=1] run scoreboard players operation #dr.wd mini = @s mini.v
execute as @a[tag=mini.dr.alive] run function mini:dr/snap
execute as @e[type=block_display,tag=mini.dr.pupil] run data merge entity @s {block_state:{Name:"minecraft:redstone_block"},brightness:{sky:15,block:15}}
execute as @e[type=block_display,tag=mini.dr.browL] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,-0.2164f,0.9763f],right_rotation:[0f,0f,0f,1f],translation:[-1.1216f,4.8377f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute as @e[type=block_display,tag=mini.dr.browR] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,0.2164f,0.9763f],right_rotation:[0f,0f,0f,1f],translation:[0.306f,4.4573f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute as @e[type=block_display,tag=mini.dr.oni] run data merge entity @s {Glowing:1b}
execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.note_block.hat master @s ~ ~ ~ 1 1
title @a[tag=mini.in_dr] title {"text":"動くな！","color":"red","bold":true}
title @a[tag=mini.in_dr] subtitle {"text":"動くな！","color":"red","bold":true}
