#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 .mix 文件里的积木类型，在本机 Mixly 中是否真的可用。

这是交付前最重要的一道检查。

为什么需要它：
    .mix 文件头里的 version="Mixly 2.0 rc4" 只是「这个文件当年是用哪个版本存的」
    的标记，不是硬性格式约束——实测 Mixly 3.0 rc0 安装包自带的 2630 个样本里，
    同一个板卡的样本 2.0 rc4 与 3.0 rc0 是混着出现的，都能打开。

    真正决定能否打开的是积木类型有没有定义。Mixly 的 mfile.js 在 parseMix() 里
    逐个校验：

        if (Blockly.Blocks[i] && blocklyGenerator.forBlock[i]) continue;
        undefinedBlocks.push(i);      // 未定义 → 弹出错误对话框

    典型翻车案例：number_to_text_（带下划线）没有代码生成器，
    正确的积木名是 number_to_text（带 DEC 选项）。
    光看代码块结构完全查不出来，必须对照本机定义。

用法：
    python verify_mix.py <文件.mix>
    python verify_mix.py <文件.mix> --mixly <Mixly安装目录>
    python verify_mix.py <文件.mix> --json

只读扫描：不写入、不联网、不改配置。
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

# 积木定义：导出名 / 老式注册
P_EXPORT = re.compile(r"export\s+const\s+([A-Za-z0-9_]+)")
P_BLOCKS = re.compile(
    r"Blockly\.Blocks(?:\.([A-Za-z0-9_]+)|\[['\"]([^'\"]+)['\"]\])")

# 代码生成器：新版 forBlock / 老版直接挂 Blockly.Arduino
P_FORBLOCK = re.compile(
    r"forBlock(?:\.([A-Za-z0-9_]+)|\[['\"]([^'\"]+)['\"]\])")
P_OLDGEN = re.compile(
    r"Blockly\.Arduino\.([A-Za-z0-9_]+)\s*=\s*function")

BLOCK_DIRS = {"blocks", "block"}
GEN_DIRS = {"generators", "generator"}
SKIP_PARTS = {"node_modules", ".git", ".cache", "dist"}

MAX_FILES = 4000
MAX_SIZE = 3 * 1024 * 1024
TIME_BUDGET = 15.0


# ---------------------------------------------------------------- 定位 Mixly

def app_dirs(p: Path):
    """Mixly 是 Electron 应用，app 目录可能在这几处：
    Windows/Linux 解压版 : <p>/resources/app
    macOS .app 包        : <p>/Contents/Resources/app
    """
    cands = [p / "resources" / "app",
             p / "Contents" / "Resources" / "app",
             p / "Resources" / "app",
             p / "app"]
    return [c for c in cands if c.is_dir()]


def score_install(p: Path, app: Path):
    """判断「这是不是 Mixly 安装目录」，返回 (是否合格, 依据列表)。

    踩过的坑：只看「是不是 Electron 应用」（有 resources/app）会把
    天问Block 这类同为 Electron 的图形化软件误判成 Mixly。
    因此板卡目录 board/ 或 boards/ 是硬指标，必须命中：
        3.x : <app>/src/boards
        2.x : <app>/board      （官方一键更新脚本里就是 resources/app/board/...）
    """
    ev = []
    board = None
    for rel, tag in [("src/boards", "板卡目录 src/boards (3.x)"),
                     ("board", "板卡目录 board (2.x)"),
                     ("boards", "板卡目录 boards"),
                     ("src/board", "板卡目录 src/board")]:
        d = app / rel
        if d.is_dir():
            board = d
            ev.append(tag)
            break
    if board is None:
        return False, ev
    if (app / "package.json").is_file():
        ev.append("app/package.json")
    if (p / "arduino-cli").is_dir():
        ev.append("arduino-cli/")
    return True, ev


