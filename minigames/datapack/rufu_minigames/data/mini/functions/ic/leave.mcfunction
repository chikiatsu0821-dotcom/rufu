tag @s remove mini.ic.alive
tag @s remove mini.ic.p
tag @s remove mini.playing
tellraw @a[tag=mini.in_ic] ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"selector":"@s","color":"gray"},{"text":" が抜けました。","color":"gray"}]
