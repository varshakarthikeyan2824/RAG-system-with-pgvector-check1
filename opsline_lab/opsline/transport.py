"""A fake network layer. It plays back a script of replies and errors."""

from dataclasses import dataclass, field


class TransportError(Exception):
    """The call failed before a proper answer came back."""


class ServerError(TransportError):
    """The server answered with a 5xx status."""


@dataclass
class Response:
    status: int
    body: dict = field(default_factory=dict)


class FakeTransport:
    """`script` is a list. Each item is a Response or an exception to raise.
    When the script runs out, the last item repeats."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def send(self, method, path, timeout):
        self.calls.append((method, path, timeout))
        index = min(len(self.calls), len(self.script)) - 1
        item = self.script[index]
        if isinstance(item, Exception):
            raise item
        return item
