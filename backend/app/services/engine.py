import json
import os
import subprocess
import sys
from app.config import config


def process(payload: dict) -> subprocess.Popen:
    env = dict(os.environ, PYTHONUNBUFFERED='1')
    proc = subprocess.Popen([sys.executable, '-m', 'app.services.runner'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True, env=env)
    proc.stdin.write(json.dumps(payload) + '\n')
    proc.stdin.close()
    return proc


def extract(url: str, flat: bool = False, start: int = 1, end: int = 51) -> dict:
    proc = process({'action': 'extract', 'url': url, 'flat': flat, 'start': start, 'end': end})
    proc.stdin = None
    try:
        output, _ = proc.communicate(timeout=180)
    except subprocess.TimeoutExpired:
        import signal
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        raise ValueError('Network timed out') from None
    lines = output.splitlines()
    if not lines:
        raise ValueError('Extractor failed')
    result = json.loads(lines[-1])
    if result.get('error'):
        raise ValueError(result['error'])
    return result
