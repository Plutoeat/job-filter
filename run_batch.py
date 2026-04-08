import sys
import os

LOG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data", "raw", "batch", "crawl.log"
)
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, data):
        for s in self.streams:
            try:
                s.write(data)
                s.flush()
            except Exception:
                pass

    def flush(self):
        for s in self.streams:
            try:
                s.flush()
            except Exception:
                pass

    def reconfigure(self, **kwargs):
        for s in self.streams:
            if hasattr(s, "reconfigure"):
                s.reconfigure(**kwargs)


log_f = open(LOG_FILE, "w", encoding="utf-8")
sys.stdout = Tee(sys.stdout, log_f)
sys.stderr = Tee(sys.stderr, log_f)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import time

print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Crawl started")

from batch_crawl import main

try:
    main(test_mode=False)
except Exception as e:
    import traceback

    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] FATAL ERROR: {e}")
    traceback.print_exc()

print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Crawl finished")
log_f.close()
