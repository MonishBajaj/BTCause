#!/usr/bin/env python3
"""Explicit launcher for the isolated mock MIOS server."""

if __package__:
    from .server import main
else:
    from server import main


if __name__ == "__main__":
    main()
