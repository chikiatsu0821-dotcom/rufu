execute if score #dr.fs mini matches 1 run data merge entity @e[type=item_display,tag=mini.dr.oni,limit=1] {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0.8192f,0f,0.5736f],right_rotation:[0f,0f,0f,1f],translation:[0f,3.0f,0f],scale:[6f,6f,6f]},item:{id:"minecraft:paper",Count:1b,tag:{CustomModelData:7101}},Glowing:0b}
execute if score #dr.fs mini matches 1 run execute as @a[tag=mini.in_dr] at @s run playsound mini:turn master @s ~ ~ ~ 0.6 1.4
execute if score #dr.fs mini matches 6 run data merge entity @e[type=item_display,tag=mini.dr.oni,limit=1] {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,1.0000f,0f,0.0000f],right_rotation:[0f,0f,0f,1f],translation:[0f,3.0f,0f],scale:[6f,6f,6f]},item:{id:"minecraft:paper",Count:1b,tag:{CustomModelData:7101}},Glowing:0b}
scoreboard players add #dr.fs mini 1
execute if score #dr.fs mini matches 8.. run scoreboard players set #dr.fs mini -100
