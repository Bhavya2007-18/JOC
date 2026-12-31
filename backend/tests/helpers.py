import subprocess
import sys
from contextlib import contextmanager

import psutil
from fastapi.testclient import TestClient

from main import app

LOCAL_ADDRESS = ("127.0.0.1", 50000)


def make_client(client=LOCAL_ADDRESS, base_url="http://127.0.0.1:8000") -> TestClient:
    """Client that looks like JOC's own window. Does not start the monitor threads."""
    return TestClient(app, base_url=base_url, client=client)


@contextmanager
def decoy_process(code: str = "import time; time.sleep(60)", **popen_kwargs):
    """A real child process that is safe to kill or re-prioritize."""
    process = subprocess.Popen([sys.executable, "-c", code], **popen_kwargs)
    try:
        yield psutil.Process(process.pid)
    finally:
        process.kill()
        process.wait()
