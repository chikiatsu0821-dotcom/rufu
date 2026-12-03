execute unless score #ic.st mini matches 0 run tellraw @s {"text":"いまゲーム中です。終わるまで待ってね。","color":"red"}
execute if score #ic.st mini matches 0 run function mini:ic/begin
