import json
import re
import threading


VISIT_ID = re.compile(r"[a-f0-9]{1,8}-[0-9]{1,10}")
EVENTS = {"ARRIVE", "PASS", "CANCEL", "ACK", "REJECT"}


class SerialBridge:
    def __init__(self, port, manager):
        self.port = port
        self.manager = manager
        self.connection = None
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def send(self, line):
        with self.lock:
            if self.connection is None:
                return False
            try:
                self.connection.write((line + "\n").encode("ascii"))
                return True
            except OSError:
                return False

    def run(self):
        import serial

        while not self.stop.is_set():
            try:
                with serial.Serial(self.port, 115200, timeout=0.25, write_timeout=0.5) as port:
                    with self.lock:
                        self.connection = port
                    buffer = bytearray()
                    while not self.stop.is_set():
                        chunk = port.read_until(b"\n", size=4096)
                        buffer.extend(chunk)
                        if len(buffer) > 8192:
                            buffer.clear()
                        elif buffer.endswith(b"\n"):
                            self.receive(buffer.decode("utf-8", errors="replace").strip())
                            buffer.clear()
            except (serial.SerialException, OSError):
                pass
            finally:
                with self.lock:
                    self.connection = None
                self.manager.disconnected()
            self.stop.wait(1)

    def receive(self, line):
        if line.startswith("ST,"):
            try:
                data = json.loads(line[3:])
            except ValueError:
                return
            if (isinstance(data, dict) and isinstance(data.get("g"), list)
                    and len(data["g"]) == 2
                    and all(isinstance(gate, dict) and "visit" in gate for gate in data["g"])
                    and isinstance(data.get("s"), list) and len(data["s"]) == 4
                    and all(isinstance(slot, dict) for slot in data["s"])
                    and isinstance(data.get("free"), int) and 0 <= data["free"] <= 4):
                self.manager.telemetry(data)
            return
        parts = line.split(",")
        if (len(parts) == 3 and parts[0] in EVENTS and parts[1] in ("0", "1")
                and VISIT_ID.fullmatch(parts[2])):
            event, lane, visit = parts
            self.manager.event(event, int(lane), visit)