def find_install():
    """在本机常见位置搜索 Mixly 安装目录。找不到返回 None。"""
    cands = []
    home = Path.home()
    if sys.platform.startswith("win"):
        for d in "ABCDEFGHIJ":
            if os.path.exists(f"{d}:\\"):
                cands += [Path(f"{d}:/"), Path(f"{d}:/Program Files"),
                          Path(f"{d}:/Program Files (x86)")]
    elif sys.platform == "darwin":
        cands += [Path("/Applications"), home / "Applications",
                  home / "Desktop", home / "Downloads", home / "Documents"]
    else:
        cands += [home, home / "Desktop", home / "Downloads",
                  home / "Documents", Path("/opt"), Path("/usr/local")]

    deadline = time.time() + TIME_BUDGET
    queue = [(c, 0) for c in cands if c.is_dir()]
    while queue and time.time() < deadline:
        d, depth = queue.pop(0)
        try:
            entries = list(os.scandir(d))
        except (OSError, PermissionError):
            continue
        for e in entries:
            try:
                if not e.is_dir(follow_symlinks=False):
                    continue
            except OSError:
                continue
            low = e.name.lower()
            if e.name.startswith(".") or low in SKIP_PARTS:
                continue
            if low in ("windows", "programdata", "system32", "appdata",
                       "$recycle.bin", "system volume information"):
                continue
            for a in app_dirs(Path(e.path)):
                ok, _ = score_install(Path(e.path), a)
                if ok:
                    return Path(e.path)
            if depth < 3 and low != "contents":
                queue.append((Path(e.path), depth + 1))
            elif low == "contents":
                queue.append((Path(e.path) / "Resources", depth + 1))
    return None


# ---------------------------------------------------------------- 建立索引

def build_index(app: Path, deadline=None):
    """扫描积木定义与生成器，返回 {类型: {"block": 路径, "gen": 路径}}。"""
    idx = {}
    n = 0

    def put(t, key, path):
        if not t:
            return
        idx.setdefault(t, {"block": None, "gen": None})
        if idx[t][key] is None:
            idx[t][key] = path

    for root, dirs, files in os.walk(app):
        dirs[:] = [d for d in dirs
                   if d.lower() not in SKIP_PARTS and not d.startswith(".")]
        parts = {x.lower() for x in Path(root).parts}
        is_block = bool(parts & BLOCK_DIRS)
        is_gen = bool(parts & GEN_DIRS)
        if not (is_block or is_gen):
            continue
        for fn in files:
            if not fn.endswith(".js"):
                continue
            p = Path(root) / fn
            try:
                if p.stat().st_size > MAX_SIZE:
                    continue
                t = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            n += 1
            if is_block:
                for m in P_EXPORT.finditer(t):
                    put(m.group(1), "block", str(p))
                for a, b in P_BLOCKS.findall(t):
                    put(a or b, "block", str(p))
            if is_gen:
                for m in P_EXPORT.finditer(t):
                    put(m.group(1), "gen", str(p))
                for a, b in P_FORBLOCK.findall(t):
                    put(a or b, "gen", str(p))
                for m in P_OLDGEN.finditer(t):
                    put(m.group(1), "gen", str(p))
            if n >= MAX_FILES or (deadline and time.time() > deadline):
                break
        if n >= MAX_FILES or (deadline and time.time() > deadline):
            break
    return idx, n


def parse_mix(path: Path):
    """解析 .mix：返回 (头部属性, 用到的积木类型计数, 函数定义/调用)。"""
    import xml.etree.ElementTree as ET
    from collections import Counter
    src = path.read_text(encoding="utf-8-sig", errors="ignore")
    end = src.find("</xml>")
    if end < 0:
        raise ValueError("文件里找不到 </xml>，可能不是有效的 .mix")
    root = ET.fromstring(src[:end + 6])
    for n in root.iter():
        n.tag = n.tag.split("}")[-1]

    head = dict(root.attrib)
    types = Counter(b.get("type") for b in root.iter("block") if b.get("type"))
    shadows = Counter(b.get("type") for b in root.iter("shadow")
                      if b.get("type"))
    types.update(shadows)

    defs, calls = set(), set()
    for b in root.iter("block"):
        t = b.get("type")
        if t == "procedures_defnoreturn" or t == "procedures_defreturn":
            f = b.find("field[@name='NAME']")
            if f is not None and f.text:
                defs.add(f.text)
        elif t == "procedures_callnoreturn" or t == "procedures_callreturn":
            m = b.find("mutation")
            if m is not None and m.get("name"):
                calls.add(m.get("name"))
    return head, types, defs, calls


# ---------------------------------------------------------------- 输出

