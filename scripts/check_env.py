#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mixly 环境自检 —— 通用版（Windows / macOS / Linux，Mixly 2.x / 3.x）

只读扫描：不写文件、不联网、不改任何配置。

用法：
    python check_env.py                    # 自动搜索本机 Mixly 安装
    python check_env.py <安装目录>          # 指定目录
    python check_env.py --project <项目目录> # 附带扫描项目里已有的 .mix，确定输出格式
    python check_env.py --json             # 输出机器可读结果

为什么要跑这个：
    Mixly 各版本、各系统的目录结构不一样，.mix 文件格式也不同。
    AI 只有知道真实安装路径，才能读到真正的积木定义与代码生成器，
    而不是凭积木名字猜字段名（例如 number_to_text_ 与 number_to_text
    差一个下划线，一个有生成器一个没有，猜错就编译不过）。
"""
import argparse
import json
import os
import platform
import re
import sys
import time
from collections import Counter
from pathlib import Path

# ---------------------------------------------------------------- 扫描策略

# 递归时跳过：子项极多或与 Mixly 无关，扫了只会拖慢速度
SKIP_DIRS = {
    "windows", "programdata", "system32", "syswow64", "winsxs", "perflogs",
    "appdata", "$recycle.bin", "system volume information", "recovery",
    "node_modules", ".git", ".svn", ".cache", "library", "caches",
    "contents",  # 不直接跳过，下面单独放行 Resources
}
# macOS .app 包里，只有这几个目录值得下钻
MAC_BUNDLE_KEEP = {"resources", "contents"}

# 搜索预算：宁可漏扫，也不要让人干等
TIME_BUDGET = 20.0     # 秒
DIR_BUDGET = 60000     # 目录数
MIX_SCAN_LIMIT = 800   # 最多抽样多少个 .mix 读文件头


# ---------------------------------------------------------------- 平台

def platform_info():
    s = platform.system()
    return {
        "system": s,
        "release": platform.release(),
        "machine": platform.machine(),
        "arch": "arm64" if platform.machine().lower() in ("arm64", "aarch64")
                else ("x64" if platform.machine().lower() in ("amd64", "x86_64")
                      else platform.machine()),
        "python": platform.python_version(),
        "kind": {"Windows": "windows", "Darwin": "mac", "Linux": "linux"}.get(s, s),
    }


def candidate_roots(kind, home):
    """按系统枚举 Mixly 可能出现的根目录。

    重要：Mixly 2.0 的 Mac / Linux 版是「解压到任意位置」运行的，
    官方安装脚本里并没有固定路径（见官方 一键更新.sh：cd [path]）。
    Windows 版也常被装到 D 盘桌面。因此只扫 /Applications 或
    C:\\Program Files 必然漏掉，必须连桌面、下载、文档一起扫。
    """
    r = []
    if kind == "windows":
        # 动态探测存在的盘符，而不是写死 C/D
        for d in "ABCDEFGHIJ":
            if os.path.exists(f"{d}:\\"):
                r += [Path(f"{d}:/"),
                      Path(f"{d}:/Program Files"),
                      Path(f"{d}:/Program Files (x86)")]
        r += [home / "Desktop", home / "Downloads", home / "Documents", home]
    elif kind == "mac":
        r += [Path("/Applications"), home / "Applications",
              home / "Desktop", home / "Downloads", home / "Documents",
              Path("/opt"), Path("/usr/local"), home]
    else:  # linux
        r += [home, home / "Desktop", home / "Downloads", home / "Documents",
              Path("/opt"), Path("/usr/local"), Path("/usr/share")]
    out, seen = [], set()
    for p in r:
        rp = str(p)
        if rp not in seen and p.is_dir():
            seen.add(rp)
            out.append(p)
    return out


# ---------------------------------------------------------------- 识别

def app_dirs(p: Path):
    """给定一个候选目录，返回它内部可能是 Electron app 目录的路径。

    覆盖三种情况：
      Windows/Linux 直接解压版 : <p>/resources/app
      macOS .app 包            : <p>/Contents/Resources/app
      旧版 / 其它打包方式       : <p>/app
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
    所以板卡目录是硬指标——必须命中，其余只是加分项：
        3.x : <app>/src/boards   （复数）
        2.x : <app>/board        （单数，见官方一键更新脚本
                                  resources/app/board/arduino_esp8266/...）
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


