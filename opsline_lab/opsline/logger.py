"""A structured logger: one JSON object per line."""

import json
import sys

LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40}


class StructuredLogger:
    def __init__(self, service, level="INFO", stream=None):
        self.service = service
        self.threshold = LEVELS[level.upper()]
        self.stream = stream

    def log(self, level, event, **fields):
        if LEVELS[level] < self.threshold:
            return
        line = {"service": self.service, "level": level, "event": event}
        line.update(fields)
        stream = self.stream if self.stream is not None else sys.stderr
        stream.write(json.dumps(line, sort_keys=True) + "\n")

    def debug(self, event, **fields):
        self.log("DEBUG", event, **fields)

    def info(self, event, **fields):
        self.log("INFO", event, **fields)

    def warning(self, event, **fields):
        self.log("WARNING", event, **fields)

    def error(self, event, **fields):
        self.log("ERROR", event, **fields)


def logger_from(settings, stream=None):
    return StructuredLogger(settings.service_name, settings.log_level, stream)
