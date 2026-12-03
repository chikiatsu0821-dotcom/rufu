execute unless score #dr.st mini matches 0 run tellraw @s {"text":"いまゲーム中です。終わるまで待ってね。","color":"red"}
execute if score #dr.st mini matches 0 run function mini:dr/begin
