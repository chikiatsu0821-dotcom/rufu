scoreboard players enable @a mini.go
execute as @a[scores={mini.go=1..}] run function mini:sys/go
tag @a remove mini.in_any
tag @a remove mini.in_dr
execute in minecraft:overworld run tag @a[x=20000,y=200,z=20000,dx=26,dy=22,dz=80] add mini.in_dr
tag @a[tag=mini.in_dr] add mini.in_any
tag @a remove mini.in_ic
execute in minecraft:overworld run tag @a[x=20000,y=200,z=20200,dx=46,dy=34,dz=52] add mini.in_ic
tag @a[tag=mini.in_ic] add mini.in_any
scoreboard players add #gt mini 1
execute if score #gt mini matches 40.. run function mini:sys/slow
execute if entity @a[tag=mini.in_dr] run function mini:dr/tick_room
execute if score #dr.st mini matches 1.. run function mini:dr/tick
execute if entity @a[tag=mini.in_ic] run function mini:ic/tick_room
execute if score #ic.st mini matches 1.. run function mini:ic/tick
