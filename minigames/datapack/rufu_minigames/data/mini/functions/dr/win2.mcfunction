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
scoreboard players set #dr.ty mini 0
scoreboard players set #dr.ys mini 60
scoreboard players set #dr.tp mini -40
scoreboard players set #dr.ps mini 4
execute as @e[type=block_display,tag=mini.dr.pupil] run data merge entity @s {block_state:{Name:"minecraft:black_concrete"},brightness:{sky:15,block:0}}
execute as @e[type=block_display,tag=mini.dr.browL] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,0.0872f,0.9962f],right_rotation:[0f,0f,0f,1f],translation:[-1.1093f,4.5631f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute as @e[type=block_display,tag=mini.dr.browR] run data merge entity @s {start_interpolation:0,interpolation_duration:3,transformation:{left_rotation:[0f,0f,-0.0872f,0.9962f],right_rotation:[0f,0f,0f,1f],translation:[0.2229f,4.7194f,-2.97f],scale:[0.9f,0.16f,0.04f]}}
execute as @e[type=block_display,tag=mini.dr.oni] run data merge entity @s {Glowing:0b}
execute as @e[type=block_display,tag=mini.dr.pupil] run data remove entity @s brightness
title @a[tag=mini.in_dr] times 0 60 15
title @a[tag=mini.in_dr] title {"text":"CLEAR!","color":"gold","bold":true}
execute if score #dr.c mini matches 10.. run title @a[tag=mini.in_dr] subtitle ["",{"text":"タイム ","color":"white"},{"score":{"name":"#dr.s","objective":"mini"},"color":"yellow","bold":true},{"text":".","color":"yellow","bold":true},{"score":{"name":"#dr.c","objective":"mini"},"color":"yellow","bold":true},{"text":" 秒","color":"white"}]
execute if score #dr.c mini matches ..9 run title @a[tag=mini.in_dr] subtitle ["",{"text":"タイム ","color":"white"},{"score":{"name":"#dr.s","objective":"mini"},"color":"yellow","bold":true},{"text":".0","color":"yellow","bold":true},{"score":{"name":"#dr.c","objective":"mini"},"color":"yellow","bold":true},{"text":" 秒","color":"white"}]
execute if score #dr.pb mini matches 1 run tellraw @a[tag=mini.in_dr] ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"★ ベスト更新","color":"gold","bold":true}]
execute as @a[tag=mini.in_dr] at @s run playsound minecraft:ui.toast.challenge_complete master @s ~ ~ ~ 1 1
execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.note_block.basedrum master @s ~ ~ ~ 1 0.7
particle minecraft:totem_of_undying 20013.5 205 20072.5 2 3 2 0.6 300 force @a[tag=mini.in_dr]
summon firework_rocket 20009.5 203 20070.5 {LifeTime:22,FireworksItem:{id:"minecraft:firework_rocket",Count:1b,tag:{Fireworks:{Explosions:[{Type:1b,Colors:[I;16711680,16766720],FadeColors:[I;16777215],Flicker:1b}]}}}}
summon firework_rocket 20017.5 203 20070.5 {LifeTime:26,FireworksItem:{id:"minecraft:firework_rocket",Count:1b,tag:{Fireworks:{Explosions:[{Type:4b,Colors:[I;16766720,16777215],FadeColors:[I;16711680],Trail:1b}]}}}}
bossbar set mini:dr color green
bossbar set mini:dr name {"text":"CLEAR!","color":"gold","bold":true}
