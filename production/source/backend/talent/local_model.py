"""Optional offline MLX provider. No HTTP endpoint, hosted API or cloud fallback."""

import json
import os
import subprocess
import time
from pathlib import Path

from django.conf import settings

from .ai_providers import (
    AIProviderMalformedResponse,
    AIProviderResult,
    AIProviderTimeout,
    AIProviderUnavailable,
    StructuredAIProvider,
)
from .engineering_prompt import EXTRACTIVE_PROTOCOL


class LocalQwenProvider(StructuredAIProvider):
    name = "local_qwen"

    def __init__(self):
        self.model = settings.RESUME_AI_MODEL
        self.python = Path(settings.LOCAL_QWEN_PYTHON)
        self.weights = Path(settings.LOCAL_QWEN_MODEL_PATH)
        self.timeout = settings.LOCAL_QWEN_TIMEOUT_SECONDS

    def generate(self, instructions, input_payload, schema, schema_name):
        if not self.python.is_absolute() or not self.python.is_file():
            raise AIProviderUnavailable("Local model runtime is not installed.")
        if not self.weights.is_absolute() or not (self.weights / "config.json").is_file():
            raise AIProviderUnavailable("Local model weights are not installed.")
        if schema_name == "engineering_achievements" and EXTRACTIVE_PROTOCOL not in instructions:
            instructions += EXTRACTIVE_PROTOCOL
        engineering = schema_name == "engineering_achievements"
        wire_schema = schema
        if engineering:
            # Compact on-device transport; returned data still uses ENTER's shared schema.
            fields = schema["properties"]["findings"]["items"]["properties"]
            wire_schema = {
                "type": "object",
                "required": ["findings"],
                "additionalProperties": False,
                "properties": {
                    "findings": {
                        "type": "array",
                        "maxItems": schema["properties"]["findings"].get("maxItems", 12),
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["signal_key", "quote", "project_name", "project_quote"],
                            "properties": {
                                key: fields[key]
                                for key in ("signal_key", "quote", "project_name", "project_quote")
                            }
                            | {
                                "details": {
                                    "type": "object",
                                    "additionalProperties": False,
                                    "properties": {
                                        key: {"type": "string"}
                                        for key in fields["details"]["properties"]
                                    },
                                }
                            },
                        },
                    }
                },
            }
            instructions += (
                "\nCOMPACT TRANSPORT: omit finding and origin; the application sets finding=quote "
                "and origin=ai_inference. In details use field:string pairs copied verbatim "
                "from quote, NOT value/quote objects. Omit unknown fields. Use short exact "
                "evidence spans; avoid repeating one long sentence for every label."
            )
        payload = {
            "instructions": instructions,
            "input": input_payload,
            "schema": wire_schema,
            "max_tokens": settings.RESUME_AI_MAX_OUTPUT_TOKENS,
            "max_input_chars": settings.RESUME_AI_MAX_INPUT_CHARS,
            "model_path": str(self.weights),
        }
        if len(json.dumps(payload)) > 4 * settings.RESUME_AI_MAX_INPUT_CHARS:
            raise AIProviderUnavailable("Local input exceeds configured limit.")
        # No credentials, proxy variables or cloud configuration enter the model process.
        env = {
            key: os.environ[key] for key in ("PATH", "TMPDIR", "SYSTEMROOT") if key in os.environ
        }
        env.update(
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            DO_NOT_TRACK="1",
            TOKENIZERS_PARALLELISM="false",
        )
        runner = Path(__file__).with_name("local_model_runner.py")
        started = time.monotonic()
        try:
            result = subprocess.run(
                [str(self.python), str(runner)],
                input=json.dumps(payload),
                capture_output=True,
                text=True,
                timeout=self.timeout,
                env=env,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise AIProviderTimeout("Local inference exceeded its time limit.") from error
        if result.returncode:
            # Never include stderr: a runtime exception could echo resume text.
            raise AIProviderUnavailable("Local inference failed.")
        try:
            output = json.loads(result.stdout)
            self.last_metrics = output.get("metrics", {})
            text = output["text"].strip()
            if text.startswith("```json\n") and text.endswith("\n```"):
                text = text[8:-4]
            data = json.loads(text)
            if not isinstance(data, dict):
                raise ValueError
        except (ValueError, KeyError, TypeError) as error:
            raise AIProviderMalformedResponse(
                "Local model did not return a JSON object."
            ) from error
        if engineering:
            if not isinstance(data.get("findings"), list):
                raise AIProviderMalformedResponse("Invalid local findings list.")
            for row in data["findings"]:
                if not isinstance(row, dict) or not isinstance(row.get("quote"), str):
                    raise AIProviderMalformedResponse("Invalid local finding.")
                row["finding"] = row["quote"]
                row["origin"] = "ai_inference"
                details = row.get("details", {})
                if not isinstance(details, dict) or any(
                    not isinstance(value, str) for value in details.values()
                ):
                    raise AIProviderMalformedResponse("Invalid local detail values.")
                # Preserve non-extractive values for the shared validator to reject;
                # do not conceal model mistakes in benchmark metrics.
                row["details"] = {
                    key: {"value": value, "quote": value} for key, value in details.items()
                }
        self.last_ownership_review = []
        if engineering:
            from .ownership_guard import guard_findings

            data, self.last_ownership_review = guard_findings(
                data, input_payload.get("document_text", "")
            )
            self.last_metrics["ownership_review_count"] = len(self.last_ownership_review)
        return AIProviderResult(
            data=data,
            provider=self.name,
            model=self.model,
            input_tokens=output.get("input_tokens", 0),
            output_tokens=output.get("output_tokens", 0),
            latency_ms=int((time.monotonic() - started) * 1000),
        )
