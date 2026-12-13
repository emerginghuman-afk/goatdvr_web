# recorder.py
import asyncio
import json
import time
import urllib.request
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from playwright.async_api import async_playwright, BrowserContext, Page

import os
import sys
from pathlib import Path

# Folder the exe (or script) is running from
BASE_DIR = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent

PROFILE_DIR = BASE_DIR / "cb_browser_profile"
SAVE_DIR = BASE_DIR / "recordings_web"

# Create the folders if they don't exist
SAVE_DIR.mkdir(parents=True, exist_ok=True)
PROFILE_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": "https://chaturbate.com/",
}

import os, sys
from pathlib import Path

if getattr(sys, "frozen", False):
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(Path(sys.executable).parent / "playwright-browsers")

@dataclass
class Job:
    username: str
    status: str = "monitoring"
    online: str = "unknown"
    message: str = ""
    m3u8: str = ""
    output: str = ""
    bytes_written: int = 0
    thumb: str = ""
    auto_restart: bool = False
    record_start: float = 0.0
    split_seconds: int = 0
    _stop_record: asyncio.Event = field(default_factory=asyncio.Event)
    _quit: asyncio.Event = field(default_factory=asyncio.Event)
    _task: Optional[asyncio.Task] = None
    _record_task: Optional[asyncio.Task] = None