def walk_for_installs(roots, deadline):
    """广度优先搜索安装目录。带时间与目录数双预算。"""
    found, seen = [], set()
    visited = 0
    queue = [(r, 0) for r in roots]
    while queue:
        d, depth = queue.pop(0)
        if time.time() > deadline or visited > DIR_BUDGET:
            break
        visited += 1
        # 先判断自己
        for app in app_dirs(d):
            ok, ev = score_install(d, app)
            if ok:
                found.append({"install": d, "app": app, "evidence": ev})
                break
        if found and found[-1].get("install") == d:
            continue  # 已命中就不再下钻，避免扫到内部海量目录
        if depth >= 3:
            continue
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
            name = e.name
            low = name.lower()
            if low in SKIP_DIRS and low != "contents":
                continue
            if low == "contents":
                # Contents 只放行 Resources
                queue.append((Path(e.path) / "Resources", depth + 1))
                continue
            if name.startswith("."):
                continue
            rp = os.path.realpath(e.path)
            if rp in seen:
                continue
            seen.add(rp)
            queue.append((Path(e.path), depth + 1))
    # 去重
    out, s2 = [], set()
    for f in found:
        k = str(f["install"])
        if k not in s2:
            s2.add(k)
            out.append(f)
    return out


# ---------------------------------------------------------------- 版本探测

def read_version_file(install: Path):
    """<root>/version —— 注意：实测这里是 Electron 版本（如 19.0.6），
    不是 Mixly 版本，只作辅助线索，不要当版本号用。"""
    f = install / "version"
    if f.is_file():
        try:
            return f.read_text(encoding="utf-8", errors="ignore").strip()[:32]
        except OSError:
            return None
    return None


def read_pkg_version(app: Path):
    """app/package.json 的 version 字段。

    实测不可靠：本机目录名 Mixly3.0-win32-x64-rc0，package.json 却写 2.0rc3。
    """
    f = app / "package.json"
    if not f.is_file():
        return None
    try:
        t = f.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'"version"\s*:\s*"([^"]+)"', t)
        return m.group(1) if m else None
    except OSError:
        return None


def version_from_dirname(name: str):
    m = re.search(r"[Mm]ixly\s*(\d+\.\d+)", name) or re.search(r"(\d+\.\d+)", name)
    return m.group(1) if m else None


def scan_mix_versions(roots, limit=MIX_SCAN_LIMIT, deadline=None):
    """抽样统计 .mix 文件头的 version 属性 —— 这才是格式的真实依据。

    样本来源按优先级：先项目目录，再安装目录自带示例。
    返回 (Counter, 总数, board Counter)
    """
    ver, boards, n = Counter(), Counter(), 0
    for root in roots:
        if deadline and time.time() > deadline:
            break
        for p in Path(root).rglob("*.mix"):
            if n >= limit or (deadline and time.time() > deadline):
                break
            try:
                head = p.open(encoding="utf-8", errors="ignore").read(600)
            except OSError:
                continue
            n += 1
            m = re.search(r'version\s*=\s*["\']([^"\']*)["\']', head)
            ver[m.group(1) if m else "(无version属性)"] += 1
            mb = re.search(r'board\s*=\s*["\']([^"\']*)["\']', head)
            if mb:
                boards[mb.group(1)] += 1
        if n >= limit:
            break
    return ver, boards, n


def normalize_version(v: str):
    """'Mixly 3.0 rc0' -> ('3.0', 'rc0')"""
    m = re.search(r"(\d+\.\d+)", v or "")
    if not m:
        return None, None
    major = m.group(1)
    rest = (v or "")[m.end():].strip()
    return major, (rest or None)


