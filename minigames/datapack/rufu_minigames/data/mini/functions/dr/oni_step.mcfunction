scoreboard players operation #dr.d mini = #dr.ty mini
scoreboard players operation #dr.d mini -= #dr.yaw mini
scoreboard players operation #dr.nd mini = #dr.ys mini
scoreboard players operation #dr.nd mini *= #-1 mini
execute if score #dr.d mini > #dr.ys mini run scoreboard players operation #dr.yaw mini += #dr.ys mini
execute if score #dr.d mini < #dr.nd mini run scoreboard players operation #dr.yaw mini -= #dr.ys mini
execute if score #dr.d mini <= #dr.ys mini if score #dr.d mini >= #dr.nd mini run scoreboard players operation #dr.yaw mini = #dr.ty mini
scoreboard players operation #dr.d mini = #dr.tp mini
scoreboard players operation #dr.d mini -= #dr.pit mini
scoreboard players operation #dr.nd mini = #dr.ps mini
scoreboard players operation #dr.nd mini *= #-1 mini
execute if score #dr.d mini > #dr.ps mini run scoreboard players operation #dr.pit mini += #dr.ps mini
execute if score #dr.d mini < #dr.nd mini run scoreboard players operation #dr.pit mini -= #dr.ps mini
execute if score #dr.d mini <= #dr.ps mini if score #dr.d mini >= #dr.nd mini run scoreboard players operation #dr.pit mini = #dr.tp mini
execute as @e[type=block_display,tag=mini.dr.oni] store result entity @s Rotation[0] float 1 run scoreboard players get #dr.yaw mini
execute as @e[type=block_display,tag=mini.dr.oni] store result entity @s Rotation[1] float 1 run scoreboard players get #dr.pit mini
