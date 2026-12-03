scoreboard players operation #dr.sec mini = #dr.left mini
scoreboard players operation #dr.sec mini /= #20 mini
bossbar set mini:dr name ["",{"text":"残り ","color":"white"},{"score":{"name":"#dr.sec","objective":"mini"},"color":"yellow","bold":true},{"text":" 秒","color":"white"}]
execute if score #dr.sec mini matches ..10 run bossbar set mini:dr color red
execute if score #dr.sec mini matches ..5 if score #dr.sec mini matches 1.. run execute as @a[tag=mini.in_dr] at @s run playsound minecraft:block.note_block.pling master @s ~ ~ ~ 0.6 2
