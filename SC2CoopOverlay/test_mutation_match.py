"""突变匹配的正反例、本局唯一提醒、过期、手动取消和跨局清理。"""
import engine
import live
import main
import mutation_watch as mw


def proof(tag, icon):
    label = b"Mutators." + tag.encode()
    return len(label).to_bytes(2, "little") + label, b"Assets\\Textures\\" + icon.encode() + b"_coop.dds\x00"


def values(active, peak, slot=2):
    row, seen = [(0, 0, 0)] * 4, [0] * 4
    row[slot], seen[slot] = (active, 0, 0), peak
    return {"unit": {mw.UNIT: row}, "created": {mw.UNIT: seen}}


def checked():
    data = values(2, 3)
    blob = b"CT_IN_Reanimators MutatorVoidReanimator CT_IN_DropPods"
    assert mw.read(blob, data, set()) is None
    for key, (tag, icon, _) in mw.PROVEN.items():
        entry, picture = proof(tag, icon)
        for b in (entry, picture, entry[2:] + picture, entry + picture[:-1]):
            assert mw.read(b, data, set()) is None
        assert mw.read(entry + picture, data, set()).flags == {key}
        blob += entry + picture
    assert mw.read(blob, data, set()).alive == 2
    assert mw.read(blob, data, {("unit", mw.UNIT)}).alive is None
    for d in (values(0, 0), values(1, 2, 1), values(4, 5), values(2, 1), values(1, 1, 3)):
        assert mw.read(blob, d, set()).alive is None
    assert mw.read(blob, values(0, 4), set()).alive == 0
    sample = mw.read(blob, data, set())
    w = mw.Watch()
    assert not w.observe(sample, 50, 120)
    assert not w.observe(sample, 60, 30)
    assert w.observe(sample, 150, 150) == set(mw.PROVEN)
    assert not w.observe(sample, 150, 151)
    assert w.reading(185) == 2 and w.reading(186) is None
    clips = []
    w.speak(150, True, None, True, lambda n: False)
    w.speak(150, True, None, True, clips.append)
    w.speak(151, True, None, True, clips.append)
    assert clips == ["mut_reanimator"]
    for s in (180, 210, 240, 270):
        w.observe(sample, s, s)
        assert not w.notice(s)
    w.speak(279.99, True, None, True, clips.append)
    w.speak(280, True, None, True, lambda n: False)
    w.speak(281, True, None, True, clips.append)
    w.speak(289, True, None, True, clips.append)
    w.speak(290, True, None, True, clips.append)
    assert clips == ["mut_reanimator", "mut_deploy"]
    w.observe(mw.Sample(sample.flags, 3), 300, 311)
    assert not w.notice(311)
    return sample


def missing_counts():
    # 上一次有效值、这一帧能否显示、是否应该提醒，三件事各自验证。
    for series, expected in (
        ([2, None, 2], [0]),
        ([2, None, 1], [0]),
        ([2, None, 3], [0, 2]),
        ([2, None, 0, 1], [0, 3]),
        ([None, None, 1, 1], [2]),
        ([3, None, None, 3, 0, None, 1], [0, 6]),
        ([2, -1, True, 5, 2], [0]),
    ):
        watch, events = mw.Watch(), []
        for index, n in enumerate(series):
            t = 120 + index * 30
            watch.observe(mw.Sample(frozenset({"revive"}), n), t, t)
            value = n if type(n) is int and 0 <= n <= 4 else None
            assert watch.reading(t) == value
            assert watch.notice(t) == (index in expected)
            for delay in (0, 1, 9, 10, 29):
                watch.speak(t + delay, False, None, True, lambda key: events.append((index, key)))
        assert events == [(i, "mut_reanimator") for i in expected], series
    watch = mw.Watch()
    watch.observe(mw.Sample(frozenset({"revive"}), 2), 30, 30)
    watch.observe(mw.Sample(frozenset({"deploy"}), 4), 60, 60)
    assert watch.reading(60) is None and not watch.notice(60)
    watch.observe(mw.Sample(frozenset({"revive"}), 2), 90, 90)
    assert watch.reading(90) == 2 and not watch.notice(90)


def review(a, sample):
    def tick(t, n):
        a._handle_snapshot(engine.GameSnapshot(t, "亡者之夜"), "已连接")
        frame = live.Frame(t, None, cid="Nova", slot=0, prestige=3, lines={},
                           factors=mw.Sample(sample.flags, n))
        a.apply_live(a._sync_token, frame)
        a.refresh_clock()

    tick(1, None)
    assert a.preferences["deploy"].get() and a.preferences["revive"].get()
    assert "丧尸大战" in a.factor_note.cget("text")
    assert not a.revive_controls.winfo_manager()
    if not a.collapsed:
        a._toggle_collapsed()
    tick(150, 1)
    assert "虚空重生者 ×1" in a._speech[1]
    tick(180, 1)
    assert "上次同步 1/4" in a._speech[2]
    tick(210, None)
    assert "待同步" in a.mutdetail["revive"].cget("text")
    tick(240, 1)
    assert "上次同步 1/4" in a._speech[2] and not a._factors.notice(240)
    tick(280, 1)
    assert a._dial_text == "00:10" and "进攻部署" in a._speech[1]
    a.preferences["deploy"].set(False)
    tick(310, 1)
    assert not a.preferences["deploy"].get()
    tick(340, 4)
    assert "虚空重生者 ×4" in a._speech[1]
    tick(370, 4)
    assert "虚空重生者 ×4" not in a._message
    a.preferences["auto_mutators"].set(False)
    a.apply_prefs()
    tick(400, 2)
    assert not a._factors.detected and not a.preferences["revive"].get()
    assert a.revive_controls.winfo_manager()
    a.preferences["auto_mutators"].set(True)
    a.apply_prefs()
    tick(430, 3)
    assert a._factors.detected == set(mw.PROVEN)
    a._end_game()
    assert not a._factors.detected and not any(a.preferences[k].get() for k in a.mutations)
    print("Confirmed pairs, no catalog false positives, snapshot counts and user controls OK")


if __name__ == "__main__":
    state = checked()
    missing_counts()
    app = main.create(["--test"])
    app.root.withdraw()
    app.cfg.update(sound=False, voice=False, suggest_first=False)
    try:
        review(app, state)
    finally:
        app.shutdown()
