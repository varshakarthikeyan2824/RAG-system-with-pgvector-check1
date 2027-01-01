"""A small HTTP-like client that retries server errors."""

import time

from opsline.logger import logger_from
from opsline.retry import retry_call
from opsline.transport import ServerError, TransportError


class Client:
    def __init__(self, transport, settings, log=None, sleep=time.sleep):
        self.transport = transport
        self.settings = settings
        self.log = log or logger_from(settings)
        self.sleep = sleep

    def get(self, path):
        """GET `path`. Retries timeouts and 5xx answers. A 4xx is returned as is."""
        return self._request("GET", path)

    def post(self, path):
        return self._request("POST", path)

    def _request(self, method, path):
        def attempt():
            response = self.transport.send(
                method, path, timeout=self.settings.request_timeout_s
            )
            if response.status >= 500:
                raise ServerError(f"{method} {path} returned {response.status}")
            return response

        try:
            response = retry_call(
                attempt,
                attempts=self.settings.max_retries + 1,
                base_delay=self.settings.backoff_base_s,
                max_delay=self.settings.backoff_cap_s,
                sleep=self.sleep,
                log=self.log,
            )
        except TransportError as error:
            self.log.error("request_failed", method=method, path=path, error=str(error))
            raise
        self.log.info("request_done", method=method, path=path, status=response.status)
        return response
