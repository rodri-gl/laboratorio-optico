"""Entrada independiente al programa directo."""

import sys

from optica.__main__ import main


if __name__ == "__main__":
    raise SystemExit(main(["simulate", *sys.argv[1:]]))
