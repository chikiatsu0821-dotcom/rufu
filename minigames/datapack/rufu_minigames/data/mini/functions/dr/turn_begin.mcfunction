scoreboard players set #dr.ph mini 2
scoreboard players set #dr.pt mini -1
data merge entity @e[type=item_display,tag=mini.dr.oni,limit=1] {start_interpolation:0,interpolation_duration:5,transformation:{left_rotation:[0f,0.0000f,0f,1.0000f],right_rotation:[0f,0f,0f,1f],translation:[0f,3.0f,0f],scale:[6f,6f,6f]},item:{id:"minecraft:paper",Count:1b,tag:{CustomModelData:7101}},Glowing:0b}
execute as @a[tag=mini.in_dr] at @s run playsound mini:turn master @s ~ ~ ~ 1 1
execute if score #dr.stop mini matches ..9 run execute as @a[tag=mini.in_dr] at @s run playsound mini:don_big master @s ~ ~ ~ 1 1.3
execute if score #dr.stop mini matches ..9 run title @a[tag=mini.in_dr] subtitle ["",{"text":"だるまさ","color":"#ffb347","bold":true},{"text":"…！？","color":"red","bold":true}]
bossbar set mini:dr color red
