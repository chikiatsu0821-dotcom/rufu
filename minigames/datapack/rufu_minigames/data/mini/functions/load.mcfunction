scoreboard objectives add mini dummy
scoreboard objectives add mini.pid dummy
scoreboard objectives add mini.gm dummy
scoreboard objectives add mini.go trigger {"text":"ミニゲーム"}
scoreboard objectives add mini.v dummy
scoreboard objectives add mini.y dummy
scoreboard objectives add mini.best dummy {"text":"だるまさん ベスト"}
scoreboard objectives add mini.sx dummy
scoreboard objectives add mini.cx dummy
scoreboard objectives add mini.sy dummy
scoreboard objectives add mini.cy dummy
scoreboard objectives add mini.sz dummy
scoreboard objectives add mini.cz dummy
scoreboard objectives add mini.sr dummy
scoreboard objectives add mini.cr dummy
scoreboard objectives add mini.sp dummy
scoreboard objectives add mini.cp dummy
scoreboard players set #-1 mini -1
scoreboard players set #2 mini 2
scoreboard players set #5 mini 5
scoreboard players set #10 mini 10
scoreboard players set #20 mini 20
scoreboard players set #100 mini 100
function mini:dr/load
function mini:ic/load
tellraw @a ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"読み込みました。","color":"white"},{"text":"[メニューを開く]","color":"aqua","underlined":true,"clickEvent":{"action":"run_command","value":"/trigger mini.go set 1"}}]
execute unless score #built mini matches 1 run tellraw @a ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"まだ部屋が建っていません。OPの人が ","color":"yellow"},{"text":"/function mini:setup","color":"aqua","underlined":true,"clickEvent":{"action":"suggest_command","value":"/function mini:setup"}},{"text":" を実行してください。","color":"yellow"}]
