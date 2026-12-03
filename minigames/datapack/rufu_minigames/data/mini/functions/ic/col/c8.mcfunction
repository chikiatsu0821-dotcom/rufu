fill 20001 221 20200 20045 221 20200 minecraft:light_gray_concrete
fill 20001 221 20252 20045 221 20252 minecraft:light_gray_concrete
fill 20000 221 20201 20000 221 20251 minecraft:light_gray_concrete
fill 20046 221 20201 20046 221 20251 minecraft:light_gray_concrete
fill 20001 229 20200 20045 229 20200 minecraft:light_gray_concrete
fill 20001 229 20252 20045 229 20252 minecraft:light_gray_concrete
fill 20000 229 20201 20000 229 20251 minecraft:light_gray_concrete
fill 20046 229 20201 20046 229 20251 minecraft:light_gray_concrete
execute if score #ic.rev mini matches 0 as @e[type=text_display,tag=mini.ic.screen] run data merge entity @s {text:'["",{"text":"■ ","color":"#9D9D97"},{"text":"うすはいいろ","color":"#9D9D97","bold":true}]'}
execute if score #ic.rev mini matches 1 as @e[type=text_display,tag=mini.ic.screen] run data merge entity @s {text:'["",{"text":"✖ ","color":"red","bold":true},{"text":"うすはいいろ","color":"#9D9D97","bold":true},{"text":" 以外","color":"red","bold":true}]'}
execute if score #ic.rev mini matches 0 run title @a[tag=mini.in_ic] title ["",{"text":"","font":"mini:hud","color":"#9D9D97"},{"text":" うすはいいろ","color":"#9D9D97","bold":true}]
execute if score #ic.rev mini matches 0 run title @a[tag=mini.in_ic] subtitle {"text":"の床に乗れ！","color":"white","bold":true}
execute if score #ic.rev mini matches 1 run title @a[tag=mini.in_ic] title ["",{"text":"✖ ","color":"red","bold":true},{"text":"","font":"mini:hud","color":"#9D9D97"},{"text":" うすはいいろ","color":"#9D9D97","bold":true}]
execute if score #ic.rev mini matches 1 run title @a[tag=mini.in_ic] subtitle ["",{"text":"この色 ","color":"white"},{"text":"以外","color":"red","bold":true},{"text":" に乗れ！","color":"white"}]
