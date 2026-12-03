bossbar remove mini:build
scoreboard players set #built mini 1
tellraw @a ["",{"text":"ミニゲーム: ","color":"gray"},{"text":"完成 ","color":"green"},{"text":"[メニュー]","color":"aqua","underlined":true,"clickEvent":{"action":"run_command","value":"/trigger mini.go set 1"}}]
execute as @a at @s run playsound minecraft:ui.toast.challenge_complete master @s ~ ~ ~ 0.8 1.0
