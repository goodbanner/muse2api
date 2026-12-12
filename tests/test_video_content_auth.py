"""Exercise real ASGI auth + content routing, without lifespan or accounts."""
import asyncio
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


async def request(application, path, method="GET", headers=()):
    messages = []
    delivered = False
    async def receive():
        nonlocal delivered
        if not delivered:
            delivered = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await asyncio.sleep(3600)
    async def send(message):
        messages.append(message)
    scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
             "http_version": "1.1", "scheme": "http", "method": method,
             "path": path, "raw_path": path.encode(), "query_string": b"",
             "root_path": "", "headers": list(headers),
             "client": ("127.0.0.1", 10000), "server": ("offline", 80)}
    await asyncio.wait_for(application(scope, receive, send), timeout=5)
    start = next(m for m in messages if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return start["status"], dict(start["headers"]), body


with tempfile.TemporaryDirectory(prefix="muse-content-auth-") as home:
    os.environ.update(MUSE2API_HOME=home, MUSE2API_PROFILE_ROOT=home, MUSE2API_KEY="offline-only")
    import app
    Path(app.CFG.media_dir).mkdir(parents=True, exist_ok=True)
    payload = b"\x00\x00\x00\x18ftypmp42" + bytes(512)
    Path(app.CFG.media_dir, "fixture.mp4").write_bytes(payload)
    video = app.store.create_task("video", "offline fixture")
    app.store.update_task(video["id"], status="completed", result={"filename": "fixture.mp4"})
    image = app.store.create_task("image", "offline image fixture")
    app.store.update_task(image["id"], status="completed", result={"filename": "fixture.mp4"})
    async def check():
        path = "/v1/videos/" + video["id"] + "/content"
        for headers in ((), ((b"authorization", b"Bearer wrong"),), ((b"x-api-key", b"wrong"),)):
            assert (await request(app.app, path, headers=headers))[0] == 401
        bearer = ((b"authorization", b"Bearer offline-only"),)
        for headers in (bearer, ((b"x-api-key", b"offline-only"),)):
            status, response_headers, body = await request(app.app, path, headers=headers)
            assert status == 200 and body == payload
            assert response_headers[b"content-type"] == b"video/mp4"
            assert response_headers[b"cache-control"] == b"private, no-store"
        status, _, body = await request(app.app, path, method="HEAD", headers=bearer)
        assert status == 200 and body == b""
        for task_id in (image["id"], "task_missing"):
            assert (await request(app.app, "/v1/videos/" + task_id + "/content", headers=bearer))[0] == 404
        for endpoint in ("/healthz", "/v1/models", "/admin"):
            assert (await request(app.app, endpoint, headers=bearer))[0] == 200
    asyncio.run(check())
print("PASS: ASGI content auth, Bearer/x-api-key, HEAD, no-store, kind/missing rejection and health/models/admin")
