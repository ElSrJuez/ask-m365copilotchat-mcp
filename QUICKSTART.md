# Quick Start Guide

Get up and running in under 5 minutes. This covers the happy path and the common mistakes that trip people up.

## Step 1: Python environment

```bash
python -m venv .venv
.venv/Scripts/activate      # Windows
# source .venv/bin/activate  # macOS/Linux
pip install -r requirements.txt
```

**Common mistake:** Running `pip install` outside the virtual environment. If you see `ModuleNotFoundError: No module named 'fastapi'` later, you installed into the wrong Python. Activate the venv first.

**Common mistake:** Missing `websockets`. Uvicorn needs it for WebSocket support. If you see `No supported WebSocket library detected`, run `pip install -r requirements.txt` again — it's in there.

## Step 2: Load the browser extension

1. Open `edge://extensions` or `chrome://extensions`
2. Enable **Developer mode** (toggle in the top corner)
3. Click **Load unpacked** and select the repo's `extension/` folder
4. Navigate to M365 Copilot Chat in the same browser. Supported hosts include `copilot.cloud.microsoft`, `m365.cloud.microsoft`, `microsoft365.com`, and `www.microsoft365.com`.

If you update the extension files, click **Reload** for it on the extensions page and then reload the Copilot Chat tab. Content scripts are injected when the page loads.

**Common mistake:** Loading the extension but not navigating to a supported Copilot page. On `copilot.cloud.microsoft`, chat can be served from `/home`; the extension supports that route as well as URLs containing `chat` on the older supported hosts.

**Common mistake:** The extension loads but the console shows repeated `WebSocket connection failed` errors. This means the bridge server is not running yet — that's Step 3. The extension will auto-reconnect once the server starts.

**Common mistake:** The server returns HTTP 503 with "browser tab is not connected." The API server is reachable, but no extension WebSocket is connected. Check the supported host, reload the extension and Copilot tab, and look for the green connected message in the browser console.

## Step 3: Start the bridge server

```bash
python -m server
```

Startup logs should include the endpoint addresses:

```
INFO bridge.server: M365 Copilot Chat Bridge starting up.
INFO bridge.server: OpenAI Endpoint: http://127.0.0.1:8000/v1/chat/completions
INFO bridge.server: Browser WebSocket: ws://127.0.0.1:8000/ws
INFO bridge.server: MCP HTTP Endpoint: http://127.0.0.1:8000/mcp
```

Then within a few seconds, the browser console should show the green message: **"M365 Copilot Chat Bridge: Connected to local proxy server."**

The server also writes rotating logs to the gitignored `.logs/` directory: `server.log` for server/Uvicorn activity and `extension-diagnostics.jsonl` for structured extension diagnostic observations. The latter is populated only when diagnostics are enabled, may contain captured Copilot response text, and does not collect arbitrary Chrome DevTools console messages.

**Common mistake:** Running `python server.py` instead of `python -m server`. Both work, but using `-m` ensures the correct module resolution.

**Common mistake:** Port 8000 is already in use by another service. Check with `netstat -ano | findstr :8000` (Windows) or `lsof -i :8000` (macOS/Linux) and stop the conflicting process.

## Step 4: Test it

Send a test prompt. From PowerShell:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/v1/chat/completions" -Method Post -ContentType "application/json" -Body '{"messages":[{"role":"user","content":"Hello"}],"stream":true}'
```

Or from bash:

```bash
curl http://127.0.0.1:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hello"}],"stream":true}'
```

You should see SSE chunks streaming back with the Copilot Chat response.

**Common mistake:** The first response after loading a page with an existing conversation may echo the previous answer. This is a known issue — the second request onwards works correctly.

## Step 5: Use MCP (optional)

If your MCP client supports HTTP, point it at:

```text
http://127.0.0.1:8000/mcp
```

The server exposes one tool, `AskM365Copilot`.

**Common mistake:** Your MCP client can reach `/mcp`, but no browser tab is connected yet. Open M365 Copilot Chat so the extension can attach to `/ws`.

## Order matters

The startup sequence matters:

1. **Server first** — `python -m server`
2. **Browser second** — Navigate to a supported Copilot Chat host (extension auto-connects)
3. **Client last** — Send requests via API or MCP

If the extension connects before the server is ready, it retries every 5 seconds automatically. But the server must be running before any API or MCP requests will work.

## Something not working?

See the [Troubleshooting](README.md#troubleshooting) section in the README.
