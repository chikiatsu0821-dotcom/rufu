scoreboard players set #ic.ph mini 2
scoreboard players set #ic.pt mini -1
title @a[tag=mini.in_ic] times 0 60 4
function mini:ic/col/show
execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.chime master @s ~ ~ ~ 1 1
execute store result bossbar mini:ic max run scoreboard players get #ic.move mini
execute if score #ic.rev mini matches 0 run bossbar set mini:ic color green
execute if score #ic.rev mini matches 1 run bossbar set mini:ic color red
bossbar set mini:ic name {"text":"いそげ！","color":"white","bold":true}
