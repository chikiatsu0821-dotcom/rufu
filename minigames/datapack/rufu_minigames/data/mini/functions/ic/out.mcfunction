tag @s remove mini.ic.alive
tag @s remove mini.playing
execute as @a[tag=mini.in_ic] at @s run playsound mini:caught master @s ~ ~ ~ 0.6 1.3
title @s times 0 40 10
title @s title {"text":"","font":"mini:hud"}
title @s subtitle {"text":"床が消えた！","color":"red"}
tellraw @a[tag=mini.in_ic] ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"selector":"@s","color":"yellow"},{"text":" 落下！","color":"red","bold":true}]
execute in minecraft:overworld run tp @s 20023.5 218 20246.5 180 0
