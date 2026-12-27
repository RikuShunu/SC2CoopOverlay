import argparse, ctypes, logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import traceback
import engine
from overlay import Overlay, checked_config


class Diagnostic(logging.Formatter):
    """只保留异常类别和代码位置，避免文件路径和玩家数据出现在错误日志里。"""

    def format(self, record):
        text = f"{record.levelname} {record.module}.{record.funcName} L{record.lineno}"
        if record.exc_info and record.exc_info[0]:
            frames = traceback.walk_tb(record.exc_info[2])
            code = [f"{Path(f.f_code.co_filename).name} L{line}" for f, line in frames]
            text += " " + record.exc_info[0].__name__ + " " + " > ".join(code[-8:])
        return text


def create(argv=None):
    p = argparse.ArgumentParser()
    for k in ("demo", "test", "no-save", "no-hotkeys"):
        p.add_argument("--" + k, action="store_true")
    args = p.parse_args(argv)
    args.prestige = None
    if args.demo or args.test:
        args.no_save = args.no_hotkeys = True
    cfg = checked_config() if not args.test else dict(engine.DEFAULTS)
    return Overlay(args, engine.Tables(), cfg)


def run():
    ctypes.windll.user32.SetProcessDPIAware()
    engine.STATE.mkdir(exist_ok=True, parents=True)
    handler = RotatingFileHandler(
        engine.STATE / "overlay.log", maxBytes=500000, backupCount=1, encoding="utf8"
    )
    handler.setFormatter(Diagnostic())
    handler.setLevel(logging.WARNING)
    logging.basicConfig(level=logging.WARNING, handlers=[handler])
    try:
        app = create()
        app.root.report_callback_exception = lambda *e: logging.error("UI", exc_info=e)
        app.root.mainloop()
    except Exception:
        logging.exception("启动失败")
        ctypes.windll.user32.MessageBoxW(
            None, "启动失败，请检查本地日志。\n" + str(engine.STATE), "合作助手", 16
        )
        raise


if __name__ == "__main__":
    run()
