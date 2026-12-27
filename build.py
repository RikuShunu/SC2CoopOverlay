"""在 Windows x64 上构建单文件和可修改版。参见 DEVELOPING.md。"""
import argparse
import ast
import shutil
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from SC2CoopOverlay.release_version import VERSION

ROOT = Path(__file__).resolve().parent
APP = ROOT / "SC2CoopOverlay"
ONE = "SC2CoopOverlay-Win64"
EDIT = ONE + "-Editable"
EXTRA = ("README.md", "TESTING.md", "DEVELOPING.md", "NOTICE.md", "offline_suite.py", "build.py", "portable.py")
APP_DOCS = ("requirements.txt", "国服译名.md", "提醒语音清单.md")
TABLES = {"army", "commanders", "comps", "enemy_comp_weights", "field",
          "forecast", "map_rules", "peer", "schedules", "upgrade_rules"}
UI_DIRS = {"admiral", "bridge", "brood", "couple", "crew", "eclipse", "evolution",
           "forge", "ghost", "hierarch", "highlord", "imperial", "laboratory",
           "primal", "prophet", "pump", "queen", "workshop"}


def assets():
    """两个版本使用相同清单。遇到陌生文件先停止，避免连同个人配置一起分发。"""
    folder = APP / "data"
    required = {"assistant.ico", "passthrough.ico", "ocr_windows.ps1", "marker.png"}
    required.update(name + ".json" for name in TABLES)
    for file in sorted(folder.rglob("*")):
        name = file.relative_to(folder)
        if file.is_symlink() or not file.resolve().is_relative_to(folder.resolve()):
            raise ValueError(f"素材不允许引用外部路径，请检查 {name}")
        if not file.is_file():
            continue
        if len(name.parts) == 1 and file.name in required:
            required.remove(file.name)
        elif len(name.parts) == 2 and (
            (file.parent.name in UI_DIRS and file.suffix == ".png")
            or (file.parent.name == "voice" and file.suffix == ".wav")
        ):
            pass
        else:
            raise ValueError(f"请核对新增素材或移走非发行文件 {name}")
        yield file
    if required:
        raise ValueError(f"缺少程序数据 {sorted(required)}")


def modules():
    """启动器收集标准库和 GUI 依赖。录像协议在两个版本里按同一份清单打包。"""
    # “from ctypes import wintypes” 使用子模块，单看导入语句的包名会漏掉它。
    libs = {"ctypes.wintypes", "tkinter.ttk", "tkinter.font", "tkinter.messagebox", "PIL.ImageTk", "PIL.ImageGrab",
            "PIL.Image", "PIL.ImageOps", "PIL.ImageDraw", "PIL.ImageFont", "PIL.ImageChops"}
    for file in APP.glob("*.py"):
        if file.name.startswith("test") or file.stem in {"inputs_test", "regression"}:
            continue
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8-sig"))):
            names = []
            if isinstance(node, ast.Import):
                names = [i.name for i in node.names]
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                if name != "__future__" and name.partition(".")[0] in sys.stdlib_module_names:
                    libs.add(name)
    return sorted(libs)


def sources():
    for file in EXTRA:
        yield ROOT / file
    for name in APP_DOCS:
        yield APP / name
    yield from sorted(APP.glob("*.py"))
    for file in sorted((ROOT / "licenses").glob("*.txt")):
        yield file
    yield from sorted((ROOT / "docs").glob("*.png"))
    yield from assets()


def version_file(work, name):
    """将公开版版本号写入两个启动程序的 Windows 文件属性。"""
    from PyInstaller.utils.win32 import versioninfo as vi

    numbers = (*map(int, VERSION.split(".")), 0)
    descriptions = {
        "FileDescription": "SC2 合作助手" + (" · 可修改版" if name == EDIT else ""),
        "FileVersion": VERSION,
        "InternalName": name,
        "OriginalFilename": name + ".exe",
        "ProductName": "SC2 合作助手",
        "ProductVersion": VERSION,
    }
    strings = [vi.StringStruct(key, value) for key, value in descriptions.items()]
    info = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers, flags=0, fileType=1),
        kids=[
            vi.StringFileInfo([vi.StringTable("080404B0", strings)]),
            vi.VarFileInfo([vi.VarStruct("Translation", [0x0804, 1200])]),
        ],
    )
    target = work / "version.txt"
    target.write_text(str(info), encoding="utf-8")
    return target


def build(out, editable):
    from PyInstaller.__main__ import run
    name = EDIT if editable else ONE
    work = out / "temp" / name
    release = out / "dist"
    if editable and (release / name).exists():
        raise SystemExit("可修改版目录已存在。请用 --out 指定一个新的输出目录。")
    work.mkdir(parents=True, exist_ok=True)
    release.mkdir(parents=True, exist_ok=True)
    flags = [
        "--noconfirm", "--clean", "--windowed", "--noupx", "--log-level", "WARN",
        "--name", name, "--icon", str(APP / "data" / "assistant.ico"),
        "--version-file", str(version_file(work, name)),
        "--specpath", str(work), "--workpath", str(work), "--distpath", str(release),
    ]
    # 解析库按需加载。构建时缺包就停止，避免用户点开录像后才发现不能用。
    from importlib import import_module
    for module in ("mpyq", "s2protocol.versions.protocol98745", "sqlite3", "tkinter.filedialog"):
        import_module(module)
        flags.extend(["--hidden-import", module])
    flags += ["--collect-submodules", "s2protocol.versions"]
    for lib in ("numpy", "matplotlib", "scipy", "PyQt5", "IPython", "pytest"):
        flags.extend(["--exclude-module", lib])
    if editable:
        flags += ["--onedir", "--contents-directory", "runtime"]
        for lib in modules():
            flags.extend(["--hidden-import", lib])
        run(flags + [str(ROOT / "portable.py")])
        folder = release / name
        for item in sources():
            target = folder / item.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item, target)
        with ZipFile(release / (name + ".zip"), "w", ZIP_DEFLATED, compresslevel=6) as archive:
            for file in sorted(folder.rglob("*")):
                if file.is_file():
                    compression = ZIP_STORED if file.suffix == ".png" else ZIP_DEFLATED
                    archive.write(file, file.relative_to(release).as_posix(), compress_type=compression)
    else:
        flags += ["--onefile", "--add-data", f"{ROOT / 'NOTICE.md'};."]
        for item in assets():
            flags.extend(["--add-data", f"{item};{item.parent.relative_to(APP)}"])
        for item in sorted((ROOT / "licenses").glob("*.txt")):
            flags.extend(["--add-data", f"{item};licenses"])
        run(flags + [str(APP / "main.py")])
    print("构建完成", name, flush=True)


if __name__ == "__main__":
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise SystemExit("请使用 Windows 64 位 Python。")
    parser = argparse.ArgumentParser()
    parser.add_argument("target", choices=("onefile", "editable", "both"), default="both", nargs="?")
    parser.add_argument("--out", type=Path, default=ROOT / "build")
    args = parser.parse_args()
    for kind in ["onefile", "editable"]:
        if args.target in ("both", kind):
            build(args.out.resolve(), kind == "editable")
