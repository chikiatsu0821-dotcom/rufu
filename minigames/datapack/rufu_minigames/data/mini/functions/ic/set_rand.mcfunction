execute as @e[type=marker,tag=mini.rng.icC,sort=random,limit=1] run scoreboard players operation #ic.c mini = @s mini.v
execute if score #ic.c mini = #ic.tgt mini run scoreboard players add #ic.c mini 1
scoreboard players operation #ic.c mini %= #16 mini
scoreboard players operation @s mini.v = #ic.c mini