def pick_target_format(ver_counter: Counter, source="安装目录自带样本"):
    """推荐输出格式版本。

    关于版本号的重要发现（实测 3.0 rc0 安装包里的 2630 个自带样本）：
        同一个板卡族的样本里，2.0 rc4 与 3.0 rc0 混着出现
        （如 Python ESP32-C2：rc4 x226 / 3.0rc0 x207），
        Arduino AVR 甚至还有 2.0 rc2、Beta11。
        说明文件头 version 只是「这个文件当年是用哪个版本存的」的标记，
        不是硬性格式约束，Mixly 读取时是兼容的。

    真正决定 .mix 能否打开的，是积木类型与输入名在本机是否有定义：
        mfile.js 的 parseMix() 会逐个检查
            if (Blockly.Blocks[i] && blocklyGenerator.forBlock[i]) continue;
            undefinedBlocks.push(i);   // 未定义就会弹错
        所以交付前请用 verify_mix.py 校验，比盯版本号有用得多。
    """
    known = [(k, c) for k, c in ver_counter.items() if k != "(无version属性)"]
    if not known:
        return None, f"{source}里没有可读的版本号"
    known.sort(key=lambda x: (-x[1], x[0]))
    top, cnt = known[0]
    major, tag = normalize_version(top)
    if not major:
        return None, f"无法解析样本版本号：{top}"
    # 同一个大版本可能有多个 tag（rc2/rc3/rc4），合并统计
    same = [c for k, c in known if normalize_version(k)[0] == major]
    total = sum(ver_counter.values())
    note = f"{source}中 {top} 出现最多（{cnt} 次）"
    note += "。注意：version 只是存盘来源标记，不是硬约束"
    return {
        "version": major,
        "tag": tag,
        "share": f"{sum(same)}/{total}",
    }, note


# ---------------------------------------------------------------- 目录详情

def find_board_roots(app: Path):
    """返回 (板卡根目录, 版本档位)。"""
    for rel in ["src/boards", "src/board", "boards", "board"]:
        d = app / rel
        if d.is_dir():
            return d, rel
    return None, None


def find_block_roots(app: Path):
    """找积木定义 / 代码生成器目录。两种布局都覆盖：

      3.x : src/boards/default_src/<board>/blocks  +  src/boards/default_src/arduino/generators
      2.x : src/board/<board>/block(s)             +  src/board/<board>/generator(s)
    """
    out = {"blocks": [], "generators": []}
    for base in [app / "src" / "boards" / "default_src",
                 app / "src" / "board",
                 app / "boards" / "default_src",
                 app / "board"]:
        if not base.is_dir():
            continue
        for bd in sorted(p for p in base.iterdir() if p.is_dir()):
            for b in ("blocks", "block"):
                d = bd / b
                if d.is_dir():
                    out["blocks"].append(str(d))
            for g in ("generators", "generator"):
                d = bd / g
                if d.is_dir():
                    out["generators"].append(str(d))
    return out


def find_lib_dirs(install: Path):
    libs = []
    for rel in ["arduino-cli/libraries",
                "arduino-cli/Arduino15/libraries",
                "portable/sketchbook/libraries"]:
        d = install / rel
        if d.is_dir():
            libs.append(d)
    return libs


def find_cli(install: Path):
    for rel in ["arduino-cli/arduino-cli.exe", "arduino-cli/arduino-cli",
                "arduino-cli/bin/arduino-cli.exe", "arduino-cli/bin/arduino-cli"]:
        f = install / rel
        if f.is_file():
            return str(f)
    return None


def find_mfile(app: Path):
    """mfile.js 里写着 .mix 的保存/解析规则，是最权威的格式说明。"""
    hits = []
    for p in app.rglob("mfile.js"):
        hits.append(str(p))
        if len(hits) >= 5:
            break
    return hits


