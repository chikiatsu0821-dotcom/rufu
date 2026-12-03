execute if entity @s[tag=mini.playing] run tellraw @s ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"プレイ中は移動不可","color":"red"}]
execute unless entity @s[tag=mini.playing] run function mini:tp/daruma_go
