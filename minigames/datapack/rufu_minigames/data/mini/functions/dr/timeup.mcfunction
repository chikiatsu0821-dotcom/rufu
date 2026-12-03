scoreboard players set #dr.st mini 3
scoreboard players set #dr.t mini 0
title @a[tag=mini.in_dr] times 0 60 15
title @a[tag=mini.in_dr] title {"text":"","font":"mini:hud"}
title @a[tag=mini.in_dr] subtitle {"text":"時間切れ…鬼の勝ち！","color":"red"}
execute as @a[tag=mini.in_dr] at @s run playsound minecraft:entity.witch.celebrate master @s ~ ~ ~ 1 0.8
execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.bell.use master @s ~ ~ ~ 1 0.6
data merge entity @e[type=item_display,tag=mini.dr.oni,limit=1] {start_interpolation:0,interpolation_duration:4,transformation:{left_rotation:[0f,0.0000f,0f,1.0000f],right_rotation:[0f,0f,0f,1f],translation:[0f,3.0f,0f],scale:[6f,6f,6f]},item:{id:"minecraft:paper",Count:1b,tag:{CustomModelData:7102}},Glowing:1b}
bossbar set mini:dr name {"text":"TIME UP","color":"red","bold":true}
