execute if score @s mini.go matches 1 run function mini:menu
execute if score @s mini.go matches 2 run function mini:tp/daruma
execute if score @s mini.go matches 3 run function mini:tp/iro
execute if score @s mini.go matches 4 run tellraw @s ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"「犬から逃げろ」は準備中です。","color":"yellow"}]
execute if score @s mini.go matches 9 run function mini:tp/back
scoreboard players set @s mini.go 0
