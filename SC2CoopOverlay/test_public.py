"""公开版回归。仅使用生成的数据，不访问实际玩家资料。"""
from pathlib import Path
import json
import logging
import sys
import tempfile
from unittest.mock import patch

import engine
import main
import overlay


def check_logs():
    # 文件名、帐号、异常参数都不应该通过字符串插值进入诊断文件。
    hidden = "synthetic-user-999"
    try:
        raise OSError("private: " + hidden)
    except OSError:
        record = logging.LogRecord("qa", logging.ERROR, __file__, 20,
                                   "%s", (hidden,), sys.exc_info(), "check_logs")
    text = main.Diagnostic().format(record)
    assert "OSError" in text and "test_public.py" in text
    assert hidden not in text and str(Path(__file__).parent) not in text


def check_migration():
    with tempfile.TemporaryDirectory() as tmp:
        old = Path(tmp) / "test18fix" / "settings.json"
        old.parent.mkdir()
        value = dict(pet_zoom=123, commander="Horner", locked=True,
                     local_handle="1-S2-1-11", session_archive="dummy")
        old.write_text(json.dumps(value), encoding="utf8")
        with patch.object(engine, "STATE", Path(tmp) / engine.PROFILE):
            conf = overlay.checked_config()
            assert conf["pet_zoom"] == 123 and conf["commander"] == "Horner"
            assert not conf["locked"] and "session_archive" not in conf
            assert not conf["local_handle"]
            assert not engine.config_path().exists()
        assert json.loads(old.read_text(encoding="utf8")) == value


def check_data():
    tables = engine.Tables()
    assert len(tables.commanders) == 18 and len(tables.comps) == 19
    assert len(tables.rules) == 15 and len(tables.schedules) == 17
    for key, rule in tables.rules.items():
        for i in range(max(len(names) for _, names in rule["checks"])):
            slots = [""] * rule["total"]
            slots[:2] = ["player-one", "player-two"]
            for n, names in rule["checks"]:
                assert n >= 2
                slots[n] = names[i % len(names)]
            assert tables.detect(slots) == key, (key, i)
    for name, schedule in tables.schedules.items():
        assert "raw" not in schedule
        for e in schedule["events"]:
            assert type(e["t"]) is int and e["t"] > 0, (name, e)
            assert e["kind"] == ("wave" if e["wave"] else "event")
    for filename in ["peer", "forecast"]:
        for row in engine.read(filename).values():
            assert len(row) == 5 and row[0] >= 3
            assert all(isinstance(v, (int, float)) for v in row)


if __name__ == "__main__":
    check_logs()
    check_migration()
    check_data()
    print("Public diagnostic, settings migration, missions and aggregates OK")
