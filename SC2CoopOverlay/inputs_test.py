"""不需要启动游戏。只在本地随机端口模拟游戏状态，关键帧用临时文件模拟。"""

from pathlib import Path
import http.server, json, threading, queue, os, time, tempfile
from unittest.mock import patch
import engine as e, overlay, main
from ui import read_count
from PIL import Image, ImageGrab, ImageDraw, ImageFont


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/game":
            self.send_error(404)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(reply[self.path]).encode())


reply = {
    "/ui": {"activeScreens": []},
    "/game/": {
        "players": [{"result": "Undecided"}] * 2,
        "map": "克哈裂痕",
        "displayTime": 105.25,
    },
}
with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    original = e.http.client.HTTPConnection
    with patch.object(
        e.http.client,
        "HTTPConnection",
        lambda host, port, timeout: original(host, server.server_port, timeout=timeout),
    ):
        s = e.read_game()
        assert s.in_game and s.map_hint == "克哈裂痕" and s.display_time == 105.25
        reply["/game/"]["isReplay"] = True
        assert not e.read_game().in_game
        reply["/ui"]["activeScreens"] = ["ScreenScore"]
        assert not e.read_game().in_game
    server.shutdown()
print("local API OK")
a = main.create(["--test"])
a.root.attributes("-alpha", 0)
a.demo_btn.invoke()
assert a.demo and a.collapsed
a._toggle_collapsed()
a.demo_btn.invoke()
assert not a.demo and not a.in_game and not a.track_levels
a._start_game(s)
assert a.current_map == "克哈裂痕"
a._mark_upgrade("ground_attack")
end = a._research["Artanis:ground_attack"]
a.game_time = end - 5
a.changed()
assert "快升好了" in a._message
a.game_time = end + 59
a.changed()
assert not a._idle
a.game_time = end + 60
a.changed()
assert a._idle
a._mark_upgrade("ground_attack")
assert not a._idle
a._mark_upgrade("ground_attack")
a.game_time = a._research["Artanis:ground_attack"] + 60
a.changed()
assert not a._idle
a.shutdown()
print("button and timing OK")
with (
    tempfile.TemporaryDirectory() as tmp,
    patch.dict(os.environ, {"LOCALAPPDATA": tmp}),
):
    folder = Path(tmp) / "Temp/StarCraft II/TempKeyFrameP1"
    folder.mkdir(parents=True)
    stop = threading.Event()
    q = queue.Queue()
    worker = threading.Thread(
        target=e.scan_frames,
        args=(stop, q.put, 9, a.data, "5-S2-1-12", overlay.ChangeWait),
        daemon=True,
    )
    worker.start()
    try:
        time.sleep(0.2)
        (folder / "401Sync").write_bytes(
            b"5-S2-1-12\0Horner\0"
            + b"\0" * 200
            + b" HHVehicleAndShipWeaponsLevel2 ProtossGroundArmorsLevel3"
        )
        event = q.get(timeout=5)
        assert event[:2]==("live",9) and event[2].lines is None, event  # 散落名称不是升级
    finally:
        stop.set()
        worker.join(2)
        assert not worker.is_alive()
print("Windows watcher OK")
for value in ("0", "5", "10", "19", "20", "21", "25", "33", "40", "123"):
    img = Image.new("RGB", (60, 24), "black")
    ImageDraw.Draw(img).text(
        (4, 1), value, "white", font=ImageFont.truetype("arialbd.ttf", 17)
    )
    with patch.object(ImageGrab, "grab", lambda bbox: img):
        assert read_count(e.ocr, (0, 0, 60, 24), 1) == int(value), value
print("10 OCR cases OK")
