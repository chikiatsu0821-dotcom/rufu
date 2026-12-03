execute as @a[tag=mini.dr.alive] run function mini:dr/check
execute if score #dr.pt mini >= #dr.wd mini run function mini:dr/back_begin
