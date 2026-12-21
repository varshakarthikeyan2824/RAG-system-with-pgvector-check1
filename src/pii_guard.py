import re

import httpx

from src.config import get_settings

EMAIL_PATTERN = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    re.IGNORECASE,
)

PHONE_PATTERN = re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)")


class PIIAnalysisError(RuntimeError):
    """Raised when PII analysis cannot be completed safely."""


def _regex_matches(text: str) -> list[dict]:
    """Find email addresses and phone numbers using regular expressions."""
    matches = []

    for match in EMAIL_PATTERN.finditer(text):
        matches.append(
            {
                "start": match.start(),
                "end": match.end(),
                "entity_type": "EMAIL_ADDRESS",
            }
        )

    for match in PHONE_PATTERN.finditer(text):
        digits = re.sub(r"\D", "", match.group())

        if 10 <= len(digits) <= 15:
            matches.append(
                {
                    "start": match.start(),
                    "end": match.end(),
                    "entity_type": "PHONE_NUMBER",
                }
            )

    return matches


def _presidio_matches(text: str) -> list[dict]:
    """Ask the local Presidio Analyzer to detect personal information."""
    settings = get_settings()

    try:
        response = httpx.post(
            f"{settings.presidio_analyzer_url.rstrip('/')}/analyze",
            json={
                "text": text,
                "language": "en",
            },
            timeout=5,
        )
        response.raise_for_status()
        results = response.json()

    except (httpx.HTTPError, ValueError) as exc:
        raise PIIAnalysisError(
            "PII analysis service is unavailable or returned invalid data."
        ) from exc

    if not isinstance(results, list):
        raise PIIAnalysisError("PII analysis returned an invalid response.")

    matches = []

    for result in results:
        if not isinstance(result, dict):
            raise PIIAnalysisError("PII analysis returned an invalid result.")

        start = result.get("start")
        end = result.get("end")
        entity_type = result.get("entity_type")

        if (
            not isinstance(start, int)
            or isinstance(start, bool)
            or not isinstance(end, int)
            or isinstance(end, bool)
            or not isinstance(entity_type, str)
            or not entity_type
            or start < 0
            or end > len(text)
            or start >= end
        ):
            raise PIIAnalysisError("PII analysis returned invalid entity offsets.")

        matches.append(
            {
                "start": start,
                "end": end,
                "entity_type": entity_type,
            }
        )

    return matches


def redact_pii(text: str) -> str:
    """Detect and redact personal information before text is processed."""
    if not isinstance(text, str):
        raise TypeError("PII input must be text.")

    if not text:
        return text

    matches = _regex_matches(text)
    matches.extend(_presidio_matches(text))

    # Prefer longer matches when detected entities overlap.
    matches.sort(
        key=lambda item: (
            item["start"],
            -(item["end"] - item["start"]),
        )
    )

    selected = []
    last_end = -1

    for match in matches:
        if match["start"] < last_end:
            continue

        selected.append(match)
        last_end = match["end"]

    # Replace from right to left so earlier offsets remain valid.
    redacted = text

    for match in reversed(selected):
        replacement = f"[{match['entity_type']}]"
        redacted = redacted[: match["start"]] + replacement + redacted[match["end"] :]

    return redacted
