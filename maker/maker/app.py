"""The app around the maker: upload a lecture, watch its progress, keep your lessons.

Usage:
    python -m maker.app        then open http://127.0.0.1:8420

It listens only on this computer. The public site has no upload: it is static files
with no server behind it, so nobody else can spend your time, disk or model calls.
"""

import json
import re
import shutil
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from maker.details import load_details, save_details
from maker.files import replace_file
from maker.gemini import describe_estimate
from maker.ideas import read_json
from maker.publish import LESSONS_DIR, publish, reasons_not_to_publish
from maker.run import load_job, make_lesson
from maker.settings import MAKER_DIR, REPO_ROOT, WORK_ROOT, load_settings
from maker.video import ID_PATTERN, MakerError, check_lecture_id

VIDEO_TYPES = (".mp4", ".mkv", ".mov", ".webm")
SCREENS = MAKER_DIR / "app"
PLAYER = REPO_ROOT / "web" / "dist"
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
                 ".json": "application/json", ".svg": "image/svg+xml"}
MAX_JSON_BYTES = 20_000


class Lectures:
    """What the screens can do. No HTTP in here, so it can be tested directly."""

    def __init__(self, settings, work_root=WORK_ROOT, lessons_dir=LESSONS_DIR, maker=make_lesson):
        self.settings, self.maker = settings, maker
        self.work_root, self.lessons_dir = Path(work_root), Path(lessons_dir)
        self.lock = threading.Lock()
        self.running = None  # the lecture being worked on; one at a time
        self.question = None  # the estimate waiting for a yes or no
        self.answer, self.answered = False, threading.Event()

    def folder(self, lecture_id):
        folder = self.work_root / check_lecture_id(lecture_id)
        if not (folder / "lecture.json").exists():
            raise MakerError("There is no such lecture.")
        return folder

    # --- upload ---

    def create(self, details):
        title = str(details.get("title") or "").strip()[:120]
        if not title:
            raise MakerError("Give the lecture a title.")
        # The folder name comes from the typed title, reduced to letters, digits and hyphens.
        base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50].strip("-") or "lecture"
        fields = {k: str(details.get(k) or "")[:300] for k in ("credit", "licence", "url")}
        with self.lock:
            lecture_id, n = base, 2
            while (self.work_root / lecture_id).exists() or (self.lessons_dir / f"{lecture_id}.json").exists():
                lecture_id, n = f"{base}-{n}", n + 1
            save_details(self.work_root / lecture_id, title=title, **fields)
        return lecture_id

    def save_upload(self, lecture_id, kind, extension, stream, length):
        """Store an upload under a name we choose. The file's own name is never used."""
        folder, app = self.folder(lecture_id), self.settings["app"]
        if self.running == lecture_id:
            raise MakerError("This lesson is being made. Wait until it stops.")
        if kind == "video" and extension not in VIDEO_TYPES:
            raise MakerError(f"The video must be one of: {', '.join(VIDEO_TYPES)}")
        if kind == "notes" and extension != ".pdf":
            raise MakerError("The notes must be a PDF.")
        limit = app["max_video_mb"] if kind == "video" else app["max_notes_mb"]
        if not 0 < length <= limit * 1024 * 1024:
            raise MakerError(f"The {kind} file must not be empty or larger than {limit} MB.")

        uploads = folder / "upload"
        uploads.mkdir(exist_ok=True)
        temp, left = uploads / f"{kind}.partial{extension}", length
        with open(temp, "wb") as f:
            while left:
                block = stream.read(min(left, 1024 * 1024))
                if not block:
                    break
                f.write(block)
                left -= len(block)
        with open(temp, "rb") as f:
            start = f.read(5)
        if left or (kind == "notes" and start != b"%PDF-"):
            temp.unlink()
            raise MakerError("The upload was cut off. Try again." if left else "That file is not really a PDF.")
        for old in uploads.glob(f"{kind}.*"):
            if old != temp:
                old.unlink()
        replace_file(temp, uploads / f"{kind}{extension}")

    # --- the job, in the background ---

    def start(self, lecture_id):
        uploads = self.folder(lecture_id) / "upload"
        video = next((p for p in uploads.glob("video.*") if ".partial" not in p.name), None)
        if video is None:
            raise MakerError("This lecture has no uploaded video.")
        notes = uploads / "notes.pdf"
        with self.lock:
            if self.running:
                raise MakerError("Another lesson is being made. Wait until it stops.")
            self.running = lecture_id
        threading.Thread(target=self._work, args=(lecture_id, video, notes if notes.exists() else None),
                         daemon=True).start()

    def _work(self, lecture_id, video, notes):
        try:
            self.maker(video, notes, lecture_id, self.settings, approve=self._ask_on_screen, work_root=self.work_root)
        except Exception as e:  # job.json already records what went wrong, for the screen
            print(f"[{lecture_id}] stopped: {e}")
        finally:
            with self.lock:
                self.running = self.question = None

    def _ask_on_screen(self, estimate):
        """Hold the job until the person presses a button on the progress screen."""
        self.answered.clear()
        self.answer = False
        self.question = estimate
        self.answered.wait()
        self.question = None
        return self.answer

    def reply_to_question(self, lecture_id, yes):
        if self.running != lecture_id or self.question is None:
            raise MakerError("Nothing is waiting for an answer.")
        self.answer = yes
        self.answered.set()

    # --- what the screens show ---

    def state(self, lecture_id):
        folder = self.folder(lecture_id)
        steps = load_job(folder / "job.json").get("steps", [])
        active = self.running == lecture_id
        steps = [{k: s.get(k) for k in ("name", "state", "error", "startedAt", "finishedAt")} for s in steps]
        for s in steps:
            if s["state"] == "running" and not active:  # the app was closed during this step
                s.update(state="failed", error="the app was closed")
        dropped = read_json(folder / "dropped.json") if (folder / "dropped.json").exists() else []
        report = read_json(folder / "check.json") if (folder / "check.json").exists() else None
        finished = bool(steps) and all(s["state"] == "done" for s in steps)
        question = self.question if active else None
        return {
            "id": lecture_id, **load_details(folder), "active": active, "finished": finished, "steps": steps,
            "question": describe_estimate(question) if question else None,
            "hasLesson": (folder / "lesson.json").exists(), "dropped": dropped,
            "problems": [c for c in report["claims"] if c["verdict"] != "supported"] if report else [],
            "miscalculated": [q for q in report["questions"] if q["status"] == "miscalculated"] if report else [],
            "notPublishable": reasons_not_to_publish(folder),
            "onSite": (self.lessons_dir / f"{lecture_id}.json").exists(),
        }

    def all(self):
        found = sorted(self.work_root.glob("*/lecture.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [self.state(p.parent.name) for p in found if ID_PATTERN.match(p.parent.name)]

    def change_details(self, lecture_id, details):
        folder = self.folder(lecture_id)
        if self.running == lecture_id:
            raise MakerError("This lesson is being made. Wait until it stops.")
        save_details(folder, **{k: str(details[k])[:300] for k in ("credit", "licence", "url") if k in details})

    def publish(self, lecture_id):
        self.folder(lecture_id)
        publish(lecture_id, replace=True, work_root=self.work_root, lessons_dir=self.lessons_dir)

    def delete(self, lecture_id):
        """Delete the uploaded video and notes, and everything made from them."""
        folder = self.folder(lecture_id)
        with self.lock:
            if self.running == lecture_id:
                raise MakerError("This lesson is being made. Wait until it stops.")
            shutil.rmtree(folder)


class Handler(BaseHTTPRequestHandler):
    lectures: Lectures = None  # set in make_server

    def log_message(self, *args):
        pass

    def send(self, status, body, content_type="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        """Only pages served by this app may use it, not other websites open in the browser."""
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return False
        # Another website cannot add this header without permission, which we never give.
        return self.command == "GET" or self.headers.get("X-Concept-Maker") == "1"

    def handle_request(self):
        try:
            if not self.allowed():
                self.close_connection = True
                return self.send(403, {"error": "Not allowed."})
            path = unquote(urlsplit(self.path).path)
            if path.startswith("/api/"):
                return self.api(path.removeprefix("/api/").strip("/").split("/"))
            return self.page(path)
        except MakerError as e:
            self.close_connection = True  # part of an upload may still be unread
            self.send(400, {"error": str(e)})
        except ConnectionError:
            pass  # the browser went away
        except Exception as e:
            self.close_connection = True
            print(f"error: {type(e).__name__}: {e}")
            self.send(500, {"error": f"Something went wrong: {e}"})

    do_GET = do_POST = do_PUT = do_DELETE = handle_request

    def read_json_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_JSON_BYTES:
            raise MakerError("That is too long.")
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise MakerError("The request was not understood.")
        return data

    def api(self, parts):
        do, method = self.lectures, self.command
        if parts == ["lectures"] and method == "GET":
            return self.send(200, do.all())
        if parts == ["lectures"] and method == "POST":
            return self.send(200, {"id": do.create(self.read_json_body())})
        if len(parts) == 2 and parts[0] == "lectures" and method in ("GET", "POST", "DELETE"):
            if method == "GET":
                return self.send(200, do.state(parts[1]))
            if method == "DELETE":
                do.delete(parts[1])
            else:
                do.change_details(parts[1], self.read_json_body())
            return self.send(200, {})
        if len(parts) == 4 and parts[0] == "lectures" and parts[2] in ("video", "notes") and method == "PUT":
            do.save_upload(parts[1], parts[2], "." + parts[3].lower(), self.rfile,
                           int(self.headers.get("Content-Length") or 0))
            return self.send(200, {})
        if len(parts) == 3 and parts[0] == "lectures" and method == "POST":
            if parts[2] == "start":
                do.start(parts[1])
            elif parts[2] == "answer":
                do.reply_to_question(parts[1], self.read_json_body().get("yes") is True)
            elif parts[2] == "publish":
                do.publish(parts[1])
            else:
                return self.send(404, {"error": "Not found."})
            return self.send(200, {})
        return self.send(404, {"error": "Not found."})

    def page(self, path):
        if self.command != "GET":
            return self.send(404, {"error": "Not found."})
        if path == "/" and "lesson=" not in urlsplit(self.path).query:
            path = "/maker/"
        # A lesson being tried out comes from work/, not from the public site's folder.
        match = re.fullmatch(r"/lessons/([a-z0-9-]+)\.json", path)
        if match and ID_PATTERN.match(match[1]) and (self.lectures.work_root / match[1] / "lesson.json").exists():
            return self.send(200, (self.lectures.work_root / match[1] / "lesson.json").read_bytes())
        if path == "/maker/site.css":
            root, file = REPO_ROOT / "web" / "src", REPO_ROOT / "web" / "src" / "index.css"
        elif path.startswith("/maker/"):
            root = SCREENS
            file = root / (path.removeprefix("/maker/") or "index.html")
        else:
            root = PLAYER
            file = root / (path.lstrip("/") or "index.html")
            if not (PLAYER / "index.html").exists():
                return self.send(404, b"The lesson player is not built yet. Run: npm run build (in web/)", "text/plain")
        if not file.resolve().is_relative_to(root.resolve()) or not file.is_file():
            return self.send(404, b"Not found", "text/plain")
        self.send(200, file.read_bytes(), CONTENT_TYPES.get(file.suffix, "application/octet-stream"))


def make_server(lectures, port):
    handler = type("AppHandler", (Handler,), {"lectures": lectures})
    return ThreadingHTTPServer(("127.0.0.1", port), handler)  # 127.0.0.1: this computer only


def main():
    settings = load_settings()
    server = make_server(Lectures(settings), settings["app"]["port"])
    print(f"Open http://127.0.0.1:{settings['app']['port']}   (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. An unfinished lesson carries on from its last step when you start it again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
