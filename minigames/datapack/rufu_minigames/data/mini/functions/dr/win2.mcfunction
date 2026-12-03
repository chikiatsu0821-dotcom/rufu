scoreboard players set #dr.st mini 3
scoreboard players set #dr.t mini 0
tag @s add mini.dr.winner
scoreboard players set #dr.time mini 900
scoreboard players operation #dr.time mini -= #dr.left mini
scoreboard players operation #dr.s mini = #dr.time mini
scoreboard players operation #dr.s mini /= #20 mini
scoreboard players operation #dr.c mini = #dr.time mini
scoreboard players operation #dr.c mini %= #20 mini
scoreboard players operation #dr.c mini *= #5 mini
scoreboard players set #dr.pb mini 0
execute unless score @s mini.best matches 1.. run scoreboard players set #dr.pb mini 1
execute if score @s mini.best matches 1.. if score #dr.time mini < @s mini.best run scoreboard players set #dr.pb mini 1
execute if score #dr.pb mini matches 1 run scoreboard players operation @s mini.best = #dr.time mini
data merge entity @e[type=item_display,tag=mini.dr.oni,limit=1] {start_interpolation:0,interpolation_duration:14,transformation:{left_rotation:[0.4617f,0f,0f,0.8870f],right_rotation:[0f,0f,0f,1f],translation:[0f,2.2f,0f],scale:[6f,6f,6f]},item:{id:"minecraft:paper",Count:1b,tag:{CustomModelData:7101}},Glowing:0b}
title @a[tag=mini.in_dr] times 0 60 15
title @s title {"text":"","font":"mini:hud"}
execute if score #dr.c mini matches 10.. run title @s subtitle ["",{"text":"タイム ","color":"white"},{"score":{"name":"#dr.s","objective":"mini"},"color":"yellow","bold":true},{"text":".","color":"yellow","bold":true},{"score":{"name":"#dr.c","objective":"mini"},"color":"yellow","bold":true},{"text":" 秒","color":"white"}]
execute if score #dr.c mini matches ..9 run title @s subtitle ["",{"text":"タイム ","color":"white"},{"score":{"name":"#dr.s","objective":"mini"},"color":"yellow","bold":true},{"text":".0","color":"yellow","bold":true},{"score":{"name":"#dr.c","objective":"mini"},"color":"yellow","bold":true},{"text":" 秒","color":"white"}]
title @a[tag=mini.in_dr][tag=!mini.dr.winner] title {"text":"","font":"mini:hud"}
title @a[tag=mini.in_dr][tag=!mini.dr.winner] subtitle ["",{"selector":"@a[tag=mini.dr.winner]","color":"yellow"},{"text":" が鬼にタッチ！","color":"white"}]
tellraw @a[tag=mini.in_dr] ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"selector":"@s","color":"yellow","bold":true},{"text":" が鬼にタッチ！ タイム ","color":"white"},{"score":{"name":"#dr.s","objective":"mini"},"color":"aqua"},{"text":"秒","color":"white"},{"text":"（","color":"gray"},{"score":{"name":"#dr.time","objective":"mini"},"color":"gray"},{"text":"tick）","color":"gray"}]
execute if score #dr.pb mini matches 1 run tellraw @a[tag=mini.in_dr] ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"★ 自己ベスト更新！","color":"gold","bold":true}]
execute as @a[tag=mini.in_dr] at @s run playsound minecraft:ui.toast.challenge_complete master @s ~ ~ ~ 1 1
execute as @a[tag=mini.in_dr] at @s run playsound mini:don_big master @s ~ ~ ~ 1 0.7
particle minecraft:totem_of_undying 20013.5 205 20072.5 2 3 2 0.6 300 force @a[tag=mini.in_dr]
summon firework_rocket 20009.5 203 20070.5 {LifeTime:22,FireworksItem:{id:"minecraft:firework_rocket",Count:1b,tag:{Fireworks:{Explosions:[{Type:1b,Colors:[I;16711680,16766720],FadeColors:[I;16777215],Flicker:1b}]}}}}
summon firework_rocket 20017.5 203 20070.5 {LifeTime:26,FireworksItem:{id:"minecraft:firework_rocket",Count:1b,tag:{Fireworks:{Explosions:[{Type:4b,Colors:[I;16766720,16777215],FadeColors:[I;16711680],Trail:1b}]}}}}
bossbar set mini:dr color green
bossbar set mini:dr name {"text":"CLEAR!","color":"gold","bold":true}
