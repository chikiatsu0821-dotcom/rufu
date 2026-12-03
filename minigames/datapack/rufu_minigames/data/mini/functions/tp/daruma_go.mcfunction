function mini:sys/find_ret
execute unless entity @s[tag=mini.in_any] unless entity @e[type=marker,tag=mini.ret.sel] at @s run function mini:sys/make_ret
tag @e[type=marker,tag=mini.ret.sel] remove mini.ret.sel
gamemode adventure @s[gamemode=!creative,gamemode=!spectator]
gamemode adventure @s[gamemode=spectator]
execute in minecraft:overworld run tp @s 20013.5 201 20005.5 0 0
tag @s add mini.in_dr
tag @s add mini.in_any
title @s times 5 40 10
title @s title {"text":"だるまさんがころんだ","color":"gold","bold":true}
title @s subtitle {"text":"スタートパネルを右クリックで開始","color":"white"}
execute as @s at @s run playsound minecraft:entity.enderman.teleport master @s ~ ~ ~ 0.7 1.2
