execute store result score @s mini.cx run data get entity @s Pos[0] 1000
scoreboard players operation @s mini.cx -= @s mini.sx
execute if score @s mini.cx matches ..-1 run scoreboard players operation @s mini.cx *= #-1 mini
execute if score @s mini.cx matches 61.. run tag @s add mini.dr.moved
execute store result score @s mini.cy run data get entity @s Pos[1] 1000
scoreboard players operation @s mini.cy -= @s mini.sy
execute if score @s mini.cy matches ..-1 run scoreboard players operation @s mini.cy *= #-1 mini
execute if score @s mini.cy matches 61.. run tag @s add mini.dr.moved
execute store result score @s mini.cz run data get entity @s Pos[2] 1000
scoreboard players operation @s mini.cz -= @s mini.sz
execute if score @s mini.cz matches ..-1 run scoreboard players operation @s mini.cz *= #-1 mini
execute if score @s mini.cz matches 61.. run tag @s add mini.dr.moved
execute store result score @s mini.cr run data get entity @s Rotation[0] 100
scoreboard players operation @s mini.cr -= @s mini.sr
execute if score @s mini.cr matches ..-1 run scoreboard players operation @s mini.cr *= #-1 mini
execute if score @s mini.cr matches 301.. run tag @s add mini.dr.moved
execute store result score @s mini.cp run data get entity @s Rotation[1] 100
scoreboard players operation @s mini.cp -= @s mini.sp
execute if score @s mini.cp matches ..-1 run scoreboard players operation @s mini.cp *= #-1 mini
execute if score @s mini.cp matches 301.. run tag @s add mini.dr.moved
execute if entity @s[tag=mini.dr.moved] run function mini:dr/caught
