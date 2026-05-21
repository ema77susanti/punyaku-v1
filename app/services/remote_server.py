"""Remote control web dashboard.

FastAPI + WebSocket server that surfaces a minimal but real control surface:

* ``GET  /``                — HTML dashboard (no JS framework, vanilla)
* ``GET  /api/channels``    — list channels + status
* ``POST /api/channels/{id}/start``
* ``POST /api/channels/{id}/stop``
* ``GET  /api/metrics``     — system + active stream snapshot
* ``WS   /ws/live``         — push channel status + metrics in real time

All routes are protected by a per-installation token (rotated on first run)
that lives in ``settings.remote_token``. Pass it as ``?token=…`` or in the
``X-Asmr-Token`` header.
"""
from __future__ import annotations

import asyncio
import json
import threading
from contextlib import asynccontextmanager
from typing import Optional

import psutil
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.requests import Request

from app.config.settings import get_settings
from app.core.logger import get_logger
from app.database.models import ChannelStatus
from app.database.repositories import list_channels
from app.services.network_monitor import get_monitor
from app.services.stream_engine import get_engine, start_channel, stop_channel

log = get_logger("remote.server")


_DASHBOARD_HTML = """
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ASMR Broadcaster — Remote</title>
<style>
  :root { color-scheme: dark; }
  body { margin:0; font-family:'Segoe UI',system-ui,sans-serif; background:#0a0a18;
         color:#e6e6f5; }
  header { padding:18px 24px; border-bottom:1px solid #2a2a44;
           background:linear-gradient(135deg,rgba(160,80,255,.18),rgba(40,40,80,.4)); }
  h1 { margin:0 0 4px; font-size:22px; letter-spacing:.05em; }
  .sub { color:#9090b5; font-size:13px; }
  main { padding:24px; display:grid; gap:18px; grid-template-columns: 1fr 1fr; }
  .card { background:rgba(20,20,38,.7); border:1px solid #2c2c50; border-radius:14px;
          padding:18px; backdrop-filter: blur(12px); box-shadow:0 10px 40px rgba(0,0,0,.4); }
  table { width:100%; border-collapse:collapse; font-size:14px; }
  th,td { padding:8px 10px; border-bottom:1px solid #232348; text-align:left; }
  .status { display:inline-block; padding:2px 10px; border-radius:999px; font-size:11px;
            font-weight:600; letter-spacing:.05em; }
  .status.live { background:#15833d; color:#d6ffd6; }
  .status.offline { background:#383852; color:#bbb; }
  .status.error { background:#a02828; color:#ffd6d6; }
  .status.reconnecting { background:#a07e28; color:#fff0c8; }
  button { background:linear-gradient(135deg,#9933ff,#5577ff); color:#fff; border:0;
           padding:6px 12px; border-radius:8px; cursor:pointer; font-weight:600; }
  button.stop { background:linear-gradient(135deg,#ff3366,#aa1144); }
  button:hover { filter:brightness(1.1); }
  .metric { font-size:24px; font-weight:600; }
  .metric small { color:#9090b5; font-size:12px; margin-left:6px; }
  .row { display:flex; gap:16px; flex-wrap:wrap; }
  .row > div { flex:1 1 140px; }
  #toast { position:fixed; bottom:16px; right:16px; padding:12px 16px; border-radius:10px;
           background:rgba(60,30,100,.9); border:1px solid rgba(180,120,255,.5);
           display:none; }
</style>
</head>
<body>
<header>
  <h1>ASMR Broadcaster — Remote Control</h1>
  <div class="sub">Token-authenticated dashboard · live websocket updates</div>
</header>
<main>
  <div class="card">
    <h2 style="margin-top:0">Channels</h2>
    <table id="channels">
      <thead><tr><th>Name</th><th>Status</th><th>Platform</th><th>Actions</th></tr></thead>
      <tbody></tbody>
    </table>
  </div>
  <div class="card">
    <h2 style="margin-top:0">System</h2>
    <div class="row">
      <div><div class="metric" id="cpu">–<small>% CPU</small></div></div>
      <div><div class="metric" id="ram">–<small>% RAM</small></div></div>
      <div><div class="metric" id="up">–<small>kbps up</small></div></div>
      <div><div class="metric" id="down">–<small>kbps down</small></div></div>
    </div>
    <p class="sub" id="lastupd">Waiting for data…</p>
  </div>
</main>
<div id="toast"></div>
<script>
const params = new URLSearchParams(window.location.search);
const TOKEN = params.get('token') || '';
const ws = new WebSocket((location.protocol==='https:'?'wss':'ws')+'://'+location.host+'/ws/live?token='+encodeURIComponent(TOKEN));
const tbody = document.querySelector('#channels tbody');
function fmt(n,p=1){return Number(n).toFixed(p);}
function toast(msg){const t=document.getElementById('toast');t.textContent=msg;t.style.display='block';setTimeout(()=>t.style.display='none',2500);}
function renderChannels(list){
  tbody.innerHTML='';
  for(const ch of list){
    const tr=document.createElement('tr');
    tr.innerHTML=`<td>${ch.name}</td>
      <td><span class="status ${ch.status}">${ch.status}</span></td>
      <td>${ch.platform}</td>
      <td>
        <button data-id="${ch.id}" data-act="start">Start</button>
        <button class="stop" data-id="${ch.id}" data-act="stop">Stop</button>
      </td>`;
    tbody.appendChild(tr);
  }
}
async function refresh(){
  try{
    const r = await fetch('/api/channels?token='+encodeURIComponent(TOKEN));
    if(!r.ok){toast('Auth failed');return;}
    renderChannels(await r.json());
  }catch(e){toast('Network error');}
}
tbody.addEventListener('click', async e => {
  if(e.target.tagName!=='BUTTON') return;
  const id = e.target.dataset.id; const act = e.target.dataset.act;
  await fetch(`/api/channels/${id}/${act}?token=`+encodeURIComponent(TOKEN), {method:'POST'});
  toast(`Sent ${act} → channel ${id}`);
  refresh();
});
ws.addEventListener('message', ev => {
  const m = JSON.parse(ev.data);
  if(m.type==='metrics'){
    document.getElementById('cpu').firstChild.data = fmt(m.cpu);
    document.getElementById('ram').firstChild.data = fmt(m.ram);
    document.getElementById('up').firstChild.data = fmt(m.up);
    document.getElementById('down').firstChild.data = fmt(m.down);
    document.getElementById('lastupd').textContent = 'Updated '+new Date(m.ts*1000).toLocaleTimeString();
  } else if(m.type==='status'){
    refresh();
  }
});
refresh();
setInterval(refresh, 10000);
</script>
</body></html>
"""


