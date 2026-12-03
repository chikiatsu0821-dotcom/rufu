execute if entity @s[tag=mini.playing] run tellraw @s ["",{"text":"ミニゲーム: ","color":"gray"},{"text":"プレイ中は移動不可","color":"red"}]
execute unless entity @s[tag=mini.playing] run function mini:tp/daruma_go
