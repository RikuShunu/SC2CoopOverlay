"""可修改版入口。只加载同一解压目录中的程序，不查找用户安装的 Python。"""
from pathlib import Path
import ctypes
import importlib
import sys


def start():
    root = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    app = root / "SC2CoopOverlay"
    if not (app / "main.py").is_file() or not (app / "data" / "commanders.json").is_file():
        raise FileNotFoundError("SC2CoopOverlay")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(app))
    # 不把应用本身打进启动器。修改模块后再次启动即可读到新版本。
    entry = importlib.import_module("main")
    if Path(entry.__file__).resolve().parent != app:
        raise ImportError("main")
    entry.run()


if __name__ == "__main__":
    try:
        start()
    except Exception as exc:
        tip = "请先完整解压，保留启动器同级的 runtime 和 SC2CoopOverlay 目录。"
        if isinstance(exc, SyntaxError):
            tip = f"请检查 {Path(exc.filename or 'main.py').name} 第 {exc.lineno} 行。"
        elif isinstance(exc, ImportError):
            tip = "请确认程序文件齐全。引入新依赖后需重新打包运行库。"
            if exc.name and all(part.isidentifier() for part in exc.name.split(".")):
                tip += f"\n无法加载模块 {exc.name}"
        ctypes.windll.user32.MessageBoxW(
            None, f"{tip}\n错误类型 {type(exc).__name__}", "合作助手 · 可修改版", 16
        )
        raise SystemExit(1)
