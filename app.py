# app.py
import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from recorder import service, SAVE_DIR

MODELS_FILE = Path("models.json")


def load_models() -> list[str]:
    if MODELS_FILE.exists():
        try:
            return json.loads(MODELS_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def save_models(names: list[str]) -> None:
    MODELS_FILE.write_text(json.dumps(sorted(set(names)), indent=2), encoding="utf-8")

import logging
logging.getLogger("uvicorn").setLevel(logging.WARNING)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await service.stop_browser()


app = FastAPI(lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
async def index():
    return """
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>GoatDVR Browser</title>
  <style>
    :root {
      --bg: #0d0d0d;
      --panel: #1a1a1a;
      --border: #333;
      --accent: #e63946;
      --text: #f1f1f1;
      --muted: #aaa;
    }
    * { box-sizing: border-box; }
    body {
      font-family: system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      margin: 0;
      padding: 24px;
    }
    h2 { margin-top: 0; font-weight: 500; }
    .add-bar {
      position: relative;
      display: flex;
      gap: 8px;
      max-width: 420px;
      margin-bottom: 20px;
    }
    #user {
      flex: 1;
      background: var(--panel);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 8px;
      padding: 10px 12px;
      font-size: 15px;
      outline: none;
    }
    #user:focus { border-color: #555; }
    button.add {
      background: var(--accent);
      color: white;
      border: none;
      border-radius: 8px;
      padding: 10px 18px;
      font-size: 15px;
      cursor: pointer;
    }
    button.add:hover { filter: brightness(1.1); }
    .suggest {
      position: absolute;
      top: 100%;
      left: 0;
      right: 80px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 0 0 8px 8px;
      max-height: 220px;
      overflow-y: auto;
      z-index: 10;
      display: none;
    }
    .suggest div {
      padding: 8px 12px;
      cursor: pointer;
    }
    .suggest div:hover { background: #2a2a2a; }
    .row {
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 10px 8px;
      border-bottom: 1px solid #222;
      min-height: 64px;
    }
    .thumb {
      width: 120px;
      height: 90px;
      object-fit: cover;
      background: #222;
      flex-shrink: 0;
      border-radius: 4px;
    }
    .info { flex: 1; min-width: 0; }
    .name { font-size: 1.6em; font-weight: bold; }
    .status { font-weight: 600; }
    .elapsed { font-family: ui-monospace, monospace; margin-left: 8px; }
    .elapsed.live { color: #6fcf97; }
    .elapsed.idle { color: #555; }
    .mon-label { font-weight: 600; }
    .mon-label.monitoring { color: #555; }
    .mon-label.recording { color: #e74c3c; }
    .mon-label.stopped { color: #555; }
    .filelist {
      max-height: 72px;
      overflow-y: auto;
      font-size: 12px;
      margin-top: 4px;
    }
    .fileitem {
      display: flex;
      align-items: center;
      gap: 6px;
      padding: 2px 0;
    }
    .fileitem a {
      color: #8ab4f8;
      cursor: pointer;
      text-decoration: none;
      flex: 1;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .fileitem a:hover { text-decoration: underline; }
    .fileitem .del {
      color: #888;
      cursor: pointer;
      font-weight: bold;
      flex-shrink: 0;
    }
    .fileitem .del:hover { color: var(--accent); }
    .btns { display: flex; gap: 6px; align-items: center; }
    button.rec, button.stop, button.stopping, button.x {
      border: none;
      border-radius: 6px;
      padding: 8px 16px;
      min-width: 72px;
      cursor: pointer;
      font-size: 14px;
    }
    button.rec { background: var(--accent); color: white; }
    button.stop { background: #444; color: white; }
    button.stopping { background: #666; color: #ccc; cursor: default; }
    button.x {
      background: transparent;
      color: #aaa;
      min-width: 36px;
      padding: 8px 10px;
      font-size: 18px;
      font-weight: bold;
    }
    button.x:hover { color: var(--accent); background: #2a2a2a; }
    select.split {
      background: #222;
      color: #eee;
      border: 1px solid #444;
      border-radius: 6px;
      padding: 6px 8px;
      font-size: 13px;
    }
  </style>
</head>
<body>
  <h2>GoatDVR Browser</h2>
  <div class="add-bar">
    <input id="user" placeholder="model name" autocomplete="off" />
    <div id="suggest" class="suggest"></div>
    <button class="add" onclick="add()">Add</button>
  </div>
  <div id="list"></div>
  <script>
    let allModels = [];
    const stopping = new Set();
    const splitChoice = {};   // username -> seconds, kept for the session
    async function loadModels() {
      const r = await fetch('/models');
      allModels = await r.json();
    }
    function showSuggest(q) {
      const box = document.getElementById('suggest');
      box.innerHTML = '';
      if (!q) { box.style.display = 'none'; return; }
      const hits = allModels.filter(m => m.toLowerCase().includes(q.toLowerCase())).slice(0, 12);
      if (!hits.length) { box.style.display = 'none'; return; }
      hits.forEach(name => {
        const d = document.createElement('div');
        d.textContent = name;
        d.onclick = () => {
          document.getElementById('user').value = name;
          box.style.display = 'none';
        };
        box.appendChild(d);
      });
      box.style.display = 'block';
    }
    document.getElementById('user').addEventListener('input', e => showSuggest(e.target.value));
    document.getElementById('user').addEventListener('keydown', e => {
      if (e.key === 'Enter') add();
    });
    document.addEventListener('click', e => {
      if (!e.target.closest('.add-bar')) document.getElementById('suggest').style.display = 'none';
    });
    async function add() {
      const u = document.getElementById('user').value.trim();
      if (!u) return;
      await fetch('/add/' + encodeURIComponent(u), {method:'POST'});
      document.getElementById('user').value = '';
      document.getElementById('suggest').style.display = 'none';
      await loadModels();
    }
    async function rec(u) {
      stopping.delete(u);
      await fetch('/rec/' + encodeURIComponent(u), {method:'POST'});
    }
    async function stop(u) {
      stopping.add(u);
      refresh();
      await fetch('/stop/' + encodeURIComponent(u), {method:'POST'});
    }
    async function remove(u) {
      stopping.delete(u);
      await fetch('/remove/' + encodeURIComponent(u), {method:'POST'});
      refresh();
    }
    async function setSplit(u, seconds) {
      splitChoice[u] = parseInt(seconds, 10) || 0;
      await fetch('/setsplit/' + encodeURIComponent(u) + '/' + encodeURIComponent(seconds), {method:'POST'});
    }
    async function openFile(u, name) {
      await fetch('/open/' + encodeURIComponent(u) + '/' + encodeURIComponent(name), {method:'POST'});
    }
    async function deleteFile(u, name) {
      if (!confirm('Delete ' + name + '?')) return;
      await fetch('/deletefile/' + encodeURIComponent(u) + '/' + encodeURIComponent(name), {method:'POST'});
      refresh();
    }
    async function refresh() {
      const r = await fetch('/jobs');
      const jobs = await r.json();
      const list = document.getElementById('list');
      const seen = new Set();
      for (const j of jobs) {
        seen.add(j.username);
        let div = document.getElementById('row-' + j.username);
        if (!div) {
          div = document.createElement('div');
          div.id = 'row-' + j.username;
          div.className = 'row';
          list.appendChild(div);
        }
        // If the user is interacting with this row's select, leave it alone
        const existingSelect = div.querySelector('select.split');
        if (existingSelect && document.activeElement === existingSelect) {
          continue;
        }
        const isRec = j.status === 'recording';
        const isStopping = stopping.has(j.username);
        const thumbSrc = j.thumb || '';
        const elapsed = isRec ? (j.elapsed || '00:00') : '00:00';
        const elapsedClass = isRec ? 'live' : 'idle';
        let monLabel = 'Monitoring';
        let monClass = 'monitoring';
        if (isRec) { monLabel = 'Recording'; monClass = 'recording'; }
        else if (isStopping || j.status === 'stopping') { monLabel = 'Stopped'; monClass = 'stopped'; }
        let btnClass = 'rec';
        let btnText = 'Rec';
        let btnClick = `rec('${j.username}')`;
        if (isStopping) {
          btnClass = 'stopping';
          btnText = 'Stopping…';
          btnClick = '';
          if (!isRec) stopping.delete(j.username);
        } else if (isRec) {
          btnClass = 'stop';
          btnText = 'Stop';
          btnClick = `stop('${j.username}')`;
        }
        if (splitChoice[j.username] === undefined) {
          splitChoice[j.username] = j.split_seconds || 0;
        }
        const splitVal = splitChoice[j.username];
        const filesHtml = (j.files || []).map(f => `
          <div class="fileitem">
            <a onclick="openFile('${j.username}', '${f}')">${f}</a>
            <span class="del" onclick="deleteFile('${j.username}', '${f}')" title="Delete">×</span>
          </div>
        `).join('');
        div.innerHTML = `
          <img class="thumb" src="${thumbSrc}" alt="" onerror="this.style.visibility='hidden'">
          <div class="info">
            <div><span class="name">${j.username}</span><span class="elapsed ${elapsedClass}">${elapsed}</span></div>
            <div><span class="mon-label ${monClass}">[${monLabel}]</span> <span class="status">${j.online}</span></div>
            <div class="filelist">${filesHtml || '<small style="color:#555">No recordings yet</small>'}</div>
          </div>
          <div class="btns">
            <select class="split" onchange="setSplit('${j.username}', this.value)">
              <option value="0" ${splitVal==0?'selected':''}>No split</option>
              <option value="60" ${splitVal==60?'selected':''}>1 min</option>
              <option value="300" ${splitVal==300?'selected':''}>5 min</option>
              <option value="900" ${splitVal==900?'selected':''}>15 min</option>
              <option value="1800" ${splitVal==1800?'selected':''}>30 min</option>
              <option value="3600" ${splitVal==3600?'selected':''}>1 hour</option>
            </select>
            <button class="${btnClass}" onclick="${btnClick}">${btnText}</button>
            <button class="x" onclick="remove('${j.username}')" title="Remove">×</button>
          </div>
        `;
      }
      for (const child of [...list.children]) {
        const id = child.id || '';
        if (id.startsWith('row-') && !seen.has(id.slice(4))) {
          child.remove();
        }
      }
    }
    loadModels();
    setInterval(refresh, 1500);
    refresh();
  </script>
</body>
</html>
"""


@app.get("/models")
async def get_models():
    return load_models()


@app.post("/add/{username}")
async def add(username: str):
    job = await service.add(username)
    names = load_models()
    if job.username not in names:
        names.append(job.username)
        save_models(names)
    return {"ok": True, "username": job.username}


@app.post("/rec/{username}")
async def rec(username: str):
    await service.start_rec(username)
    return {"ok": True}


@app.post("/stop/{username}")
async def stop(username: str):
    await service.stop_rec(username)
    return {"ok": True}


@app.post("/remove/{username}")
async def remove(username: str):
    await service.remove(username)
    return {"ok": True}


@app.post("/setsplit/{username}/{seconds}")
async def setsplit(username: str, seconds: int):
    service.set_split(username, seconds)
    return {"ok": True}


@app.post("/open/{username}/{filename}")
async def open_file(username: str, filename: str):
    path = SAVE_DIR / filename
    if path.exists() and path.suffix.lower() == ".mp4":
        os.startfile(str(path))
    return {"ok": True}


@app.post("/deletefile/{username}/{filename}")
async def delete_file(username: str, filename: str):
    path = SAVE_DIR / filename
    if path.exists() and path.suffix.lower() == ".mp4" and username in filename:
        try:
            path.unlink()
        except Exception:
            pass
    return {"ok": True}


@app.get("/jobs")
async def jobs():
    return service.list_jobs()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
