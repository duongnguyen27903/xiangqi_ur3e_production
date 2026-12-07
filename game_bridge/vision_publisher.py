"""Latest board snapshot transport; no camera or Gradio dependency."""
import json
import queue
import threading
import time
import websocket

class WebSocketPublisher:
    """Background, reconnecting publisher. Camera inference never waits for network I/O."""
    def __init__(self, url, raw):
        self.url = url
        self.raw = raw
        self.messages = queue.Queue(maxsize=1)  # latest complete state wins
        self.connected = False
        self.last_error = None
        self.thread = threading.Thread(target=self._run, name="xiangqi-ws-publisher", daemon=True)
        self.thread.start()

    def publish(self, payload, generation):
        payload = (payload, generation)
        try:
            self.messages.put_nowait(payload)
        except queue.Full:
            try:
                self.messages.get_nowait()
            except queue.Empty:
                pass
            try:
                self.messages.put_nowait(payload)
            except queue.Full:
                pass

    def clear(self):
        while True:
            try: self.messages.get_nowait()
            except queue.Empty: break

    def status_text(self):
        if self.connected:
            return f"WebSocket: CONNECTED → {self.url}"
        if self.last_error:
            return f"WebSocket: RECONNECTING ({self.last_error})"
        return f"WebSocket: CONNECTING → {self.url}"

    def _run(self):
        while True:
            conn = None
            try:
                conn = websocket.create_connection(self.url, timeout=3)
                conn.settimeout(0.2)
                conn.send(json.dumps({"type": "HELLO", "role": "camera", "client": "vision_runtime"}))
                self.connected = True
                self.last_error = None
                print(f"[WS] Connected to {self.url}")
                while True:
                    try:
                        payload, generation = self.messages.get(timeout=0.2)
                        age = int(time.time()*1000) - payload.get('timestamp', 0)
                        if 0 <= age <= 5000 and self.raw.generation_valid(generation):
                            conn.send(json.dumps(payload, ensure_ascii=False))
                    except queue.Empty:
                        pass
                    try:
                        # Drain WELCOME / heartbeat messages so the socket remains healthy.
                        conn.recv()
                    except websocket.WebSocketTimeoutException:
                        pass
            except Exception as exc:  # reconnect on server restart / network interruption
                self.connected = False
                self.last_error = str(exc)[:120]
                print("[WS] Disconnected:", self.last_error)
                time.sleep(1.0)
            finally:
                self.connected = False
                if conn:
                    try:
                        conn.close()
                    except Exception:
                        pass


