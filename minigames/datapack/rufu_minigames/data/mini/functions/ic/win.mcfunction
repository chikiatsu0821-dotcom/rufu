scoreboard players set #ic.st mini 3
scoreboard players set #ic.t mini 0
title @a[tag=mini.in_ic] times 0 60 15
title @a[tag=mini.in_ic] title {"text":"CLEAR!","color":"gold","bold":true}
title @a[tag=mini.in_ic] subtitle {"text":"5ラウンド突破","color":"yellow","bold":true}
execute as @a[tag=mini.in_ic] at @s run playsound minecraft:ui.toast.challenge_complete master @s ~ ~ ~ 1 1
execute as @e[type=text_display,tag=mini.ic.screen] run data merge entity @s {text:'{"text":"CLEAR!","color":"gold","bold":true}'}
particle minecraft:totem_of_undying 20023.5 218 20220.5 6 2 6 0.5 400 force @a[tag=mini.in_ic]
summon firework_rocket 20016.5 216 20214.5 {LifeTime:24,FireworksItem:{id:"minecraft:firework_rocket",Count:1b,tag:{Fireworks:{Explosions:[{Type:1b,Colors:[I;16711680,65280,255],FadeColors:[I;16777215],Flicker:1b}]}}}}
summon firework_rocket 20030.5 216 20226.5 {LifeTime:28,FireworksItem:{id:"minecraft:firework_rocket",Count:1b,tag:{Fireworks:{Explosions:[{Type:4b,Colors:[I;16766720,16711935],FadeColors:[I;65535],Trail:1b}]}}}}
bossbar set mini:ic color yellow
bossbar set mini:ic name {"text":"CLEAR!","color":"gold","bold":true}
