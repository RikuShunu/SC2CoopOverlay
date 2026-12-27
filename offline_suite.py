"""每个脚本单独执行。临时目录、用户目录和配置目录均隔离，不允许游戏或联网操作。"""

import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "SC2CoopOverlay"
ENTRY = """
from pathlib import Path
import sys, os, runpy
scratch = Path(os.environ['TEMP']).resolve()
blocked = []
def verify(kind, args):
    if kind in {'socket.connect','socket.getaddrinfo','subprocess.Popen','os.startfile','os.system'}:
        blocked.append(kind)
        raise PermissionError('离线保护 '+kind)
    if kind=='open' and isinstance(args[0], (str, bytes)):
        name, mode, flags = args
        if flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC):
            track = Path(os.fsdecode(name)).resolve()
            if not track.is_relative_to(scratch) and track.name.lower() != 'nul':
                blocked.append('write')
                raise PermissionError('隔离范围以外写入')
sys.addaudithook(verify)
import battle_net
def unexpected_process_check():
    blocked.append('launcher')
    raise AssertionError('意外访问启动器')
battle_net.launcher_running = unexpected_process_check
testfile = Path(sys.argv[1]).resolve()
if testfile.name == "regression.py":
    os.chdir(scratch)
runpy.run_path(str(testfile),run_name='__main__')
assert not blocked, blocked
"""


def execute(test):
    since = time.monotonic()
    with tempfile.TemporaryDirectory(dir=HERE, prefix="sandbox-") as sandbox:
        env = dict(os.environ)
        for field in (
            "APPDATA",
            "LOCALAPPDATA",
            "USERPROFILE",
            "TEMP",
            "TMP",
            "TMPDIR",
            "HOME",
        ):
            env[field] = sandbox
        env.update(
            PYTHONUTF8="1",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=str(ROOT),
        )
        try:
            result = subprocess.run(
                [sys.executable, "-B", "-u", "-c", ENTRY, test.name],
                cwd=ROOT,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=480,
                check=False,
            )
            text = (
                result.stdout.decode("utf8", errors="replace")
                .replace(sandbox, "<TEMP>")
                .replace(str(ROOT), "<APP>")
            )
            ok = (
                result.returncode == 0
                and "Traceback (most recent call last)" not in text
            )
        except subprocess.TimeoutExpired:
            text, ok = "timeout", False
        return {
            "name": test.name,
            "ok": ok,
            "seconds": round(time.monotonic() - since, 2),
            "log": text,
        }


def main():
    jobs = sorted(ROOT.glob("test*.py"))
    if not sys.argv[1:]:
        jobs.append(ROOT / "regression.py")
    if sys.argv[1:]:
        if "regression.py" in sys.argv[1:]:
            jobs.append(ROOT / "regression.py")
        missing = set(sys.argv[1:]) - {job.name for job in jobs}
        if missing:
            raise SystemExit(f"找不到离线测试 {sorted(missing)}")
        jobs = [job for job in jobs if job.name in sys.argv[1:]]
    jobs.sort(
        key=lambda p: (
            p.name
            not in ("test_switching.py", "test_visual_edges.py", "test_tychus_ui.py")
        )
    )
    print("total", len(jobs), flush=True)
    report = []
    target = HERE / ("suite-part.json" if sys.argv[1:] else "suite-full.json")
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for future in concurrent.futures.as_completed(
            [pool.submit(execute, job) for job in jobs]
        ):
            row = future.result()
            report.append(row)
            print(row["name"], row["ok"], row["seconds"], flush=True)
            if not row["ok"]:
                print(row["log"][-700:], flush=True)
            target.write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
            )
    print("passed", sum(r["ok"] for r in report), "of", len(jobs), flush=True)
    if not jobs or not all(r["ok"] for r in report):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
