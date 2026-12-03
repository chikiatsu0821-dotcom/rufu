execute as @e[type=marker,tag=mini.home] at @s run forceload remove ~ ~
kill @e[type=marker,tag=mini.home]
summon marker ~ ~ ~ {Tags:["mini.home"]}
execute as @e[type=marker,tag=mini.home] at @s run forceload add ~ ~
execute if entity @s run data modify entity @e[type=marker,tag=mini.home,limit=1] Rotation set from entity @s Rotation
tellraw @s ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"ここを「もどる」の予備の行き先にしました。","color":"green"}]
