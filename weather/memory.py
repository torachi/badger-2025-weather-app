# Memory for TLS. An HTTPS request needs one block of over 16 KB, and the heap
# soon breaks into smaller pieces: with 110 KB free the largest was at times
# 15 KB, and requests failed with OSError 12. So a block is set aside before
# anything else loads, and freed only for the length of a request (or a save:
# five forecasts are about 10 KB of JSON).

import gc
import sys

RESERVE_BYTES = 32 * 1024
# main.py leaves these loaded, with their images; only a reset leads back to them.
LEFTOVERS = ("/system/apps/startup", "/system/apps/menu")

_block = None


def drop_leftovers():
    for name in LEFTOVERS:
        sys.modules.pop(name, None)


def reserve():
    """Set the block aside, unless it already is. True if it is."""
    global _block
    if _block is None:
        gc.collect()
        try:
            _block = bytearray(RESERVE_BYTES)
        except MemoryError:
            print("[weather] no block to set aside for TLS")
    return _block is not None


def held():
    return _block is not None


def release():
    global _block
    _block = None
    gc.collect()
