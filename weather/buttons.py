# Button helpers on top of badgeware's io: taps, auto-repeat while held, long
# presses, and "swallowed" buttons that are ignored until released (a press
# that only woke the screen, or one that opened or closed a screen).

from badgeware import io

REPEAT_DELAY_MS = 380   # auto-repeat starts after this (as in the 2026 app)
REPEAT_EVERY_MS = 110

_down_at = {}       # button -> ticks when it went down
_next_repeat = {}   # button -> ticks of its next auto-repeat
_swallowed = set()  # ignored until released
_fired = set()      # long press already acted, until released
_released_ignored = set()   # swallowed buttons that came up this frame


def track(ticks):
    """Call once per frame before any of the checks below."""
    for button in io.pressed:
        _down_at[button] = ticks
        _next_repeat[button] = ticks + REPEAT_DELAY_MS
    _released_ignored.clear()
    for button in list(_down_at):
        if button not in io.held and button not in io.pressed:
            if button in _swallowed:
                _released_ignored.add(button)   # its release is ignored too
            del _down_at[button]
            _next_repeat.pop(button, None)
            _swallowed.discard(button)
            _fired.discard(button)


def any_activity():
    return bool(io.pressed) or bool(io.held) or bool(io.released)


def swallow(buttons):
    """Ignore these buttons until they are released (only those down right now:
    a button that is up would never be released, and would stay ignored)."""
    for button in buttons:
        if button in io.pressed or button in io.held:
            _swallowed.add(button)


def tapped(button):
    return button in io.pressed and button not in _swallowed


def released(button):
    """True in the frame `button` comes up (unless it was being ignored)."""
    return (button in io.released and button not in _swallowed
            and button not in _released_ignored)


def first_press(button):
    """True if `button` went down this frame (not an auto-repeat)."""
    return button in io.pressed


def repeating(button, ticks, every=REPEAT_EVERY_MS):
    """True on the press and then every `every` ms while held."""
    if button in _swallowed:
        return False
    if button in io.pressed:
        return True
    if button in io.held and ticks >= _next_repeat.get(button, 1 << 62):
        _next_repeat[button] = ticks + every
        return True
    return False


def long_press(button, ticks, ms):
    """True once when `button` has been held for `ms`."""
    if button in _swallowed or button in _fired or button not in io.held:
        return False
    if ticks - _down_at.get(button, ticks) >= ms:
        _fired.add(button)
        return True
    return False
