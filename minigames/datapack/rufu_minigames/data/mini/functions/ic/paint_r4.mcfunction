tag @e[type=marker,tag=mini.ic.tile] remove mini.ic.done
execute as @e[type=marker,tag=mini.ic.tile,sort=random,limit=36] run function mini:ic/set_tgt
execute as @e[type=marker,tag=mini.ic.tile][tag=!mini.ic.done] run function mini:ic/set_rand
function mini:ic/paint
