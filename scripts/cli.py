import sys

from backend.config import ServiceError


def run(action):
    try:
        print(action())
    except ServiceError as exc:
        sys.exit(exc.message)
    except ValueError as exc:
        sys.exit(str(exc))
    except Exception as exc:
        sys.exit(
            f"{type(exc).__name__}: operation failed. Check configuration, grants and service availability."
        )
