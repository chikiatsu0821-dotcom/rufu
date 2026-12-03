scoreboard players operation #dr.n mini = #dr.pt mini
scoreboard players operation #dr.n mini *= #10 mini
scoreboard players operation #dr.n mini /= #dr.T mini
scoreboard players add #dr.n mini 1
execute if score #dr.n mini > #dr.stop mini run function mini:dr/turn_begin
execute if score #dr.ph mini matches 1 if score #dr.n mini > #dr.idx mini run function mini:dr/syl
execute if score #dr.fs mini matches 1.. run function mini:dr/feint_tick
