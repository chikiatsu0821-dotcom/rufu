scoreboard players set #ic.ph mini 1
scoreboard players set #ic.pt mini -1
function mini:ic/pick_tgt
scoreboard players set #ic.rev mini 0
execute if score #ic.r mini matches 1 run function mini:ic/paint_r1
execute if score #ic.r mini matches 1 run title @a[tag=mini.in_ic] title ["",{"text":"ROUND ","color":"gold","bold":true},{"text":"1","color":"yellow","bold":true},{"text":" / 5","color":"gray"}]
execute if score #ic.r mini matches 1 run title @a[tag=mini.in_ic] subtitle {"text":"制限時間 3 秒","color":"white"}
execute if score #ic.r mini matches 1 run execute as @e[type=text_display,tag=mini.ic.screen] run data merge entity @s {text:'["",{"text":"ROUND ","color":"gold","bold":true},{"text":"1","color":"yellow","bold":true}]'}
execute if score #ic.r mini matches 1 run scoreboard players set #ic.plen mini 30
execute if score #ic.r mini matches 1 run scoreboard players set #ic.move mini 60
execute if score #ic.r mini matches 2 run function mini:ic/paint_r2
execute if score #ic.r mini matches 2 run title @a[tag=mini.in_ic] title ["",{"text":"ROUND ","color":"gold","bold":true},{"text":"2","color":"yellow","bold":true},{"text":" / 5","color":"gray"}]
execute if score #ic.r mini matches 2 run title @a[tag=mini.in_ic] subtitle {"text":"制限時間 2.5 秒","color":"white"}
execute if score #ic.r mini matches 2 run execute as @e[type=text_display,tag=mini.ic.screen] run data merge entity @s {text:'["",{"text":"ROUND ","color":"gold","bold":true},{"text":"2","color":"yellow","bold":true}]'}
execute if score #ic.r mini matches 2 run scoreboard players set #ic.plen mini 25
execute if score #ic.r mini matches 2 run scoreboard players set #ic.move mini 50
execute if score #ic.r mini matches 3 run function mini:ic/paint_r3
execute if score #ic.r mini matches 3 run title @a[tag=mini.in_ic] title ["",{"text":"ROUND ","color":"gold","bold":true},{"text":"3","color":"yellow","bold":true},{"text":" / 5","color":"gray"}]
execute if score #ic.r mini matches 3 run title @a[tag=mini.in_ic] subtitle {"text":"制限時間 2 秒","color":"white"}
execute if score #ic.r mini matches 3 run execute as @e[type=text_display,tag=mini.ic.screen] run data merge entity @s {text:'["",{"text":"ROUND ","color":"gold","bold":true},{"text":"3","color":"yellow","bold":true}]'}
execute if score #ic.r mini matches 3 run scoreboard players set #ic.plen mini 25
execute if score #ic.r mini matches 3 run scoreboard players set #ic.move mini 40
execute if score #ic.r mini matches 4 run scoreboard players set #ic.rev mini 1
execute if score #ic.r mini matches 4 run function mini:ic/paint_r4
execute if score #ic.r mini matches 4 run title @a[tag=mini.in_ic] title ["",{"text":"ROUND ","color":"gold","bold":true},{"text":"4","color":"yellow","bold":true},{"text":" / 5","color":"gray"}]
execute if score #ic.r mini matches 4 run title @a[tag=mini.in_ic] subtitle ["",{"text":"ここから ","color":"white"},{"text":"逆ルール！","color":"red","bold":true},{"text":" 表示された色 ","color":"white"},{"text":"以外","color":"red","bold":true},{"text":" に乗れ","color":"white"}]
execute if score #ic.r mini matches 4 run execute as @e[type=text_display,tag=mini.ic.screen] run data merge entity @s {text:'["",{"text":"ROUND ","color":"gold","bold":true},{"text":"4","color":"yellow","bold":true}]'}
execute if score #ic.r mini matches 4 run scoreboard players set #ic.plen mini 70
execute if score #ic.r mini matches 4 run scoreboard players set #ic.move mini 30
execute if score #ic.r mini matches 5 run scoreboard players set #ic.rev mini 1
execute if score #ic.r mini matches 5 run function mini:ic/paint_r5
execute if score #ic.r mini matches 5 run title @a[tag=mini.in_ic] title ["",{"text":"ROUND ","color":"gold","bold":true},{"text":"5","color":"yellow","bold":true},{"text":" / 5","color":"gray"}]
execute if score #ic.r mini matches 5 run title @a[tag=mini.in_ic] subtitle ["",{"text":"ラストラウンド！ 逆ルール・","color":"red","bold":true},{"text":"1 秒","color":"white"}]
execute if score #ic.r mini matches 5 run execute as @e[type=text_display,tag=mini.ic.screen] run data merge entity @s {text:'["",{"text":"ROUND ","color":"gold","bold":true},{"text":"5","color":"yellow","bold":true}]'}
execute if score #ic.r mini matches 5 run scoreboard players set #ic.plen mini 30
execute if score #ic.r mini matches 5 run scoreboard players set #ic.move mini 20
function mini:ic/col/neutral
execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.chime master @s ~ ~ ~ 0.8 1
execute if score #ic.rev mini matches 1 run execute as @a[tag=mini.in_ic] at @s run playsound minecraft:block.note_block.didgeridoo master @s ~ ~ ~ 1 0.6
execute if score #ic.r mini matches 4 run title @a[tag=mini.in_ic] times 0 70 6
execute unless score #ic.r mini matches 4 run title @a[tag=mini.in_ic] times 0 30 4
bossbar set mini:ic color white
bossbar set mini:ic name ["",{"text":"ROUND ","color":"gold"},{"score":{"name":"#ic.r","objective":"mini"},"color":"yellow"},{"text":" / 5","color":"gray"}]
