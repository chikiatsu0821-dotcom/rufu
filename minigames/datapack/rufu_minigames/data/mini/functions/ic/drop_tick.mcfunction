execute if score #ic.pt mini matches 12 run title @a[tag=mini.ic.alive] title {"text":""}
execute if score #ic.pt mini matches 12 run title @a[tag=mini.ic.alive] subtitle {"text":"セーフ","color":"green","bold":true}
execute if score #ic.pt mini matches 12 run execute as @a[tag=mini.ic.alive] at @s run playsound minecraft:entity.experience_orb.pickup master @s ~ ~ ~ 1 1.4
execute if score #ic.pt mini matches 32 if entity @a[tag=mini.ic.alive] if score #ic.r mini matches 5.. run function mini:ic/win
execute if score #ic.pt mini matches 32 if entity @a[tag=mini.ic.alive] if score #ic.r mini matches ..4 run function mini:ic/next