def render(path, head, types, defs, calls, idx, scanned, install):
    L = []
    A = L.append
    A("=" * 64)
    A("  .mix 积木类型校验")
    A("=" * 64)
    A(f"文件      : {path}")
    A(f"对照安装   : {install}")
    A(f"索引规模   : 扫描 {scanned} 个 js 文件，得到 {len(idx)} 个积木类型")
    A("")
    A("-" * 64)
    A("[文件头]")
    A("-" * 64)
    for k, v in head.items():
        A(f"  {k:<12} = {v}")

    A("")
    A("-" * 64)
    A(f"[积木类型] 共 {len(types)} 种")
    A("-" * 64)
    missing_def, missing_gen = [], []
    for t, c in sorted(types.items(), key=lambda x: -x[1]):
        rec = idx.get(t)
        if rec is None:
            A(f"  ✗ {t:<36} x{c:<3} 完全未定义")
            missing_def.append(t)
            missing_gen.append(t)
            continue
        ok_b = "✓" if rec["block"] else "✗"
        ok_g = "✓" if rec["gen"] else "✗"
        A(f"  {ok_b}{ok_g} {t:<36} x{c}")
        if not rec["block"]:
            missing_def.append(t)
        if not rec["gen"]:
            missing_gen.append(t)

    A("")
    A("-" * 64)
    A("[函数定义与调用]")
    A("-" * 64)
    A(f"  定义 : {', '.join(sorted(defs)) if defs else '(无)'}")
    A(f"  调用 : {', '.join(sorted(calls)) if calls else '(无)'}")
    undef = sorted(calls - defs)
    if undef:
        A(f"  [!] 调用了未定义的函数: {', '.join(undef)}")
    else:
        A("  ✓ 所有调用都有对应定义")

    A("")
    A("-" * 64)
    A("[结论]")
    A("-" * 64)
    if not missing_def and not missing_gen and not undef:
        rc = 0
        A("  ✓ 全部通过：所有积木类型都有定义和代码生成器，")
        A("    函数调用也都有定义。可以交付。")
        A("    注意：这仍不等于编译通过，建议在 Mixly 里编译一次确认。")
    else:
        rc = 1
        if missing_def:
            A(f"  ✗ 缺少积木定义({len(missing_def)}): {', '.join(missing_def)}")
        if missing_gen:
            A(f"  ✗ 缺少代码生成器({len(missing_gen)}): "
          f"{', '.join(missing_gen)}")
        if undef:
            A(f"  ✗ 未定义函数: {', '.join(undef)}")
        A("  这些类型在 Mixly 里打开会弹「未定义积木」错误，必须修正。")

    print("\n".join(L))
    return rc


def main():
    ap = argparse.ArgumentParser(
        description="校验 .mix 的积木类型在本机 Mixly 中是否可用",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mix", type=Path, help="要校验的 .mix 文件")
    ap.add_argument("--mixly", type=Path, default=None,
                    help="Mixly 安装目录（不填则自动搜索）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    if not args.mix.is_file():
        print(f"[!] 文件不存在：{args.mix}")
        return 1

    install = args.mixly if args.mixly else find_install()
    if not install or not app_dirs(install):
        print("[!] 未找到 Mixly 安装目录。")
        print("    请先跑 check_env.py 定位，或用 --mixly 指定：")
        print(f"      python verify_mix.py {args.mix} --mixly <安装目录>")
        return 1

    app = app_dirs(install)[0]
    idx, scanned = build_index(app, deadline=time.time() + 12)

    try:
        head, types, defs, calls = parse_mix(args.mix)
    except Exception as e:
        print(f"[!] 解析失败：{e}")
        return 1

    if args.json:
        print(json.dumps({
            "file": str(args.mix),
            "install": str(install),
            "header": head,
            "types": dict(types),
            "missing_definition": sorted(t for t in types if not (idx.get(t) or {}).get("block")),
            "missing_generator": sorted(t for t in types if not (idx.get(t) or {}).get("gen")),
            "undefined_calls": sorted(calls - defs),
        }, ensure_ascii=False, indent=2))
        bad = (sorted(t for t in types if not (idx.get(t) or {}).get("block"))
               or sorted(t for t in types if not (idx.get(t) or {}).get("gen"))
               or sorted(calls - defs))
        return 1 if bad else 0

    return render(args.mix, head, types, defs, calls, idx, scanned, install)


if __name__ == "__main__":
    sys.exit(main())
