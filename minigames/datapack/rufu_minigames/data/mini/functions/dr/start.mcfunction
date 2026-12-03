execute unless score #dr.st mini matches 0 run tellraw @s {"text":"プレイ中です","color":"red"}
execute if score #dr.st mini matches 0 run function mini:dr/begin
