# Ask M365 Copilot Chat MCP

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-green.svg)](https://www.python.org)
[![JavaScript](https://img.shields.io/badge/JavaScript-ES6+-yellow.svg)](https://developer.mozilla.org/en-US/docs/Web/JavaScript)

A local bridge that lets you use Microsoft 365 Copilot Chat programmatically instead of manually copy-pasting between apps. It runs a single local HTTP listener that exposes an OpenAI-compatible endpoint, an MCP endpoint, and the browser bridge needed to drive the authenticated chat session.

## How It Works

The project has three components that form a pipeline:

```
API Client / MCP Tool
        |
        v
  Local FastAPI Server (localhost:8000)
        |  WebSocket
        v
  Browser Extension (Edge/Chrome)
        |  DOM automation + MutationObserver
        v
  M365 Copilot Chat UI
```

1. **`server.py`** -- The main runtime. Starts one FastAPI listener on `127.0.0.1:8000`, serves the OpenAI-compatible endpoint at `/v1/chat/completions`, mounts the MCP HTTP endpoint at `/mcp`, and accepts the browser bridge connection at `/ws`.

2. **`extension/`** -- A Manifest V3 browser extension that connects supported Copilot Chat pages (`copilot.cloud.microsoft`, `m365.cloud.microsoft`, `microsoft365.com`, and `www.microsoft365.com`) to the local bridge. The current Copilot host supports chat from `/home`; older supported hosts activate on URLs containing `chat`. The content script receives prompts over the WebSocket, pastes them into the page editor, submits via Enter key, and captures the streamed response using a MutationObserver. The extension is vanilla JavaScript with no build step.

3. **`mcp_server.py`** -- Defines the MCP server and the `AskM365Copilot` tool that `server.py` mounts for HTTP use at `/mcp`.

**New here?** See the [Quick Start Guide](QUICKSTART.md) for step-by-step setup with common pitfalls.

## Prerequisites

- Python 3.10+
- Microsoft Edge or Google Chrome
- An M365 account with Copilot Chat access

## Setup

### 1. Install dependencies

```bash
python -m venv .venv
.venv/Scripts/activate      # Windows
# source .venv/bin/activate  # macOS/Linux
pip install -r requirements.txt
```

### 2. Load the browser extension

1. Open `edge://extensions` or `chrome://extensions`
2. Enable **Developer mode**
3. Click **Load unpacked** and select the `extension/` folder
4. Navigate to M365 Copilot Chat on a supported host -- the browser console should confirm the WebSocket connection

If the extension was already loaded when its files changed, click **Reload** for the extension in the browser's extensions page, then reload the Copilot Chat tab.

### 3. Start the bridge server

```bash
python -m server
```

The server listens on localhost port 8000.

Server output is written to the console and to rotating files under the gitignored `.logs/` directory. `server.log` contains server/Uvicorn activity; `extension-diagnostics.jsonl` contains structured diagnostic observations sent by the browser extension when a request has diagnostics enabled. It does not capture arbitrary Chrome DevTools console messages. Diagnostic observations may include captured Copilot response text. These files stay local and are not committed.

Current surfaces:

- OpenAI-compatible HTTP: `/v1/chat/completions`
- MCP over HTTP: `/mcp`
- Browser WebSocket: `/ws`

## Usage

**Direct API call** -- Send a `POST` request to `/v1/chat/completions` in OpenAI chat completion format with `stream: true`. Any tool or library that supports a custom OpenAI base URL can point at the local server.

**MCP over HTTP** -- Point your MCP client at:

```text
http://127.0.0.1:8000/mcp
```

The server exposes one tool, `AskM365Copilot`.


## Architecture Notes

- **Single WebSocket reader** -- One coroutine reads all incoming browser messages into an `asyncio.Queue`, eliminating competing-reader race conditions.
- **Request serialization** -- An `asyncio.Lock` ensures only one prompt flows through the bridge at a time (returns HTTP 429 if busy).
- **Observer lifecycle** -- The MutationObserver includes a content-received guard (prevents premature completion), a 500ms debounce, and a 90-second safety timeout.
- **Single local listener** -- The OpenAI-compatible API, MCP HTTP endpoint, and browser WebSocket all share one local server.
- **Shared MCP definition** -- `mcp_server.py` defines the MCP server once, and `server.py` exposes that server over HTTP.

## TODO

- Reproduce the reported stale-response case across sequential real MCP calls and compare each returned answer with the diagnostic `finalText` and emitted text, including the reported `+1`/`+2` markers.
- Add regression coverage for reused assistant bubbles and newly inserted bubbles.

## Project Structure

```
server.py              Main FastAPI runtime (OpenAI HTTP + MCP HTTP + WebSocket)
bridge_logging.py      Local rotating server and extension-diagnostic logs
mcp_server.py          MCP server definition (mounted by server.py)
listener_config.py     Shared local listener host/port/path constants
requirements.txt       Python dependencies
QUICKSTART.md          Step-by-step setup guide with common pitfalls
CONTRIBUTING.md        Contribution guidelines
CODE_OF_CONDUCT.md     Community standards
extension/
  manifest.json        Manifest V3 extension config
  rules.json           declarativeNetRequest header rules
  content.js           Content script (prompt automation + response capture)
.github/
  pull_request_template.md
```

## Troubleshooting

**Extension says "Disconnected. Will retry every 5s."** -- The bridge server may not be running. Start it with `python -m server`; the extension retries automatically. Confirm the tab is on a supported Copilot host. The current `copilot.cloud.microsoft` site may use `/home` rather than a path containing `chat`.

**Server starts but browser never connects / API returns HTTP 503** -- The server is running but has no browser WebSocket connected. Confirm the extension is enabled and loaded from this repo's `extension/` folder, reload the extension after manifest changes, and reload a supported Copilot Chat tab. The browser console should show **"M365 Copilot Chat Bridge: Connected to local proxy server."**

**Prompt is sent but response is empty** -- The DOM selectors may have changed if Microsoft updated the Copilot Chat UI. Open the browser console and check for errors from `content.js`.

**MCP tool returns "Cannot connect to bridge server"** -- The bridge server must be running before the tool can reach the browser session. Start `python -m server` first.

## Limitations

- One request at a time (serial, not parallel)
- DOM selectors may break if Microsoft changes the Copilot Chat UI
- Response text fidelity depends on MutationObserver timing -- occasional character drops on fast streams
- The bridge server and browser must be on the same machine

## Disclaimer

This tool automates your own authenticated M365 Copilot session locally. It does not access any Microsoft APIs or services beyond what your browser session already has access to. Use it in compliance with your organization's policies and Microsoft's Terms of Service. This project is not affiliated with or endorsed by Microsoft.

## License

Apache 2.0 -- see [LICENSE](LICENSE).
