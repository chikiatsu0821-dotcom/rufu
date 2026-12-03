bossbar remove mini:build
scoreboard players set #built mini 1
tellraw @a ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"完成しました！ ","color":"green","bold":true},{"text":"[メニュー]","color":"aqua","underlined":true,"clickEvent":{"action":"run_command","value":"/trigger mini.go set 1"}}]
tellraw @a ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"※ リソースパック「rufu_minigames_rp」を入れると鬼の3Dモデル・大きな文字・効果音が出ます。","color":"gray"}]
execute as @a at @s run playsound minecraft:ui.toast.challenge_complete master @s ~ ~ ~ 0.8 1.0
