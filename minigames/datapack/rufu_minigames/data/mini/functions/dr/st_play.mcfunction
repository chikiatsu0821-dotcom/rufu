execute as @a[tag=mini.dr.alive][tag=!mini.in_dr] run function mini:dr/leave
scoreboard players remove #dr.left mini 1
execute store result bossbar mini:dr value run scoreboard players get #dr.left mini
scoreboard players operation #dr.r mini = #dr.left mini
scoreboard players operation #dr.r mini %= #20 mini
execute if score #dr.r mini matches 0 run function mini:dr/sec
execute if score #dr.ph mini matches 1 run function mini:dr/chant_tick
execute if score #dr.ph mini matches 2 run function mini:dr/turn_tick
execute if score #dr.ph mini matches 3 run function mini:dr/watch_tick
execute if score #dr.ph mini matches 4 run function mini:dr/back_tick
scoreboard players add #dr.pt mini 1
execute as @e[type=interaction,tag=mini.dr.hit] if data entity @s attack run function mini:dr/hit
execute as @e[type=interaction,tag=mini.dr.hit] if data entity @s interaction run function mini:dr/hit
execute if score #dr.st mini matches 2 unless entity @a[tag=mini.dr.alive] run function mini:dr/lose_all
execute if score #dr.st mini matches 2 if score #dr.left mini matches ..0 run function mini:dr/timeup
