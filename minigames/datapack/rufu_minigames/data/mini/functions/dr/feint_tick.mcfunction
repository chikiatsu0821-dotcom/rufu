execute if score #dr.fs mini matches 1 run scoreboard players set #dr.ty mini 110
execute if score #dr.fs mini matches 1 run scoreboard players set #dr.ys mini 24
execute if score #dr.fs mini matches 1 run scoreboard players set #dr.tp mini 0
execute if score #dr.fs mini matches 1 run scoreboard players set #dr.ps mini 8
execute if score #dr.fs mini matches 1 run execute as @a[tag=mini.in_dr] at @s run playsound minecraft:entity.player.attack.sweep master @s ~ ~ ~ 0.6 1.4
execute if score #dr.fs mini matches 6 run scoreboard players set #dr.ty mini 180
execute if score #dr.fs mini matches 6 run scoreboard players set #dr.ys mini 60
execute if score #dr.fs mini matches 6 run scoreboard players set #dr.tp mini 0
execute if score #dr.fs mini matches 6 run scoreboard players set #dr.ps mini 8
scoreboard players add #dr.fs mini 1
execute if score #dr.fs mini matches 8.. run scoreboard players set #dr.fs mini -100
