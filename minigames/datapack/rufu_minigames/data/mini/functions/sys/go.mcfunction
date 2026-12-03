execute if score @s mini.go matches 1 run function mini:menu
execute if score @s mini.go matches 2 run function mini:tp/daruma
execute if score @s mini.go matches 3 run function mini:tp/iro
execute if score @s mini.go matches 4 run tellraw @s ["",{"text":"ミニゲーム: ","color":"gray"},{"text":"犬から逃げろ：準備中","color":"yellow"}]
execute if score @s mini.go matches 9 run function mini:tp/back
scoreboard players set @s mini.go 0
