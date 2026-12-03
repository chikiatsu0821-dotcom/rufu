tag @a[tag=mini.in_ic][gamemode=!spectator] add mini.ic.p
tag @a[tag=mini.ic.p] add mini.ic.alive
tag @a[tag=mini.ic.p] add mini.playing
scoreboard players set #ic.st mini 1
scoreboard players set #ic.t mini 0
scoreboard players set #ic.r mini 0
scoreboard players set #ic.rev mini 0
function mini:ic/pick_tgt
function mini:ic/paint_idle
function mini:ic/col/neutral
spreadplayers 20023.5 20220.5 2 8 under 217 false @a[tag=mini.ic.p]
execute as @e[type=text_display,tag=mini.ic.screen] run data merge entity @s {text:'{"text":"READY?","color":"white","bold":true}'}
bossbar set mini:ic color white
bossbar set mini:ic name {"text":"色床サバイバル","color":"aqua","bold":true}
bossbar set mini:ic max 60
bossbar set mini:ic value 60
bossbar set mini:ic players @a[tag=mini.in_ic]
title @a[tag=mini.in_ic] times 0 22 4
tellraw @a[tag=mini.in_ic] ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"色床サバイバル スタート！ 参加: ","color":"white"},{"selector":"@a[tag=mini.ic.p]","color":"yellow"}]