def inspect_install(install: Path, project=None):
    info = {"install": str(install)}
    apps = app_dirs(install)
    if not apps:
        return None
    app = apps[0]
    info["app_dir"] = str(app)

    s, ev = score_install(install, app)
    info["evidence"] = ev

    # 版本线索：多来源并列，不自动拍板
    info["version_clues"] = {
        "dir_name": version_from_dirname(install.name),
        "package_json": read_pkg_version(app),
        "version_file(electron)": read_version_file(install),
    }

    broot, brel = find_board_roots(app)
    info["board_root"] = str(broot) if broot else None
    info["layout"] = f"Mixly 3.x（{brel}）" if brel and "boards" in brel \
        else (f"Mixly 2.x（{brel}）" if brel else "未知")
    if broot:
        # 打包后的实际板卡在 default/ 下；源码在 default_src/ 下
        names = sorted(p.name for p in broot.iterdir() if p.is_dir())
        info["board_entries"] = names
        # 真正的板卡列表优先取打包目录
        dflt = broot / "default"
        if dflt.is_dir():
            info["boards"] = sorted(p.name for p in dflt.iterdir() if p.is_dir())
        else:
            info["boards"] = [n for n in names if not n.startswith("default")]

    info.update(find_block_roots(app))
    info["libraries"] = [str(d) for d in find_lib_dirs(install)]
    info["arduino_cli"] = find_cli(install)
    info["mfile_js"] = find_mfile(app)

    # 格式基准：项目自带的 .mix 优先级最高（那就是学生实际要打开的版本），
    # 扫不到再退回安装目录自带的示例。
    ver, boards, total = Counter(), Counter(), 0
    basis = "安装目录自带样本"
    if project and Path(project).is_dir():
        ver, boards, total = scan_mix_versions([project],
                                               deadline=time.time() + 5)
        # 项目文件通常只有几个，抽样上限放宽到全部
        if total:
            basis = f"项目文件（{Path(project).name}）"
    if not total:
        ver, boards, total = scan_mix_versions([install],
                                               deadline=time.time() + 8)
        basis = "安装目录自带样本"

    info["format_baseline"] = {
        "sampled": total,
        "basis": basis,
        "versions": dict(ver.most_common(8)),
        "boards": dict(boards.most_common(6)),
    }
    tgt, why = pick_target_format(ver, basis)
    info["recommended_format"] = tgt
    info["recommended_reason"] = why
    return info


# ---------------------------------------------------------------- 输出

