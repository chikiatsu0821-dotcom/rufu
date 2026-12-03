tag @s remove mini.dr.moved
tag @s remove mini.dr.alive
tag @s remove mini.playing
execute at @s run particle minecraft:large_smoke ~ ~1 ~ 0.3 0.6 0.3 0.02 40 force @a[tag=mini.in_dr]
execute at @s run particle minecraft:angry_villager ~ ~2 ~ 0.4 0.3 0.4 0 6 force @a[tag=mini.in_dr]
execute as @a[tag=mini.in_dr] at @s run playsound minecraft:entity.elder_guardian.curse master @s ~ ~ ~ 1 1
title @s times 0 40 10
title @s title {"text":"アウト！","color":"red","bold":true}
title @s subtitle {"text":"動いた！","color":"red"}
tp @s 20013.5 201 20006.5 0 0
