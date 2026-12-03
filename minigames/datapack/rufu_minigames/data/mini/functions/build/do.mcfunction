execute if score #b.step mini matches 0 run function mini:build/part_0
execute if score #b.step mini matches 1 run function mini:build/part_1
execute if score #b.step mini matches 2 run function mini:build/part_2
execute if score #b.step mini matches 3 run function mini:build/part_3
execute if score #b.step mini matches 4 run function mini:build/part_4
execute if score #b.step mini matches 5 run function mini:build/part_5
execute if score #b.step mini matches 6 run function mini:build/part_6
execute if score #b.step mini matches 7 run function mini:build/part_7
execute if score #b.step mini matches 8 run function mini:build/part_8
scoreboard players add #b.step mini 1
scoreboard players set #b.wait mini 0
execute store result bossbar mini:build value run scoreboard players get #b.step mini
execute if score #b.step mini matches 9 run function mini:build/finish
