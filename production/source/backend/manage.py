#!/usr/bin/env python
import os
import sys


def main():
    if sys.argv[1:] == ["check_resume_operations", "--local-worker"] and os.path.isfile(
        "/.dockerenv"
    ):
        from talent.worker_probe import main as probe

        sys.exit(probe())
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
