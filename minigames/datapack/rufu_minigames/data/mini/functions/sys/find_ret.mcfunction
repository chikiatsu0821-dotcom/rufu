function mini:sys/pid
scoreboard players operation #me mini = @s mini.pid
tag @e[type=marker,tag=mini.ret.sel] remove mini.ret.sel
execute as @e[type=marker,tag=mini.ret] if score @s mini.pid = #me mini run tag @s add mini.ret.sel
