import logging
import re


class SensitiveValueFilter(logging.Filter):
    """Redact common credential shapes if a dependency includes them in a log message."""

    patterns = (
        re.compile(r"(?i)(authorization\s*[:=]\s*(?:token|bearer)\s+)[^\s,;]+"),
        re.compile(
            r"(?i)(?<![\w-])((?:password|(?:client[_-]?)?secret|access[_-]?key|session|"
            r"(?:id[_-]?|access[_-]?|refresh[_-]?)?token|code|state|nonce|code_verifier|(?:notice_)?challenge)"
            r"[\"']?\s*[:=]\s*[\"']?)[^\s,;\"'&]+"
        ),
    )

    def filter(self, record):
        message = record.getMessage()
        for pattern in self.patterns:
            message = pattern.sub(r"\1[REDACTED]", message)
        # Formatters append exception text after the message filter runs. It can
        # contain document contents, SDK payloads or credentials; retain category only.
        if record.exc_info:
            category = record.exc_info[0].__name__
            record.exc_info = None
            record.exc_text = f"{category}: exception details withheld"
        elif record.exc_text:
            record.exc_text = "Exception details withheld"
        record.msg = message
        record.args = ()
        return True
