execute as @e[type=item_display,tag=mini.dr.oni,limit=1] store result score #dr.yaw mini run data get entity @s Rotation[0]
execute if score #dr.yaw mini matches 0 as @e[type=item_display,tag=mini.dr.oni,limit=1] run data merge entity @s {Rotation:[180f,0f]}
execute unless score #dr.yaw mini matches 0 as @e[type=item_display,tag=mini.dr.oni,limit=1] run data merge entity @s {Rotation:[0f,0f]}
tellraw @s {"text":"鬼の向きを反転しました。","color":"yellow"}
