"""Build-time cache for unchanged worker probes; never runs their database/mail handlers.

Run with the image's Python, at its final runtime source paths, with test settings and
no network. Hash-checked caches remain readable on the read-only runtime filesystem;
changed sources invalidate them. Do not disable runtime system checks or compile with -O.
"""

import os
import py_compile
import sys
from pathlib import Path


def main():
    if os.environ.get("APP_ENV") != "test" or os.environ.get("TESTING") != "true":
        raise RuntimeError("Bytecode preparation requires isolated build-time test settings.")
    sys.path.insert(0, "/app/backend")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    from django.core.management import load_command_class

    django.setup()
    for name in ("check_resume_operations", "check_candidate_job_alerts"):
        command = load_command_class("talent", name)
        # Keep exactly the same startup validation as management-command execution.
        # handle() is deliberately not called: no heartbeat, database or mail activity.
        command.check()
    own_path = Path(__file__).resolve()
    paths = {
        Path(module.__file__).resolve()
        for module in list(sys.modules.values())
        if isinstance(getattr(module, "__file__", None), str) and module.__file__.endswith(".py")
    } - {own_path}
    for path in sorted(paths):
        py_compile.compile(
            str(path),
            doraise=True,
            optimize=0,
            invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH,
        )
    print(f"Prepared {len(paths)} hash-checked startup caches; health logic unchanged.")


if __name__ == "__main__":
    main()
