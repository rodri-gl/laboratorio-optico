"""Entrada independiente al programa inverso."""

import sys

from optica.__main__ import main


if __name__ == "__main__":
    raise SystemExit(main(["invert", *sys.argv[1:]]))
