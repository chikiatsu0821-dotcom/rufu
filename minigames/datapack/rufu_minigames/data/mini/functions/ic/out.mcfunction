tag @s remove mini.ic.alive
tag @s remove mini.playing
execute as @a[tag=mini.in_ic] at @s run playsound minecraft:entity.elder_guardian.curse master @s ~ ~ ~ 0.6 1.3
title @s times 0 40 10
title @s title {"text":"アウト！","color":"red","bold":true}
title @s subtitle {"text":"落ちた","color":"red"}
execute in minecraft:overworld run tp @s 20023.5 218 20246.5 180 0
