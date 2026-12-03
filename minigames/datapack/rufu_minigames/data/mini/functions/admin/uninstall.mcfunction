function mini:dr/stop
function mini:ic/stop
kill @e[tag=mini]
execute as @e[type=marker,tag=mini.ret] at @s run forceload remove ~ ~
kill @e[type=marker,tag=mini.ret]
execute as @e[type=marker,tag=mini.home] at @s run forceload remove ~ ~
kill @e[type=marker,tag=mini.home]
execute in minecraft:overworld run forceload remove 20000 20000 20026 20080
bossbar remove mini:dr
execute in minecraft:overworld run forceload remove 20000 20200 20046 20252
bossbar remove mini:ic
scoreboard objectives remove mini
scoreboard objectives remove mini.pid
scoreboard objectives remove mini.gm
scoreboard objectives remove mini.go
scoreboard objectives remove mini.v
scoreboard objectives remove mini.y
scoreboard objectives remove mini.best
scoreboard objectives remove mini.sx
scoreboard objectives remove mini.sy
scoreboard objectives remove mini.sz
scoreboard objectives remove mini.sr
scoreboard objectives remove mini.sp
scoreboard objectives remove mini.cx
scoreboard objectives remove mini.cy
scoreboard objectives remove mini.cz
scoreboard objectives remove mini.cr
scoreboard objectives remove mini.cp
tellraw @s {"text":"ミニゲームのデータを消しました（ブロックはそのまま）。データパックを外してください。","color":"yellow"}
