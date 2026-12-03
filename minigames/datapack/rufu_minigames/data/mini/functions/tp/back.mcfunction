execute if entity @s[tag=mini.dr.alive] run function mini:dr/leave
execute if entity @s[tag=mini.ic.alive] run function mini:ic/leave
function mini:sys/find_ret
execute if entity @e[type=marker,tag=mini.ret.sel] run function mini:sys/back_marker
execute unless entity @e[type=marker,tag=mini.ret.sel] if entity @e[type=marker,tag=mini.home] run function mini:sys/back_home
execute unless entity @e[type=marker,tag=mini.ret.sel] unless entity @e[type=marker,tag=mini.home] run tellraw @s ["",{"text":"ミニゲーム: ","color":"gray"},{"text":"戻り先がありません ","color":"yellow"},{"text":"/function mini:admin/set_return","color":"aqua"}]
tag @e[type=marker,tag=mini.ret.sel] remove mini.ret.sel
