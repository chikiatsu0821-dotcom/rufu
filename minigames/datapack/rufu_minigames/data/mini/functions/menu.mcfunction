tellraw @s {"text":"\n━━━━━━━━━━━━━━━━━━━━━━","color":"gold"}
tellraw @s ["",{"text":" るふのミニゲーム ","color":"gold","bold":true},{"text":"（クリックで移動）","color":"gray"}]
tellraw @s ["",{"text":" [① 犬から逃げろ] ","color":"gray","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mini.go set 4"},"hoverEvent":{"action":"show_text","contents":"準備中"}},{"text":"準備中","color":"dark_gray"}]
tellraw @s ["",{"text":" [② だるまさんがころんだ] ","color":"red","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mini.go set 2"},"hoverEvent":{"action":"show_text","contents":"和風の大広間へテレポート"}},{"text":"45秒以内に鬼にタッチ","color":"gray"}]
tellraw @s ["",{"text":" [③ 色床サバイバル] ","color":"aqua","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mini.go set 3"},"hoverEvent":{"action":"show_text","contents":"色床アリーナへテレポート"}},{"text":"5ラウンド生き残れ","color":"gray"}]
tellraw @s ["",{"text":" [◀ もとの場所にもどる] ","color":"yellow","bold":true,"clickEvent":{"action":"run_command","value":"/trigger mini.go set 9"},"hoverEvent":{"action":"show_text","contents":"テレポートする前の場所へ"}}]
tellraw @s {"text":"━━━━━━━━━━━━━━━━━━━━━━","color":"gold"}
