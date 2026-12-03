scoreboard players set #dr.ph mini 1
scoreboard players set #dr.pt mini 0
scoreboard players set #dr.idx mini 0
scoreboard players set #dr.fs mini 0
execute as @e[type=marker,tag=mini.rng.drT,sort=random,limit=1] run scoreboard players operation #dr.T mini = @s mini.v
execute as @e[type=marker,tag=mini.rng.drS,sort=random,limit=1] run scoreboard players operation #dr.stop mini = @s mini.v
execute as @e[type=marker,tag=mini.rng.drF,sort=random,limit=1] run scoreboard players operation #dr.feint mini = @s mini.v
execute if score #dr.T mini matches ..19 run scoreboard players set #dr.feint mini 0
execute if score #dr.stop mini matches ..9 run scoreboard players set #dr.feint mini 0
bossbar set mini:dr color green
execute if score #dr.left mini matches ..200 run bossbar set mini:dr color red
