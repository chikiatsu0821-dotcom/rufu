scoreboard players set #ic.rev mini 0
function mini:ic/pick_tgt
function mini:ic/paint_idle
function mini:ic/col/neutral
execute as @e[type=text_display,tag=mini.ic.screen] run data merge entity @s {text:'{"text":"色床サバイバル","color":"aqua","bold":true}'}
