scoreboard players add #b.wait mini 1
execute in minecraft:overworld if loaded 20000 200 20000 if loaded 20026 200 20080 if loaded 20000 200 20080 if loaded 20026 200 20000 if loaded 20000 200 20200 if loaded 20046 200 20252 if loaded 20000 200 20252 if loaded 20046 200 20200 run function mini:build/do
execute if score #b.step mini matches ..15 if score #b.wait mini matches ..400 run schedule function mini:build/step 1t
execute if score #b.wait mini matches 401.. run tellraw @a ["",{"text":"[","color":"dark_gray"},{"text":"るふのミニゲーム","color":"gold","bold":true},{"text":"] ","color":"dark_gray"},{"text":"読み込みが終わらず建築できませんでした。もう一度 /function mini:setup を試してください。","color":"red"}]
execute if score #b.wait mini matches 401.. run bossbar remove mini:build
