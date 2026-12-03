scoreboard players operation #ic.rem mini = #ic.move mini
scoreboard players operation #ic.rem mini -= #ic.pt mini
execute store result bossbar mini:ic value run scoreboard players get #ic.rem mini
scoreboard players operation #ic.m mini = #ic.pt mini
scoreboard players operation #ic.m mini %= #5 mini
execute if score #ic.m mini matches 0 if score #ic.rem mini matches 11.. run execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.hat master @s ~ ~ ~ 0.8 1
execute if score #ic.m mini matches 0 if score #ic.rem mini matches ..10 run execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.hat master @s ~ ~ ~ 1 1.6
execute if score #ic.pt mini >= #ic.move mini run function mini:ic/drop_begin
