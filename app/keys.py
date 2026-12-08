"""Key names, as used in config.yaml and shown in the app.

A hotkey is key names joined by "+", sorted, e.g. "<ctrl>+<shift>+<f1>" or
"<alt>+l". Names come from the physical key, so a key gets the same name
whatever modifiers are held (Ctrl+A is "a", not the control character pynput
reports on Windows), and the numpad has its own keys ("num_1" is not "1").
Modifiers are side-less: "ctrl" is either Ctrl key. AltGr stays "alt_gr".

Older config files used side names (ctrl_l, alt_r, ...) and could hold
control characters for Ctrl+letter: normalize() turns those into today's
names, so existing shortcuts keep working.
"""
from __future__ import annotations

import sys
from typing import Optional

from app.utils import forgeHotkey, getHotkey

WINDOWS = sys.platform == "win32"
MODIFIERS = frozenset({"ctrl", "alt", "shift", "cmd", "alt_gr"})

# Side-specific and legacy names -> the name used now.
ALIASES = {
    "ctrl_l": "ctrl", "ctrl_r": "ctrl", "alt_l": "alt", "alt_r": "alt",
    "shift_l": "shift", "shift_r": "shift", "cmd_l": "cmd", "cmd_r": "cmd",
    "win": "cmd", "super": "cmd", "control": "ctrl", "option": "alt",
}

# Windows virtual-key codes with no pynput Key name (or a better one here).
_WIN_VK = {
    0x6A: "num_multiply", 0x6B: "num_add", 0x6C: "num_separator", 0x6D: "num_subtract",
    0x6E: "num_decimal", 0x6F: "num_divide",
    0xA0: "shift", 0xA1: "shift", 0xA2: "ctrl", 0xA3: "ctrl", 0xA4: "alt", 0xA5: "alt",
    0x10: "shift", 0x11: "ctrl", 0x12: "alt", 0x5B: "cmd", 0x5C: "cmd",
}
# X11 keypad keysyms (numpad with NumLock on).
_X_KEYPAD = {0xFFAA: "num_multiply", 0xFFAB: "num_add", 0xFFAC: "num_separator", 0xFFAD: "num_subtract",
             0xFFAE: "num_decimal", 0xFFAF: "num_divide", 0xFF8D: "num_enter"}


def _special_names() -> dict[int, str]:
    """vk -> pynput Key name (f1, home, media_play_pause, ...), side-less."""
    from pynput.keyboard import Key
    names: dict[int, str] = {}
    for key in Key:
        vk = getattr(key.value, "vk", None)
        if vk is not None and vk not in names:
            names[vk] = ALIASES.get(key.name, key.name)
    return names


_SPECIAL: Optional[dict[int, str]] = None


def from_vk(vk: int) -> Optional[str]:
    """Windows: a key's name from its virtual-key code alone."""
    global _SPECIAL
    if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:  # letters, top-row digits
        return chr(vk).lower()
    if 0x60 <= vk <= 0x69:
        return f"num_{vk - 0x60}"
    if 0x70 <= vk <= 0x87:
        return f"f{vk - 0x6F}"
    if vk in _WIN_VK:
        return _WIN_VK[vk]
    if _SPECIAL is None:
        _SPECIAL = _special_names()
    if vk in _SPECIAL:
        return _SPECIAL[vk]
    char = _win_char(vk)
    return char if char else f"vk{vk}"


def _win_char(vk: int) -> Optional[str]:
    """The unshifted character of a punctuation key (e.g. "," or "-")."""
    try:
        import ctypes
        code = ctypes.windll.user32.MapVirtualKeyW(vk, 2)  # MAPVK_VK_TO_CHAR
    except (AttributeError, OSError):
        return None
    char = chr(code & 0xFFFF) if code & 0xFFFF else ""
    return char.lower() if char.isprintable() and char.strip() else None


def name_of(key) -> Optional[str]:
    """The name of a pynput key (Key or KeyCode), or None if it has none."""
    from pynput.keyboard import Key, KeyCode
    if isinstance(key, Key):
        if WINDOWS and key.value.vk is not None:
            return from_vk(key.value.vk)
        return ALIASES.get(key.name, key.name)
    if not isinstance(key, KeyCode):
        return None
    vk = getattr(key, "vk", None)
    if WINDOWS and vk is not None:
        return from_vk(vk)
    if vk is not None and 0xFFB0 <= vk <= 0xFFB9:  # X11 keypad digits
        return f"num_{vk - 0xFFB0}"
    if vk is not None and vk in _X_KEYPAD:
        return _X_KEYPAD[vk]
    char = key.char
    if char:
        if len(char) == 1 and ord(char) < 32:  # Ctrl+letter as a control character
            return chr(ord(char) + 96)
        return char.lower()
    return f"vk{vk}" if vk is not None else None


def normalize_name(name: str) -> str:
    name = name.strip().lower()
    if len(name) == 1 and ord(name) < 32 and name not in "\t\n\r":
        return chr(ord(name) + 96)  # old configs: Ctrl+A recorded as "\x01"
    return ALIASES.get(name, name)


def combo(names) -> str:
    """Hotkey text for a set of key names, sorted (the stored form)."""
    unique = sorted({normalize_name(n) for n in names if n})
    return forgeHotkey(unique) if unique else ""


def normalize(hotkey: str) -> str:
    """Today's form of a hotkey string from any version's config."""
    return combo(getHotkey(str(hotkey).strip()))


def parts(hotkey: str) -> list[str]:
    return getHotkey(hotkey)


def is_modifier_only(hotkey: str) -> bool:
    names = parts(hotkey)
    return bool(names) and all(n in MODIFIERS for n in names)


# Combos that already mean something everywhere, or that you'd hit while typing.
_RESERVED = {
    normalize(h) for h in (
        "<ctrl>+c", "<ctrl>+v", "<ctrl>+x", "<ctrl>+z", "<ctrl>+y", "<ctrl>+a", "<ctrl>+s", "<ctrl>+f",
        "<ctrl>+w", "<ctrl>+t", "<ctrl>+n", "<ctrl>+p", "<alt>+<f4>", "<alt>+<tab>", "<ctrl>+<alt>+<delete>",
        "<cmd>+l", "<cmd>+d", "<cmd>+e", "<cmd>+r", "<cmd>+<tab>", "<ctrl>+<shift>+<esc>",
    )
}


def warning(hotkey: str) -> Optional[str]:
    """Why a hotkey may be a poor choice: "typing" (a plain key you type),
    "reserved" (a common system/app shortcut), or None."""
    names = parts(hotkey)
    if not names:
        return None
    if normalize(hotkey) in _RESERVED:
        return "reserved"
    mods = {n for n in names if n in MODIFIERS}
    plain = [n for n in names if n not in MODIFIERS]
    typed = plain and all(len(n) == 1 or n in ("space", "enter", "backspace", "tab") for n in plain)
    if typed and mods <= {"shift"}:  # a key you type (Shift: its capital)
        return "typing"
    return None