def _verify_token(req: Request, qs_token: Optional[str] = Query(default=None, alias="token")) -> str:
    expected = get_settings().data.remote_token
    if not expected:
        raise HTTPException(status_code=503, detail="Remote disabled — no token configured.")
    header_token = req.headers.get("X-Asmr-Token")
    if header_token == expected or qs_token == expected:
        return expected
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bad token.")


def _channel_dict(ch) -> dict:
    return {
        "id": ch.id,
        "name": ch.name,
        "platform": ch.platform.value if hasattr(ch.platform, "value") else str(ch.platform),
        "status": ch.status.value if hasattr(ch.status, "value") else str(ch.status),
        "rtmp_url": ch.rtmp_url,
    }


def build_app() -> FastAPI:
    app = FastAPI(title="ASMR Broadcaster Remote")

    @app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:  # noqa: D401
        return HTMLResponse(content=_DASHBOARD_HTML)

    @app.get("/api/channels")
    async def api_channels(_: str = Depends(_verify_token)) -> JSONResponse:
        return JSONResponse([_channel_dict(c) for c in list_channels()])

    @app.post("/api/channels/{cid}/start")
    async def api_start(cid: int, _: str = Depends(_verify_token)) -> JSONResponse:
        await asyncio.get_event_loop().run_in_executor(None, start_channel, cid)
        return JSONResponse({"ok": True})

    @app.post("/api/channels/{cid}/stop")
    async def api_stop(cid: int, _: str = Depends(_verify_token)) -> JSONResponse:
        await asyncio.get_event_loop().run_in_executor(None, stop_channel, cid)
        return JSONResponse({"ok": True})

    @app.get("/api/metrics")
    async def api_metrics(_: str = Depends(_verify_token)) -> JSONResponse:
        net = get_monitor().latest()
        return JSONResponse({
            "cpu": psutil.cpu_percent(interval=None),
            "ram": psutil.virtual_memory().percent,
            "up_kbps": net.upload_kbps,
            "down_kbps": net.download_kbps,
            "active_channels": len(get_engine().active_channel_ids()),
            "online": net.online,
        })

    @app.websocket("/ws/live")
    async def ws_live(ws: WebSocket, token: str = Query(default="")) -> None:
        if token != get_settings().data.remote_token:
            await ws.close(code=4401)
            return
        await ws.accept()
        try:
            while True:
                net = get_monitor().latest()
                payload = {
                    "type": "metrics",
                    "cpu": psutil.cpu_percent(interval=None),
                    "ram": psutil.virtual_memory().percent,
                    "up": net.upload_kbps,
                    "down": net.download_kbps,
                    "ts": asyncio.get_event_loop().time(),
                }
                await ws.send_text(json.dumps(payload))
                await asyncio.sleep(1.5)
        except WebSocketDisconnect:
            return

    return app


class RemoteServer:
    """Run uvicorn in a background thread."""

    def __init__(self) -> None:
        self._server: Optional[uvicorn.Server] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        s = get_settings().data
        config = uvicorn.Config(
            app=build_app(),
            host=s.remote_host,
            port=s.remote_port,
            log_level="warning",
            access_log=False,
        )
        self._server = uvicorn.Server(config)

        def _run() -> None:
            try:
                asyncio.run(self._server.serve())
            except Exception as exc:  # noqa: BLE001
                log.warning("Remote server crashed: %s", exc)

        self._thread = threading.Thread(target=_run, name="remote-server", daemon=True)
        self._thread.start()
        log.info("Remote dashboard listening on %s:%s", s.remote_host, s.remote_port)

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread:
            self._thread.join(timeout=3)


_SERVER: Optional[RemoteServer] = None


def get_remote_server() -> RemoteServer:
    global _SERVER
    if _SERVER is None:
        _SERVER = RemoteServer()
    return _SERVER
