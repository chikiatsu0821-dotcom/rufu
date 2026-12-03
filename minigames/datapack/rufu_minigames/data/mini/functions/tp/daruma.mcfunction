execute if entity @s[tag=mini.playing] run tellraw @s ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"ゲーム中は移動できません。","color":"red"}]
execute unless entity @s[tag=mini.playing] run function mini:tp/daruma_go
