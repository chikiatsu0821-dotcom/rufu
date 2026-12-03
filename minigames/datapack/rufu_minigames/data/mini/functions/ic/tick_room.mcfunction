execute as @e[type=interaction,tag=mini.ic.start] if data entity @s interaction run function mini:ic/click_start
execute as @e[type=interaction,tag=mini.ic.start] if data entity @s attack run function mini:ic/click_start
execute as @e[type=interaction,tag=mini.ic.back] if data entity @s interaction run function mini:ic/click_back
execute as @e[type=interaction,tag=mini.ic.back] if data entity @s attack run function mini:ic/click_back
execute unless score #ic.st mini matches 1..3 as @a[tag=mini.in_ic] store result score @s mini.y run data get entity @s Pos[1] 100
execute unless score #ic.st mini matches 1..3 as @a[tag=mini.in_ic][scores={mini.y=..21700}] run function mini:ic/to_deck
