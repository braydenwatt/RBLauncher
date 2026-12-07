"""Opt-in daily reporting for one macOS user profile."""
import datetime
import json
import os
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import urlparse
from uuid import UUID, uuid4

import requests


# Override with RBLAUNCHER_METRICS_URL for local testing.
METRICS_URL = "https://rblauncher-activity.wattbrayden-856.workers.dev/heartbeat"


class InstallMetrics:
    def __init__(self, directory):
        self.path = Path(directory) / "usage-statistics.json"
        self.url = os.environ.get("RBLAUNCHER_METRICS_URL", METRICS_URL)
        self.lock = Lock()
        self.pending = False
        try:
            self.state = json.loads(self.path.read_text())
            if not isinstance(self.state, dict):
                self.state = {}
        except (OSError, ValueError):
            self.state = {}

    @property
    def has_choice(self):
        return isinstance(self.state.get("enabled"), bool)

    @property
    def enabled(self):
        return self.state.get("enabled") is True

    @property
    def configured(self):
        endpoint = urlparse(self.url)
        return endpoint.scheme == "https" and bool(endpoint.hostname)

    def _save(self):
        temporary = self.path.with_name(f".usage-statistics-{uuid4().hex}.tmp")
        try:
            temporary.write_text(json.dumps(self.state))
            temporary.replace(self.path)
        finally:
            if temporary.exists():
                temporary.unlink()

    def set_enabled(self, enabled):
        with self.lock:
            self.state["enabled"] = enabled
            if enabled:
                self._get_installation_id()
            self._save()

    def _get_installation_id(self):
        installation_id = self.state.get("installation_id")
        try:
            if UUID(installation_id).version == 4:
                return installation_id
        except (AttributeError, TypeError, ValueError):
            pass

        installation_id = str(uuid4())
        self.state["installation_id"] = installation_id
        return installation_id

    def report(self):
        if not self.configured:
            return
        day = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        with self.lock:
            if (not self.enabled or self.pending or
                    self.state.get("last_report") == day):
                return
            previous_id = self.state.get("installation_id")
            installation_id = self._get_installation_id()
            if previous_id != installation_id:
                self._save()
            self.pending = True

        Thread(target=self._send, args=(day, installation_id), daemon=True).start()

    def _send(self, day, installation_id):
        try:
            with self.lock:
                if not self.enabled:
                    return
            response = requests.post(
                self.url,
                json={"installation_id": installation_id},
                timeout=5,
                allow_redirects=False,
            )
            if 200 <= response.status_code < 300:
                with self.lock:
                    self.state["last_report"] = day
                    self._save()
        except (requests.RequestException, OSError):
            pass
        finally:
            with self.lock:
                self.pending = False