def render(info, pinfo, project=None):
    L = []
    A = L.append
    A("=" * 64)
    A("  Mixly 环境自检报告（通用版 Win/Mac/Linux · 2.x/3.x）")
    A("=" * 64)
    A(f"系统      : {pinfo['system']} {pinfo['release']}  [{pinfo['arch']}]")
    A(f"Python    : {pinfo['python']}")
    if project:
        A(f"项目目录  : {project}")

    if not info:
        A("")
        A("[!] 未找到 Mixly 安装目录。")
        A("")
        A("    可以这样做：")
        A("      1) 打开 Mixly，随便新建/打开一个图形程序")
        A("      2) 点「保存」，得到一个 .mix 文件")
        A("      3) 再把那个目录用参数传给本脚本：")
        A("           python check_env.py <Mixly安装目录>")
        A("")
        A("    说明：这份空白 .mix 就是最准确的格式模板，")
        A("    AI 照着它的文件头生成，兼容性最好。")
        return "\n".join(L)

    A("")
    A("-" * 64)
    A("[1] Mixly 安装目录")
    A("-" * 64)
    A(f"  路径     : {info['install']}")
    A(f"  识别依据 : {', '.join(info['evidence'])}")
    A(f"  布局     : {info['layout']}")
    vc = info["version_clues"]
    A(f"  版本线索 : 目录名={vc['dir_name'] or '无'}"
      f" / package.json={vc['package_json'] or '无'}")
    A(f"             version文件={vc['version_file(electron)'] or '无'}"
      f"（Electron 版本，非 Mixly 版本）")
    vals = {str(vc['dir_name']), str(vc['package_json'])}
    if vc['dir_name'] and vc['package_json'] and vals != {"None"} and \
            len({v for v in vals if v != "None"}) > 1:
        A("             [!] 来源不一致，请以 Mixly「关于」页面为准")
    if info.get("board_root"):
        A(f"  板卡根   : {info['board_root']}")
    if info.get("boards"):
        bs = info["boards"]
        A(f"  可用板卡 : {len(bs)} 个 —— " +
          ", ".join(bs[:10]) + (" ..." if len(bs) > 10 else ""))

    A("")
    A("-" * 64)
    A("[2] 积木定义与代码生成目录（AI 需要读这里）")
    A("-" * 64)
    for d in info.get("blocks", [])[:6]:
        A(f"  积木定义 : {d}")
    for d in info.get("generators", [])[:6]:
        A(f"  代码生成 : {d}")
    if not info.get("blocks") and not info.get("generators"):
        A("  [!] 未找到，AI 只能凭经验生成，字段出错风险高")
    if info.get("mfile_js"):
        A(f"  格式规则 : {info['mfile_js'][0]}")

    A("")
    A("-" * 64)
    A("[3] .mix 格式基准（决定输出用哪个版本）")
    A("-" * 64)
    fb = info.get("format_baseline", {})
    A(f"  依据来源 : {fb.get('basis','')}")
    A(f"  抽样     : {fb.get('sampled', 0)} 个 .mix")
    if fb.get("versions"):
        for k, v in fb["versions"].items():
            A(f"              {k:<22} x{v}")
    if fb.get("boards"):
        A("  样本板卡 :")
        for k, v in list(fb["boards"].items())[:5]:
            A(f"              {k:<40} x{v}")
    rf = info.get("recommended_format")
    if rf:
        A(f"  ★ 输出版本: {rf['version']}"
          f"{(' ' + rf['tag']) if rf.get('tag') else ''}"
          f"  （占比 {rf['share']}）")
        A(f"    说明    : {info.get('recommended_reason','')}")
    else:
        A(f"  [!] {info.get('recommended_reason','')}")
        A("      建议：从 Mixly 保存一份空白 .mix 给 AI 当模板。")
    A("  → 版本号不保证能打开；交付前跑 verify_mix.py 校验积木类型。")

    A("")
    A("-" * 64)
    A("[4] 编译工具链")
    A("-" * 64)
    A(f"  arduino-cli : {info.get('arduino_cli') or '[!] 未找到'}")
    if info.get("libraries"):
        A("  库目录      :")
        for d in info["libraries"]:
            try:
                names = sorted(p.name for p in Path(d).iterdir() if p.is_dir())
            except OSError:
                names = []
            A(f"    - {d}  ({len(names)} 个)")
    else:
        A("  库目录      : [!] 未找到")

    A("")
    A("-" * 64)
    A("[5] 直接复制下面这段给 AI")
    A("-" * 64)
    A(f"    Mixly 安装目录：{info['install']}")
    A(f"    布局：{info['layout']}")
    if rf:
        A(f"    输出格式：.mix {rf['version']}"
          f"{(' ' + rf['tag']) if rf.get('tag') else ''}")
    if info.get("boards"):
        A(f"    板卡：{', '.join(info['boards'][:8])}")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(
        description="Mixly 环境自检（跨平台通用）",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?", type=Path,
                    help="Mixly 安装目录（不填则自动搜索）")
    ap.add_argument("--project", type=Path,
                    help="项目目录，用于确定 .mix 输出格式")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    pinfo = platform_info()
    deadline = time.time() + TIME_BUDGET

    if args.path:
        hits = [{"install": args.path, "app": a}
                for a in app_dirs(args.path)]
        if not hits:
            print(f"[!] 指定路径不像 Mixly 安装目录：{args.path}")
            print("    期望结构：<目录>/resources/app/  "
                  "（macOS 为 <目录>/Contents/Resources/app/）")
            return 1
    else:
        roots = candidate_roots(pinfo["kind"], Path.home())
        hits = walk_for_installs(roots, deadline)

    results = []
    for h in hits:
        r = inspect_install(h["install"], args.project)
        if r:
            results.append(r)

    if args.json:
        print(json.dumps({"platform": pinfo, "installs": results},
                         ensure_ascii=False, indent=2))
        return 0 if results else 1

    print(render(results[0] if results else None, pinfo, args.project))
    if len(results) > 1:
        print()
        print(f"另有 {len(results)-1} 处安装：")
        for r in results[1:]:
            print(f"  - {r['install']}  [{r['layout']}]")
    return 0 if results else 1


if __name__ == "__main__":
    sys.exit(main())
