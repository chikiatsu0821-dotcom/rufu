scoreboard players set #dr.ph mini 3
scoreboard players set #dr.pt mini -1
execute as @e[type=marker,tag=mini.rng.drW,sort=random,limit=1] run scoreboard players operation #dr.wd mini = @s mini.v
execute as @a[tag=mini.dr.alive] run function mini:dr/snap
data merge entity @e[type=item_display,tag=mini.dr.oni,limit=1] {start_interpolation:0,interpolation_duration:0,transformation:{left_rotation:[0f,0.0000f,0f,1.0000f],right_rotation:[0f,0f,0f,1f],translation:[0f,3.0f,0f],scale:[6f,6f,6f]},item:{id:"minecraft:paper",Count:1b,tag:{CustomModelData:7102}},Glowing:1b}
execute as @a[tag=mini.in_dr] at @s run playsound mini:ka master @s ~ ~ ~ 1 1
title @a[tag=mini.in_dr] title {"text":"","font":"mini:hud"}
title @a[tag=mini.in_dr] subtitle {"text":"動くな…！","color":"red","bold":true}
