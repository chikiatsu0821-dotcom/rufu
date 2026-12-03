scoreboard players set #ic.st mini 3
scoreboard players set #ic.t mini 0
title @a[tag=mini.in_ic] times 0 60 15
title @a[tag=mini.in_ic] title {"text":"FAILED","color":"red","bold":true}
title @a[tag=mini.in_ic] subtitle ["",{"text":"ラウンド ","color":"red"},{"score":{"name":"#ic.r","objective":"mini"},"color":"yellow"},{"text":" で落下","color":"red"}]
execute as @a[tag=mini.in_ic] at @s run playsound minecraft:entity.wither.death master @s ~ ~ ~ 0.5 1.4
execute as @e[type=text_display,tag=mini.ic.screen] run data merge entity @s {text:'{"text":"GAME OVER","color":"red","bold":true}'}
bossbar set mini:ic color red
bossbar set mini:ic name {"text":"FAILED","color":"red","bold":true}
