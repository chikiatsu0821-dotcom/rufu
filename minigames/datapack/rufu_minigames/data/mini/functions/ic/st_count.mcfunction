execute if score #ic.t mini matches 0 run title @a[tag=mini.in_ic] title {"text":"3","color":"yellow","bold":true}
execute if score #ic.t mini matches 0 run title @a[tag=mini.in_ic] subtitle {"text":"出た色に乗れ","color":"white"}
execute if score #ic.t mini matches 0 run execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.bit master @s ~ ~ ~ 1 1
execute if score #ic.t mini matches 0 run execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.hat master @s ~ ~ ~ 1 1
execute if score #ic.t mini matches 20 run title @a[tag=mini.in_ic] title {"text":"2","color":"yellow","bold":true}
execute if score #ic.t mini matches 20 run title @a[tag=mini.in_ic] subtitle {"text":"出た色に乗れ","color":"white"}
execute if score #ic.t mini matches 20 run execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.bit master @s ~ ~ ~ 1 1
execute if score #ic.t mini matches 20 run execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.hat master @s ~ ~ ~ 1 1
execute if score #ic.t mini matches 40 run title @a[tag=mini.in_ic] title {"text":"1","color":"yellow","bold":true}
execute if score #ic.t mini matches 40 run title @a[tag=mini.in_ic] subtitle {"text":"出た色に乗れ","color":"white"}
execute if score #ic.t mini matches 40 run execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.bit master @s ~ ~ ~ 1 1
execute if score #ic.t mini matches 40 run execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.hat master @s ~ ~ ~ 1 1
execute if score #ic.t mini matches 60 run title @a[tag=mini.in_ic] title {"text":"GO!","color":"green","bold":true}
execute if score #ic.t mini matches 60 run title @a[tag=mini.in_ic] subtitle {"text":""}
execute if score #ic.t mini matches 60 run execute as @a[tag=mini.in_ic] at @s run playsound minecraft:entity.firework_rocket.launch master @s ~ ~ ~ 1 1
execute if score #ic.t mini matches 60 run execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.bit master @s ~ ~ ~ 1 2
execute if score #ic.t mini matches 60 run scoreboard players set #ic.st mini 2
execute if score #ic.t mini matches 60 run scoreboard players set #ic.r mini 1
execute if score #ic.t mini matches 60 run function mini:ic/prep_begin
scoreboard players add #ic.t mini 1
