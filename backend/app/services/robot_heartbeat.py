import logging
import threading
import time
from typing import Optional

logger = logging.getLogger(__name__)

class RobotHeartbeat:
    def __init__(self, adapter, robot_lock: threading.Lock, interval_sec: float = 0.5):
        # ...existing code...
        self.adapter = adapter
        self.robot_lock = robot_lock
        self.interval_sec = interval_sec
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="RobotHeartbeat", daemon=True)
        self._thread.start()
        logger.info("Robot heartbeat started")

    def stop(self):
        if not self._thread:
            return
        self._stop.set()
        self._thread.join(timeout=3.0)
        self._thread = None
        logger.info("🛑 Robot heartbeat stopped")

    def _loop(self):
        while not self._stop.is_set():
            try:
                if self.adapter.mode == "live":
                    with self.robot_lock:
                        self.adapter.dashboard_reconnect()
                        self.adapter.control_reconnect()
                        self.adapter.receiver_reconnect()
                        #self.adapter.control_script()
                self._stop.wait(self.interval_sec)
            except Exception as e:
                logger.error(f"❌ Heartbeat loop error: {e}")
                time.sleep(0.5)

