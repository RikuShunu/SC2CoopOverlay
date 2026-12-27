"""战网参数回归。全部文件和写操作限定在临时目录，无需关闭真正的客户端。"""

from copy import deepcopy
import ctypes
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import battle_net as net
import engine
import main

CN, GLOBAL = "s2_cn", "s2"
FIELD = net.FIELD


def fixture(args=None):
    cn = {"LastPlayed": "42", "nested": {FIELD: "leave me"}}
    if args is not None:
        cn[FIELD] = args
    return {
        "Games": {
            GLOBAL: {FIELD: "-enUS", "LastPlayed": "7"},
            "s2_ptr": {FIELD: "-ptr", "LastPlayed": "70"},
            CN: cn,
            "other": {FIELD: "其他游戏"},
        },
        "对照": ["不要改", True, 88],
    }


def encode(data):
    return (
        json.dumps(data, indent=4, ensure_ascii=False)
        .replace("\n", "\r\n")
        .encode("utf-8-sig")
    )


def parameters():
    for args in (
        None,
        "",
        "  ",
        "-fps 60   ",
        '-lang zhCN\t-option "两个 字"',
        r'-path "C:\My Games\星际" -X',
        '-label "abc -clientapi 123"',
        "-clientapix 123",
        '-foo "a{b},c"',
    ):
        before = fixture(args)
        expected = deepcopy(before)
        raw = encode(before)
        status, result = net.plan(raw, CN)
        assert status.state == "add"
        dest = (
            (args or "")
            + (" " if args and args[-1] not in " \t" else "")
            + net.ARGUMENT
        )
        expected["Games"][CN][FIELD] = dest
        assert json.loads(result) == expected
        assert result.startswith(b"\xef\xbb\xbf") and result.count(
            b"\r\n"
        ) >= raw.count(b"\r\n")
        if args is not None:
            assert result.replace((dest[len(args) :]).encode(), b"", 1) == raw
        assert net.plan(result, CN)[0].state == "ready"
        assert net.plan(result, CN)[1] is None
    for arg in ("-clientapi 6119", '-CLIENTAPI "6119" -f', "  -foo\t-clientapi  6119 "):
        status, result = net.plan(encode(fixture(arg)), CN)
        assert status.state == "ready" and result is None
    for arg in (
        "-clientapi 6222",
        "-clientapi",
        "-clientapi=9999",
        "--clientapi:5000",
        "-clientapi 6119 -CLIENTAPI 6119",
        '-foo "open',
        "-clientapi 61190",
    ):
        status, result = net.plan(encode(fixture(arg)), CN)
        assert status.state == "conflict" and result is None
    raw = b' { "Games" : { "s2" : {} } } '
    status, result = net.plan(raw)
    assert (
        status.region == GLOBAL
        and json.loads(result)["Games"][GLOBAL][FIELD] == net.ARGUMENT
    )
    raw = rb'{"Games":{"s2_cn":{"AdditionalLaunchArguments":"-lang \u4e2d\/en"}}}'
    assert net.plan(raw, CN)[1].replace(b" -clientapi 6119", b"") == raw
    other = fixture()
    other["Games"][GLOBAL]["LastPlayed"] = "99"
    assert net.plan(encode(other))[0].region == GLOBAL
    print(
        "append, quoted paths, escaped data, BOM/CRLF, numeric conflicts, idempotence and region choice OK"
    )


