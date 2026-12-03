execute unless score #ic.st mini matches 0 run tellraw @s {"text":"プレイ中です","color":"red"}
execute if score #ic.st mini matches 0 run function mini:ic/begin
