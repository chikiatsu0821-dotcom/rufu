scoreboard players set #dr.ph mini 2
scoreboard players set #dr.pt mini -1
scoreboard players set #dr.ty mini 0
scoreboard players set #dr.ys mini 36
scoreboard players set #dr.tp mini 0
scoreboard players set #dr.ps mini 8
execute as @a[tag=mini.in_dr] at @s run playsound minecraft:entity.player.attack.sweep master @s ~ ~ ~ 1 1
execute if score #dr.stop mini matches ..9 run execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.note_block.basedrum master @s ~ ~ ~ 1 1.3
execute if score #dr.stop mini matches ..9 run title @a[tag=mini.in_dr] subtitle ["",{"text":"だるまさ","color":"#ffb347","bold":true},{"text":"…！？","color":"red","bold":true}]
bossbar set mini:dr color red
