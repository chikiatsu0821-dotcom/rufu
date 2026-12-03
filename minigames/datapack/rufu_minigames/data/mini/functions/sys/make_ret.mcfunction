summon marker ~ ~ ~ {Tags:["mini.ret","mini.ret.new"]}
scoreboard players operation @e[type=marker,tag=mini.ret.new] mini.pid = #me mini
data modify entity @e[type=marker,tag=mini.ret.new,limit=1] Rotation set from entity @s Rotation
forceload add ~ ~
execute store result score @s mini.gm run data get entity @s playerGameType
tag @e[type=marker,tag=mini.ret.new] remove mini.ret.new
