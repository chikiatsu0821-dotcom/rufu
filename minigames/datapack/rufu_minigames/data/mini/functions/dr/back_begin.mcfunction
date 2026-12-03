scoreboard players set #dr.ph mini 4
scoreboard players set #dr.pt mini -1
data merge entity @e[type=item_display,tag=mini.dr.oni,limit=1] {start_interpolation:0,interpolation_duration:6,transformation:{left_rotation:[0f,1.0000f,0f,0.0000f],right_rotation:[0f,0f,0f,1f],translation:[0f,3.0f,0f],scale:[6f,6f,6f]},item:{id:"minecraft:paper",Count:1b,tag:{CustomModelData:7101}},Glowing:0b}
execute as @a[tag=mini.in_dr] at @s run playsound mini:turn master @s ~ ~ ~ 0.8 0.8
title @a[tag=mini.in_dr] title {"text":""}
title @a[tag=mini.in_dr] subtitle {"text":"…","color":"gray"}
