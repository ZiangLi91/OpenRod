"""把外观搭配室打包成一个可以直接双击打开的 HTML 文件。

用法：python examples/appearance/build.py [输出路径] [--low-vis]
默认输出到当前目录下的「OpenRod-外观搭配.html」。
"""

import argparse
import base64
from pathlib import Path

here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", nargs="?", type=Path, default=Path("OpenRod-外观搭配.html"))
parser.add_argument("--low-vis", action="store_true", help="打开文件时直接预览低可视度涂装")
args = parser.parse_args()
out = args.output

html = (here / "dressup.html").read_text(encoding="utf-8")
app = (here / "dressup.js").read_text(encoding="utf-8")
three = (here / "three.module.min.js").read_text(encoding="utf-8")
gltf = (here / "GLTFLoader.js").read_text(encoding="utf-8")
bgu = (here / "BufferGeometryUtils.js").read_text(encoding="utf-8")
for name, text in [("dressup.js", app), ("three.module.min.js", three), ("GLTFLoader.js", gltf), ("BufferGeometryUtils.js", bgu)]:
    if "</script" in text.lower():
        raise SystemExit(f"{name} 里有 </script>，不能直接内联")

# 打包靠文本替换，标记对不上就直接报错，免得生成一个打不开或不能上传模型的文件
checks = [
    (html.count("<!--THREE-->") == 1, "dressup.html 里要有且只有一个 <!--THREE--> 标记"),
    (html.count('<script type="module" src="./dressup.js"></script>') == 1, "dressup.html 里的入口脚本标签变了"),
    ("./three.module.min.js" in gltf and "./BufferGeometryUtils.js" in gltf, "GLTFLoader.js 的导入路径变了"),
    ("./three.module.min.js" in bgu, "BufferGeometryUtils.js 的导入路径变了"),
    ('getElementById("gltf-src")' in app and 'getElementById("three-src")' in app, "dressup.js 里读取内联模块的代码变了"),
]
for ok, message in checks:
    if not ok:
        raise SystemExit("打包失败：" + message)

model = base64.b64encode((here / "low-vis.glb").read_bytes()).decode("ascii")
if args.low_vis:
    html = html.replace("<body>", '<body data-preview="low-vis">')
html = html.replace(
    "<!--THREE-->",
    '<script id="three-src" type="text/plain">' + three + "</script>"
    + '<script id="gltf-src" type="text/plain">' + gltf + "</script>"
    + '<script id="bgu-src" type="text/plain">' + bgu + "</script>"
    + '<script id="low-vis-src" type="text/plain">' + model + "</script>",
).replace(
    '<script type="module" src="./dressup.js"></script>',
    '<script type="module">' + app + "</script>",
)
out.write_text(html, encoding="utf-8")
print(f"已生成 {out}（{out.stat().st_size / 1e6:.1f} MB）")
