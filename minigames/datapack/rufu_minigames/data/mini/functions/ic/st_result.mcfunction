scoreboard players add #ic.t mini 1
execute if score #ic.t mini matches 20 run tellraw @a[tag=mini.in_ic] ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"もう一度遊ぶ時はスタートパネルを右クリック！","color":"gray"}]
execute if score #ic.t mini matches 100.. run function mini:ic/stop
