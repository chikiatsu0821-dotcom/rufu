scoreboard players set #dr.st mini 3
scoreboard players set #dr.t mini 0
title @a[tag=mini.in_dr] times 0 60 15
title @a[tag=mini.in_dr] title {"text":"TIME UP","color":"red","bold":true}
title @a[tag=mini.in_dr] subtitle {"text":"時間切れ","color":"red"}
execute as @a[tag=mini.in_dr] at @s run playsound minecraft:entity.witch.celebrate master @s ~ ~ ~ 1 0.8
execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.bell.use master @s ~ ~ ~ 1 0.6
scoreboard players set #dr.ty mini 0
scoreboard players set #dr.ys mini 45
scoreboard players set #dr.tp mini 0
scoreboard players set #dr.ps mini 8
execute as @e[type=block_display,tag=mini.dr.pupil] run data merge entity @s {block_state:{Name:"minecraft:redstone_block"},brightness:{sky:15,block:15}}
execute as @e[type=block_display,tag=mini.dr.browL] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,-0.2164f,0.9763f],right_rotation:[0f,0f,0f,1f],translation:[-1.1216f,4.8377f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute as @e[type=block_display,tag=mini.dr.browR] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,0.2164f,0.9763f],right_rotation:[0f,0f,0f,1f],translation:[0.306f,4.4573f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute as @e[type=block_display,tag=mini.dr.oni] run data merge entity @s {Glowing:1b}
bossbar set mini:dr name {"text":"TIME UP","color":"red","bold":true}
