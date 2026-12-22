import asyncio
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import JSONResponse, StreamingResponse
from bridge_logging import configure_logging, log_extension_diagnostic
from listener_config import HOST, MCP_PATH, MCP_URL, OPENAI_PATH, OPENAI_URL, PORT, WS_PATH, WS_URL
from mcp_server import mcp

logger = logging.getLogger("bridge.server")


class BridgeRequestError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class BridgeRequestSession:
    def __init__(self, prompt: str, diagnostics: bool = False):
        self.prompt = prompt
        self.diagnostics = diagnostics
        self.ws = None
        self.lock_acquired = False

    async def open(self):
        global browser_ws

        self.ws = browser_ws
        if not self.ws:
            raise BridgeRequestError(503, "M365 Copilot Chat browser tab is not connected.")

        if request_lock.locked():
            raise BridgeRequestError(429, "Another request is already in progress. Please wait.")

        await request_lock.acquire()
        self.lock_acquired = True

        while not msg_queue.empty():
            try:
                msg_queue.get_nowait()
            except asyncio.QueueEmpty:
                break

        try:
            await self.ws.send_json({"type": "SEND_PROMPT", "text": self.prompt, "diagnostics": self.diagnostics})
        except Exception as exc:
            raise BridgeRequestError(503, "M365 Copilot Chat browser tab is not connected.") from exc

    async def close(self):
        if self.lock_acquired:
            request_lock.release()
            self.lock_acquired = False

    async def iter_messages(self):
        try:
            while True:
                msg = await msg_queue.get()
                msg_type = msg.get("type")

                if msg_type == "CHUNK":
                    yield {"kind": "chunk", "text": msg.get("text", "")}
                elif msg_type == "DIAG" and self.diagnostics:
                    yield {"kind": "diagnostic", "observation": msg.get("observation", {})}
                elif msg_type == "DONE":
                    logger.info("Completed response streaming successfully.")
                    break
                elif msg_type == "DISCONNECTED":
                    logger.warning("Browser disconnected during response streaming.")
                    break
        except Exception as exc:
            logger.exception("Error during response streaming: %s", exc)


def create_bridge_session(prompt: str, diagnostics: bool = False) -> BridgeRequestSession:
    return BridgeRequestSession(prompt, diagnostics=diagnostics)


def bridge_error_response(exc: BridgeRequestError) -> JSONResponse:
    return JSONResponse({"error": exc.message}, status_code=exc.status_code)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    logger.info("Bridge application starting.")
    async with mcp.session_manager.run():
        try:
            yield
        finally:
            logger.info("Bridge application stopping.")


app = FastAPI(lifespan=lifespan)
app.mount(MCP_PATH, mcp.streamable_http_app())
browser_ws = None  # Holds our active browser tab connection
msg_queue = asyncio.Queue()  # Single queue fed by the one reader coroutine
request_lock = asyncio.Lock()  # Serialize requests through the single browser WS

@app.websocket(WS_PATH)
async def websocket_endpoint(websocket: WebSocket):
    global browser_ws
    await websocket.accept()
    browser_ws = websocket
    logger.info("Browser tab connected to the local proxy.")
    try:
        while True:
            # Single reader: all incoming WS messages go into the queue
            raw = await websocket.receive_text()
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict) and parsed.get("type") == "DIAG":
                    log_extension_diagnostic(parsed.get("observation", {}))
                await msg_queue.put(parsed)
            except json.JSONDecodeError:
                pass  # Ignore non-JSON keepalive frames
    except Exception:
        browser_ws = None
        # Signal any in-flight stream that the connection is gone
        await msg_queue.put({"type": "DISCONNECTED"})
        logger.info("Browser tab disconnected from the local proxy.")

@app.post(OPENAI_PATH)
async def chat_completions(request: Request):
    body = await request.json()
    prompt = body["messages"][-1]["content"] if "messages" in body else ""
    diagnostics = bool(body.get("diagnostics", False))
    logger.info(
        "Received chat completion request (diagnostics=%s, prompt_chars=%d).",
        diagnostics,
        len(prompt),
    )

    try:
        session = create_bridge_session(prompt, diagnostics=diagnostics)
        await session.open()
    except BridgeRequestError as exc:
        logger.warning("Bridge request rejected with HTTP %d: %s", exc.status_code, exc.message)
        return bridge_error_response(exc)

    async def event_stream():
        try:
            async for message in session.iter_messages():
                if message["kind"] == "chunk":
                    chunk_payload = {
                        "choices": [{
                            "delta": {
                                "content": message["text"]
                            }
                        }]
                    }
                    yield f"data: {json.dumps(chunk_payload)}\n\n"
                elif message["kind"] == "diagnostic":
                    diagnostic_payload = {"diagnostic": message["observation"]}
                    yield f"data: {json.dumps(diagnostic_payload)}\n\n"
        finally:
            await session.close()

        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")

if __name__ == "__main__":
    import uvicorn
    configure_logging()
    logger.info("M365 Copilot Chat Bridge starting up.")
    logger.info("OpenAI Endpoint: %s", OPENAI_URL)
    logger.info("Browser WebSocket: %s", WS_URL)
    logger.info("MCP HTTP Endpoint: %s", MCP_URL)
    uvicorn.run(app, host=HOST, port=PORT, log_config=None)
