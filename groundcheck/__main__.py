"""Allow running GroundCheck via `python -m groundcheck`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
