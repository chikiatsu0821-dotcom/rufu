fill 20001 224 20200 20045 224 20200 minecraft:lime_concrete
fill 20001 224 20252 20045 224 20252 minecraft:lime_concrete
fill 20000 224 20201 20000 224 20251 minecraft:lime_concrete
fill 20046 224 20201 20046 224 20251 minecraft:lime_concrete
title @a[tag=mini.in_ic] title {"text":""}
execute if score #ic.rev mini matches 0 run title @a[tag=mini.in_ic] subtitle ["",{"text":"きみどり","color":"#80C71F","bold":true},{"text":" に乗れ","color":"white"}]
execute if score #ic.rev mini matches 1 run title @a[tag=mini.in_ic] subtitle ["",{"text":"きみどり","color":"#80C71F","bold":true},{"text":" 以外に乗れ","color":"white"}]