class Recorder:
    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self._playwright = None
        self._context: Optional[BrowserContext] = None
        self._lock = asyncio.Lock()

    async def _ensure_browser(self) -> BrowserContext:
        async with self._lock:
            if self._context:
                return self._context
            self._playwright = await async_playwright().start()
            self._context = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR),
                headless=False,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-session-crashed-bubble",
                    "--disable-infobars",
                    "--hide-crash-restore-bubble",
                ],
                viewport={"width": 1280, "height": 720},
                ignore_default_args=["--enable-automation"],
            )
            return self._context

    async def add(self, username: str) -> Job:
        username = username.strip().lower()
        if not username:
            raise ValueError("username required")
        existing = self.jobs.get(username)
        if existing and not existing._quit.is_set():
            return existing
        job = Job(username=username, status="monitoring", message="Idle")
        job.thumb = f"https://thumb.live.mmcdn.com/riw/{username}.jpg"
        self.jobs[username] = job
        job._task = asyncio.create_task(self._monitor_loop(job))
        return job

    async def start_rec(self, username: str) -> None:
        job = self.jobs.get(username.strip().lower())
        if not job or job.status == "recording":
            return
        job.auto_restart = True
        job._stop_record.clear()
        job.status = "recording"
        job.message = "Starting recording…"
        job.record_start = time.time()
        job._record_task = asyncio.create_task(self._do_record(job))

    async def stop_rec(self, username: str) -> None:
        job = self.jobs.get(username.strip().lower())
        if not job:
            return
        job.auto_restart = False
        if job.status == "recording":
            job.status = "stopping"
            job.message = "Stopping recording…"
            job._stop_record.set()

    async def remove(self, username: str) -> None:
        username = username.strip().lower()
        job = self.jobs.get(username)
        if not job:
            return
        job.auto_restart = False
        job._quit.set()
        job._stop_record.set()
        self.jobs.pop(username, None)

    def set_split(self, username: str, seconds: int) -> None:
        job = self.jobs.get(username.strip().lower())
        if job:
            job.split_seconds = max(0, int(seconds))

    def get(self, username: str) -> Optional[Job]:
        return self.jobs.get(username.strip().lower())

    def list_jobs(self) -> list[dict]:
        out = []
        now = time.time()
        for j in self.jobs.values():
            elapsed = ""
            if j.status == "recording" and j.record_start:
                secs = int(now - j.record_start)
                elapsed = f"{secs // 60:02d}:{secs % 60:02d}"
            files = []
            try:
                pattern = f"{j.username}_*.mp4"
                found = sorted(SAVE_DIR.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
                files = [p.name for p in found]
            except Exception:
                pass
            out.append({
                "username": j.username,
                "status": j.status,
                "online": j.online,
                "message": j.message,
                "m3u8": j.m3u8,
                "output": j.output,
                "bytes_written": j.bytes_written,
                "thumb": j.thumb,
                "elapsed": elapsed,
                "auto_restart": j.auto_restart,
                "split_seconds": j.split_seconds,
                "files": files,
            })
        return out

    def _http_json(self, url: str, data: Optional[bytes] = None) -> Optional[dict]:
        req = urllib.request.Request(url, data=data, headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode())
        except Exception:
            return None
        return None

    def _check_status_sync(self, username: str) -> str:
        payload = urllib.parse.urlencode({"room_slug": username}).encode()
        data = self._http_json("https://chaturbate.com/get_edge_hls_url_ajax/", data=payload)
        if data and isinstance(data, dict):
            status = (data.get("room_status") or "offline").lower()
            if status:
                return status

        data = self._http_json(f"https://chaturbate.com/api/chatvideocontext/{username}/")
        if data and isinstance(data, dict):
            status = (data.get("room_status") or "offline").lower()
            if status:
                return status

        return "unknown"

    async def _check_status(self, job: Job) -> None:
        status = await asyncio.to_thread(self._check_status_sync, job.username)
        job.online = status
        job.thumb = f"https://thumb.live.mmcdn.com/riw/{job.username}.jpg?t={int(time.time())}"

    async def _monitor_loop(self, job: Job) -> None:
        try:
            while not job._quit.is_set():
                # Always refresh status, even while recording
                await self._check_status(job)

                if job.status == "recording":
                    # Model left public — end the recording so the file is muxed
                    if job.online != "public":
                        job.message = f"Stream ended ({job.online}) — finishing file…"
                        job._stop_record.set()
                    await asyncio.sleep(10)
                    continue

                if job.auto_restart and job.online == "public" and job.status != "recording":
                    job._stop_record.clear()
                    job.status = "recording"
                    job.message = "Restarting recording…"
                    job.record_start = time.time()
                    job._record_task = asyncio.create_task(self._do_record(job))
                elif job.auto_restart:
                    job.message = f"Monitoring for public… ({job.online})"
                else:
                    job.message = f"Status: {job.online}"

                await asyncio.sleep(30)
        except Exception as e:
            if job.status != "recording":
                job.status = "error"
                job.message = str(e)[:200]

    async def _minimize_page(self, page: Page) -> None:
        try:
            cdp = await page.context.new_cdp_session(page)
            win = await cdp.send("Browser.getWindowForTarget")
            await cdp.send("Browser.setWindowBounds", {
                "windowId": win["windowId"],
                "bounds": {"windowState": "minimized"},
            })
        except Exception:
            pass

    async def _probe_audio(self, path: Path) -> str:
        try:
            proc = await asyncio.create_subprocess_exec(
                "ffprobe", "-v", "error",
                "-select_streams", "a",
                "-show_entries", "stream=codec_name",
                "-of", "csv=p=0",
                str(path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            out, _ = await proc.communicate()
            return out.decode(errors="replace").strip() or "none"
        except Exception:
            return "probe-failed"

    def _write_m3u8(self, path: Path, segments: list[Path], duration: float = 2.0) -> None:
        init = None
        media = []
        for seg in segments:
            if "init" in seg.name.lower():
                init = seg
            else:
                media.append(seg)
        lines = [
            "#EXTM3U",
            "#EXT-X-VERSION:7",
            f"#EXT-X-TARGETDURATION:{int(duration) + 1}",
            "#EXT-X-MEDIA-SEQUENCE:0",
            "#EXT-X-PLAYLIST-TYPE:VOD",
        ]
        if init:
            lines.append(f'#EXT-X-MAP:URI="{init.name}"')
        for seg in media:
            lines.append(f"#EXTINF:{duration},")
            lines.append(seg.name)
        lines.append("#EXT-X-ENDLIST")
        path.write_text("\n".join(lines), encoding="utf-8")

    async def _mux(self, video_m3u8: Path, audio_m3u8: Path, final_path: Path) -> tuple[bool, str]:
        try:
            # Run with cwd set to the segment directory so relative names resolve
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg", "-y",
                "-loglevel", "error",
                "-protocol_whitelist", "file,http,https,tcp,tls,crypto",
                "-i", video_m3u8.name,
                "-i", audio_m3u8.name,
                "-c", "copy",
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-movflags", "+faststart",
                str(final_path),
                cwd=str(video_m3u8.parent),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await proc.communicate()
            err = stderr.decode(errors="replace")[:800]
            if proc.returncode == 0 and final_path.exists() and final_path.stat().st_size > 1024:
                return True, ""
            return False, err or "ffmpeg returned non-zero"
        except Exception as e:
            return False, str(e)

    def _cleanup_dir(self, seg_dir: Path) -> None:
        try:
            if seg_dir.exists():
                for p in seg_dir.glob("*"):
                    try:
                        p.unlink(missing_ok=True)
                    except Exception:
                        pass
                try:
                    seg_dir.rmdir()
                except Exception:
                    pass
        except Exception:
            pass

    async def _do_record(self, job: Job) -> None:
        page: Optional[Page] = None
        seg_dir: Optional[Path] = None
        try:
            ctx = await self._ensure_browser()
            page = await ctx.new_page()

            m3u8_holder: dict[str, str] = {}

            def on_request(request):
                url = request.url
                if "m3u8" in url and "mmcdn.com" in url and not m3u8_holder:
                    m3u8_holder["url"] = url

            page.on("request", on_request)

            url = f"https://chaturbate.com/{job.username}/"
            await page.goto(url, wait_until="domcontentloaded", timeout=60_000)

            for _ in range(45):
                if m3u8_holder or job._stop_record.is_set():
                    break
                await asyncio.sleep(1)

            if not m3u8_holder or job._stop_record.is_set():
                job.status = "monitoring"
                job.message = "No playlist — not recording"
                return

            job.m3u8 = m3u8_holder["url"]
            job.message = "Playlist found — capturing…"
            await self._minimize_page(page)

            # Close the model tab once recording has started
            # (your tests confirm segments continue after the tab is closed)
            # await asyncio.sleep(20)  # brief grace period for first segments
            # await page.goto("about:blank")
            # await asyncio.sleep(0.5)
            # await page.close()
            # page = None

            ts = time.strftime("%m-%d-%Y_%H-%M-%S")
            base = SAVE_DIR / f"{job.username}_{ts}"
            job.output = str(base.with_suffix(".mp4"))

            queue: asyncio.Queue[tuple[str, str, bytes]] = asyncio.Queue()
            seen_urls: set[str] = set()
            seg_dir = base.parent / (base.name + "_segs")
            if seg_dir.exists():
                self._cleanup_dir(seg_dir)
            seg_dir.mkdir(exist_ok=True)
            video_segs: list[Path] = []
            audio_segs: list[Path] = []
            v_count = 0
            a_count = 0

            async def on_response(response) -> None:
                try:
                    url = response.url
                    if "mmcdn.com" not in url or response.status != 200:
                        return
                    if "m3u8" in url or "playlist" in url or url in seen_urls:
                        return
                    is_audio = "_audio_" in url
                    is_video = "_video_" in url
                    if not (is_audio or is_video):
                        return
                    body = await response.body()
                    if not body or len(body) < 16:
                        return
                    seen_urls.add(url)
                    kind = "audio" if is_audio else "video"
                    name = url.split("/")[-1].split("?")[0]
                    await queue.put((kind, name, body))
                except Exception:
                    return

            page.on("response", on_response)

            idle_rounds = 0
            while not job._stop_record.is_set():
                # Auto-split: stop this file so the monitor loop can start a new one
                if job.split_seconds and (time.time() - job.record_start) >= job.split_seconds:
                    job.message = "Split time reached — finishing file…"
                    job._stop_record.set()
                    break
                try:
                    kind, name, chunk = await asyncio.wait_for(queue.get(), timeout=2.0)
                    if kind == "video":
                        v_count += 1
                        p = seg_dir / f"v_{v_count:05d}_{name}"
                        p.write_bytes(chunk)
                        video_segs.append(p)
                    else:
                        a_count += 1
                        p = seg_dir / f"a_{a_count:05d}_{name}"
                        p.write_bytes(chunk)
                        audio_segs.append(p)
                    job.bytes_written += len(chunk)
                    secs = int(time.time() - job.record_start)
                    job.message = f"{secs // 60:02d}:{secs % 60:02d}"
                    idle_rounds = 0
                except asyncio.TimeoutError:
                    idle_rounds += 1
                    if job.bytes_written == 0 and idle_rounds > 25:
                        job.status = "monitoring"
                        job.message = "No media segments from browser."
                        return

            if video_segs and audio_segs:
                job.message = "Building playlists…"
                video_m3u8 = seg_dir / "video.m3u8"
                audio_m3u8 = seg_dir / "audio.m3u8"
                self._write_m3u8(video_m3u8, video_segs)
                self._write_m3u8(audio_m3u8, audio_segs)
                job.message = "Muxing…"
                final_path = base.with_suffix(".mp4")
                ok, err = await self._mux(video_m3u8, audio_m3u8, final_path)
                if ok:
                    audio = await self._probe_audio(final_path)
                    job.output = str(final_path)
                    job.message = f"Done → {final_path.name} | audio: {audio}"
                    self._cleanup_dir(seg_dir)
                else:
                    job.message = f"Mux failed: {err}"
            else:
                job.message = "Stopped — missing video or audio segments"

            job.status = "monitoring"
            job.bytes_written = 0

        except Exception as e:
            job.status = "monitoring"
            job.message = f"Record error: {str(e)[:200]}"
        finally:
            if page and not page.is_closed():
                try:
                    await page.close()
                except Exception:
                    pass

    async def stop_browser(self) -> None:
        for job in list(self.jobs.values()):
            job.auto_restart = False
            job._quit.set()
            job._stop_record.set()
        await asyncio.sleep(0.5)
        if self._context:
            try:
                await self._context.close()
            except Exception:
                pass
            self._context = None
        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None


service = Recorder()
