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


def check_update():
    # 0.8.0 用户保留原偏好。只用过试用版时才继承该目录，且不迁移身份字段。
    with tempfile.TemporaryDirectory() as tmp:
        current = Path(tmp) / "public" / "settings.json"
        trial = Path(tmp) / "radar-preview" / "settings.json"
        trial.parent.mkdir()
        trial.write_text(json.dumps(dict(pet_x=-850, pet_zoom=155, local_handle="dummy",
                                        train_alerts=False, wave_radar=False)), encoding="utf8")
        saved = trial.read_bytes()
        with patch.object(engine, "STATE", current.parent):
            assert engine.PROFILE == "public" and engine.config_path() == current
            cfg = overlay.checked_config()
            assert (cfg["pet_x"], cfg["pet_zoom"]) == (-850, 155)
            assert not (cfg["train_alerts"] or cfg["wave_radar"] or cfg["local_handle"])
            assert not current.exists()
            current.parent.mkdir()
            current.write_text(json.dumps(dict(pet_zoom=120, sound=False, pet_x=-126, lead_seconds=10)), encoding="utf8")
            old = current.read_bytes()
            cfg = overlay.checked_config()
            assert (cfg["pet_x"], cfg["pet_zoom"], cfg["lead_seconds"]) == (-126, 120, 10)
            assert not cfg["sound"]
            assert cfg["wave_radar"] and cfg["train_alerts"] and cfg["auto_mutators"]
            assert current.read_bytes() == old and trial.read_bytes() == saved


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
    check_update()
    check_data()
    print("Public diagnostic, settings migration, missions and aggregates OK")