def disk(folder, p):
    assert net.check().state == "missing"
    for bad in (
        b"{",
        b'{"Games":{},"Games":{}}',
        b"[]",
        b"\xff\xff",
        b'{"Games":{"s2_cn":{"AdditionalLaunchArguments":42}}}',
    ):
        p.write_bytes(bad)
        assert net.check(CN, apply=True).state == "invalid" and p.read_bytes() == bad
    for change in ({}, {"s2_ptr": {}}, {GLOBAL: {}}):
        p.write_text(json.dumps({"Games": change}))
        assert net.check(CN, apply=True).state == "missing"
    for arg in ("-clientapi 6119", "-clientapi 9988"):
        raw = encode(fixture(arg))
        p.write_bytes(raw)
        assert net.check(CN, apply=True).state in ("ready", "conflict")
        assert p.read_bytes() == raw and list(folder.iterdir()) == [p]
    first = encode(fixture("-novid"))
    p.write_bytes(first)
    with patch.object(net, "launcher_running", side_effect=[False, True]):
        assert net.check(CN, apply=True).state == "waiting"
    assert p.read_bytes() == first and list(folder.iterdir()) == [p]
    with patch.object(net, "launcher_running", return_value=False):
        updated = encode(fixture("-novid -fps 72"))
        p.write_bytes(updated)
        assert net._commit(p, first, net.plan(first, CN)[1]) == "changed"
        with patch.object(net.kernel, "ReplaceFileW", return_value=False):
            assert net.check(CN, apply=True).state == "busy"
        assert p.read_bytes() == updated and list(folder.iterdir()) == [p]
        assert net.check(CN, apply=True).state == "saved"
        assert json.loads(p.read_bytes()) == fixture("-novid -fps 72 -clientapi 6119")
        assert net.check(CN, apply=True).state == "ready"
        backups = list(folder.glob("*.bak"))
        assert len(backups) == 1 and backups[0].read_bytes() == updated
        assert net.check(GLOBAL, apply=True).state == "saved"
        assert len(list(folder.glob("*.bak"))) == 2
        now = json.loads(p.read_bytes())["Games"]
        assert now[GLOBAL][FIELD] == "-enUS -clientapi 6119"
        assert now[CN][FIELD] == "-novid -fps 72 -clientapi 6119"
    print(
        "missing, damaged, PTR, busy, concurrent edit, simulated replace failure, real Windows backup and reread OK"
    )


def panel(p):
    p.write_bytes(encode(fixture("-b 2")))
    a = main.create(["--test"])
    a.root.attributes("-alpha", 0)
    bar = a.launch_row
    errors = []
    a.root.report_callback_exception = lambda *e: errors.append(e)
    try:
        a.root.update()
        assert bar.current.state == "add" and bar.current.region == CN
        assert bar.button.winfo_ismapped() and not a.subline.winfo_ismapped()
        a.args.test = False  # 使用真实按钮，外层已将配置路径限定到测试目录。
        with patch.object(net, "launcher_running", return_value=True) as running:
            bar.menu.invoke(1)
            assert bar.current.region == GLOBAL
            bar.menu.invoke(0)
            bar.button.invoke()
            assert bar.current.state == "waiting" and bar.job
            bar.button.invoke()
            assert bar.current.state == "add" and not bar.job
            bar.button.invoke()
            a._toggle_collapsed()
            assert not bar.job and not bar.box.winfo_ismapped()
            a._toggle_collapsed()
            assert bar.current.state == "add"
            bar.button.invoke()
            p.write_bytes(encode(fixture('-b 2 -path "two words"')))
            running.return_value = False
            # Tk 定时器实际执行，检查等待期间新加的选项也保留了。
            a.root.after(1850, a.root.quit)
            a.root.mainloop()
            assert bar.current.state == "saved" and not bar.job
            assert json.loads(p.read_bytes()) == fixture(
                '-b 2 -path "two words" -clientapi 6119'
            )
            bar.button.invoke()
            assert bar.current.state == "ready"
            p.write_bytes(encode(fixture("-clientapi 6300")))
            bar.button.invoke()
            assert bar.current.state == "conflict"
            a.args.test = True
            a._start_game(engine.GameSnapshot(30, "往日神庙-A"))
            a.root.update()
            assert not bar.box.winfo_ismapped() and a.subline.winfo_ismapped()
            a._end_game()
            a.root.update()
            assert bar.box.winfo_ismapped()
            assert not errors, errors
    finally:
        a.args.test = True
        a.shutdown()
    print(
        "Tk: region, cancel, collapse, delayed append, fresh settings, conflict, in-game hide and return OK"
    )


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    parameters()
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        path = folder / "Battle.net.config"
        with patch.object(net, "config_path", return_value=path):
            disk(folder, path)
            panel(path)
