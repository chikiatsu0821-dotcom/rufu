execute if score #dr.t mini matches 0 run title @a[tag=mini.in_dr] title {"text":"3","color":"yellow","bold":true}
execute if score #dr.t mini matches 0 run title @a[tag=mini.in_dr] subtitle {"text":"鬼にタッチ！","color":"white"}
execute if score #dr.t mini matches 0 run execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.note_block.basedrum master @s ~ ~ ~ 1 1.2
execute if score #dr.t mini matches 0 run execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.note_block.hat master @s ~ ~ ~ 1 0.8
execute if score #dr.t mini matches 20 run title @a[tag=mini.in_dr] title {"text":"2","color":"yellow","bold":true}
execute if score #dr.t mini matches 20 run title @a[tag=mini.in_dr] subtitle {"text":"鬼にタッチ！","color":"white"}
execute if score #dr.t mini matches 20 run execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.note_block.basedrum master @s ~ ~ ~ 1 1.2
execute if score #dr.t mini matches 20 run execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.note_block.hat master @s ~ ~ ~ 1 0.9
execute if score #dr.t mini matches 40 run title @a[tag=mini.in_dr] title {"text":"1","color":"yellow","bold":true}
execute if score #dr.t mini matches 40 run title @a[tag=mini.in_dr] subtitle {"text":"鬼にタッチ！","color":"white"}
execute if score #dr.t mini matches 40 run execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.note_block.basedrum master @s ~ ~ ~ 1 1.2
execute if score #dr.t mini matches 40 run execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.note_block.hat master @s ~ ~ ~ 1 1.0
execute if score #dr.t mini matches 60 run title @a[tag=mini.in_dr] title {"text":"GO!","color":"green","bold":true}
execute if score #dr.t mini matches 60 run title @a[tag=mini.in_dr] subtitle {"text":""}
execute if score #dr.t mini matches 60 run execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.note_block.basedrum master @s ~ ~ ~ 1 1
execute if score #dr.t mini matches 60 run execute as @a[tag=mini.in_dr] at @s run playsound minecraft:entity.firework_rocket.launch master @s ~ ~ ~ 1 1
execute if score #dr.t mini matches 60 run fill 20001 201 20016 20025 203 20016 air replace barrier
execute if score #dr.t mini matches 60 run scoreboard players set #dr.st mini 2
execute if score #dr.t mini matches 60 run function mini:dr/chant_begin
scoreboard players add #dr.t mini 1
