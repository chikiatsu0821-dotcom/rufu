"""データパック / リソースパックを生成して zip にする。

    python3 tools/build.py && python3 tools/validate.py
"""
import json
import os
import shutil
import sys
import zipfile

sys.path.insert(0, os.path.dirname(__file__))

import common  # noqa: E402
import daruma  # noqa: E402
import iro  # noqa: E402
import rp as rpmod  # noqa: E402
from mc import Datapack  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DP_NAME = "rufu_minigames"
RP_NAME = "rufu_minigames_rp"


def write_tree(pack, base):
    if os.path.exists(base):
        shutil.rmtree(base)
    for path, data in pack.files.items():
        full = os.path.join(base, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        mode = "wb" if isinstance(data, bytes) else "w"
        with open(full, mode, **({} if mode == "wb" else {"encoding": "utf-8", "newline": "\n"})) as f:
            f.write(data)


def write_zip(pack, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(pack.files):
            data = pack.files[p]
            zi = zipfile.ZipInfo(p, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data if isinstance(data, bytes) else data.encode("utf-8"))


def build():
    rooms = [daruma.ROOM, iro.ROOM]
    dp = Datapack()
    dp.add_json("pack.mcmeta", {"pack": {"pack_format": 15, "description": [
        {"text": "るふのミニゲーム ", "color": "gold", "bold": True},
        {"text": "だるまさん / 色床 / 1.20.1", "color": "gray"}]}})
    dp.add("pack.png", rpmod.png(rpmod.pack_icon("DP")))
    parts = daruma.build_parts() + iro.build_parts()
    common.build_common(dp, rooms, parts)
    daruma.build(dp)
    iro.build(dp)
    dp.finalize()

    rp = rpmod.build_rp()

    write_tree(dp, os.path.join(ROOT, "datapack", DP_NAME))
    write_tree(rp, os.path.join(ROOT, "resourcepack", RP_NAME))
    write_zip(dp, os.path.join(ROOT, "dist", f"{DP_NAME}.zip"))
    write_zip(rp, os.path.join(ROOT, "dist", f"{RP_NAME}.zip"))
    n_cmd = sum(len(v) for v in dp.functions.values())
    print(f"datapack: {len(dp.functions)} functions, {n_cmd} commands, build parts {len(parts)}")
    print(f"resourcepack: {len(rp.files)} files")
    return dp, rp


if __name__ == "__main__":
    build()
