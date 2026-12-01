"""Operator-prompt detection for OSE-008 EXP-007 (review R08-E7-1).

MVS reuses two-digit reply IDs during an IPL, so a prompt is identified by its
POSITION in the console log, not by its reply ID. Each IEF166D occurrence is
answered exactly once, always with N (suppress).
"""
import re

IEF166D = re.compile(r"\*(\d+)\s+IEF166D")


def new_prompts(console, start, answered):
    """Return [(index, reply_id, line)] for IEF166D lines at console[start:] whose
    absolute index is not in `answered` (a set of indices), in console order."""
    out = []
    for i in range(start, len(console)):
        m = IEF166D.search(console[i])
        if m and i not in answered:
            out.append((i, m.group(1), console[i]))
    return out
