tellraw @s {"text":"ミニゲーム","bold":true}
tellraw @s ["",{"text":"1 犬から逃げろ ","color":"gray"},{"text":"準備中","color":"dark_gray"}]
tellraw @s ["",{"text":"2 だるまさんがころんだ ","color":"white"},{"text":"[行く]","color":"aqua","clickEvent":{"action":"run_command","value":"/trigger mini.go set 2"}}]
tellraw @s ["",{"text":"3 色床サバイバル ","color":"white"},{"text":"[行く]","color":"aqua","clickEvent":{"action":"run_command","value":"/trigger mini.go set 3"}}]
tellraw @s {"text":"[もどる]","color":"aqua","clickEvent":{"action":"run_command","value":"/trigger mini.go set 9"}}
