"""共通ヘルパー：データパック/リソースパックのファイル収集、テキスト部品、ボクセル→fill 圧縮。

対象: Minecraft Java Edition 1.20.1（データパック pack_format 15 / リソースパック pack_format 15）
1.20.1 ではフォルダ名が複数形（functions / tags/functions / predicates）で、マクロ・/random は使えない。
"""
import json

NS = "mini"          # 名前空間
OBJ = "mini"         # 汎用スコア（#変数用）


# ---------------------------------------------------------------- テキスト

def jtext(obj):
    """JSON テキストコンポーネント → 文字列（日本語はそのまま）"""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def snbt_str(s):
    """SNBT のシングルクォート文字列"""
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def tellraw(sel, comp):
    return f"tellraw {sel} {jtext(comp)}"


def title(sel, kind, comp):
    return f"title {sel} {kind} {jtext(comp)}"


def actionbar(sel, comp):
    return f"title {sel} actionbar {jtext(comp)}"


def sc(name):
    """#変数 → 'name mini'"""
    return f"{name} {OBJ}"


# ---------------------------------------------------------------- パック

class Pack:
    def __init__(self):
        self.files = {}           # 相対パス -> str | bytes

    def add(self, path, data):
        if path in self.files:
            raise ValueError(f"duplicate file {path}")
        self.files[path] = data

    def add_json(self, path, obj):
        self.add(path, json.dumps(obj, ensure_ascii=False, indent=2))


class Datapack(Pack):
    def __init__(self):
        super().__init__()
        self.functions = {}       # "dir/name" -> [lines]

    def fn(self, name, lines):
        if name in self.functions:
            raise ValueError(f"duplicate function {name}")
        out = []
        for l in lines:
            if l is None:
                continue
            if isinstance(l, (list, tuple)):
                out.extend(x for x in l if x is not None)
            else:
                out.append(l)
        self.functions[name] = out
        return f"{NS}:{name}"

    def finalize(self):
        import re
        for name, lines in self.functions.items():
            # "@a[tag=x][gamemode=y]" → "@a[tag=x,gamemode=y]"（条件の後付けをまとめる）
            fixed = []
            for l in lines:
                while True:
                    n = re.sub(r"(@[aeprs]\[[^\[\]]*)\]\[", r"\1,", l)
                    if n == l:
                        break
                    l = n
                fixed.append(l)
            self.functions[name] = lines = fixed
            self.add(f"data/{NS}/functions/{name}.mcfunction", "\n".join(lines) + "\n")


# ---------------------------------------------------------------- ボクセル

class Vox:
    """部屋の相対座標ボクセル。to_fills() で fill コマンドに圧縮する。"""

    def __init__(self):
        self.b = {}

    def set(self, x, y, z, block):
        self.b[(x, y, z)] = block

    def get(self, x, y, z):
        return self.b.get((x, y, z))

    def box(self, x1, y1, z1, x2, y2, z2, block):
        for x in range(min(x1, x2), max(x1, x2) + 1):
            for y in range(min(y1, y2), max(y1, y2) + 1):
                for z in range(min(z1, z2), max(z1, z2) + 1):
                    self.b[(x, y, z)] = block

    def set_if_empty(self, x, y, z, block):
        if (x, y, z) not in self.b:
            self.b[(x, y, z)] = block

    def to_fills(self, ox, oy, oz, limit=32768):
        """同じブロックの直方体に貪欲マージして fill コマンド列にする"""
        done = set()
        cmds = []
        for key in sorted(self.b, key=lambda k: (k[1], k[2], k[0])):
            if key in done:
                continue
            blk = self.b[key]
            x0, y0, z0 = key

            def same(x, y, z):
                p = (x, y, z)
                return p not in done and self.b.get(p) == blk

            x1 = x0
            while same(x1 + 1, y0, z0):
                x1 += 1
            z1 = z0
            while all(same(x, y0, z1 + 1) for x in range(x0, x1 + 1)) and \
                    (x1 - x0 + 1) * (z1 - z0 + 2) <= limit:
                z1 += 1
            y1 = y0
            while all(same(x, y1 + 1, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)) and \
                    (x1 - x0 + 1) * (z1 - z0 + 1) * (y1 - y0 + 2) <= limit:
                y1 += 1
            for x in range(x0, x1 + 1):
                for y in range(y0, y1 + 1):
                    for z in range(z0, z1 + 1):
                        done.add((x, y, z))
            a = (ox + x0, oy + y0, oz + z0)
            b = (ox + x1, oy + y1, oz + z1)
            if a == b:
                cmds.append(f"setblock {a[0]} {a[1]} {a[2]} {blk}")
            else:
                cmds.append(f"fill {a[0]} {a[1]} {a[2]} {b[0]} {b[1]} {b[2]} {blk}")
        return cmds


def clear_cmds(x1, y1, z1, x2, y2, z2, block="air", limit=32768):
    """大きな範囲を limit 以下に分割して fill"""
    cmds = []
    dx, dz = x2 - x1 + 1, z2 - z1 + 1
    layer = dx * dz
    step = max(1, limit // layer)
    y = y1
    while y <= y2:
        ye = min(y2, y + step - 1)
        if layer > limit:
            # 1層でも大きすぎる場合は z 方向にも分割
            zs = max(1, limit // dx)
            z = z1
            while z <= z2:
                ze = min(z2, z + zs - 1)
                cmds.append(f"fill {x1} {y} {z} {x2} {y} {ze} {block}")
                z = ze + 1
            ye = y
        else:
            cmds.append(f"fill {x1} {y} {z1} {x2} {ye} {z2} {block}")
        y = ye + 1
    return cmds


def chunks(lst, n):
    return [lst[i:i + n] for i in range(0, len(lst), n)]


# ---------------------------------------------------------------- 色

COLORS = [
    # id, 名前, テキスト色
    ("white", "しろ", "#F9FFFE"),
    ("orange", "オレンジ", "#F9801D"),
    ("magenta", "赤むらさき", "#C74EBD"),
    ("light_blue", "みずいろ", "#3AB3DA"),
    ("yellow", "きいろ", "#FED83D"),
    ("lime", "きみどり", "#80C71F"),
    ("pink", "ピンク", "#F38BAA"),
    ("gray", "はいいろ", "#5A6366"),
    ("light_gray", "うすはいいろ", "#9D9D97"),
    ("cyan", "あおみどり", "#169C9C"),
    ("purple", "むらさき", "#8932B8"),
    ("blue", "あお", "#3C44AA"),
    ("brown", "ちゃいろ", "#835432"),
    ("green", "みどり", "#5E7C16"),
    ("red", "あか", "#B02E26"),
    ("black", "くろ", "#2A2A30"),
]
