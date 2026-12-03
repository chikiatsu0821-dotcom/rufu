scoreboard players operation #ic.prev mini = #ic.tgt mini
execute as @e[type=marker,tag=mini.rng.icC,sort=random,limit=1] run scoreboard players operation #ic.tgt mini = @s mini.v
execute if score #ic.tgt mini = #ic.prev mini run scoreboard players add #ic.tgt mini 5
scoreboard players operation #ic.tgt mini %= #16 mini
