tp @s @e[type=marker,tag=mini.ret.sel,limit=1]
execute as @e[type=marker,tag=mini.ret.sel] at @s unless entity @e[type=marker,tag=mini.ret,tag=!mini.ret.sel,distance=..24] unless entity @e[type=marker,tag=mini.home,distance=..24] run forceload remove ~ ~
kill @e[type=marker,tag=mini.ret.sel]
function mini:sys/restore_gm
