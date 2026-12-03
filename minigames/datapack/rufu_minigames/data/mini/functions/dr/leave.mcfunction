tag @s remove mini.dr.alive
tag @s remove mini.dr.p
tag @s remove mini.playing
tellraw @a[tag=mini.in_dr] ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"selector":"@s","color":"gray"},{"text":" が抜けました。","color":"gray"}]
