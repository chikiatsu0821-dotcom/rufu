execute as @e[type=interaction,tag=mini.dr.start] if data entity @s interaction run function mini:dr/click_start
execute as @e[type=interaction,tag=mini.dr.start] if data entity @s attack run function mini:dr/click_start
execute as @e[type=interaction,tag=mini.dr.back] if data entity @s interaction run function mini:dr/click_back
execute as @e[type=interaction,tag=mini.dr.back] if data entity @s attack run function mini:dr/click_back
execute unless score #dr.st mini matches 2 as @e[type=interaction,tag=mini.dr.hit] run data remove entity @s interaction
execute unless score #dr.st mini matches 2 as @e[type=interaction,tag=mini.dr.hit] run data remove entity @s attack
function mini:dr/oni_anim
