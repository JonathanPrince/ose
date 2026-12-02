"""OSE-101 guest checks that need no guest: screen parsing and the verdict.

Used by omvs_guest.py inside the tools container and by the host suite
(tests/host/test_omvs_guest.py). Standard library only.
"""
import re

PROBE = re.compile(r"OSEJSCB JSCBAUTH=(\d) TESTAUTH=(\d+)")
STATE = re.compile(r"OMVST (\S+) JSCBAUTH=(\d) TESTAUTH=(\d+) HELD=(\d)")
EXIT_LINE = re.compile(r"omvs: exit (\d+)")
RECOVERED = re.compile(r"omvs: recovered from ABEND S([0-9A-F]{3}) U(\d{4})")
ECHO = re.compile(r"OMVST ECHO len=(\d+) \[(.*)\]")


def last_probe(screen: str):
    """The last OSEJSCB line on a screen as (bit, testauth rc), or None."""
    found = PROBE.findall(screen)
    return (int(found[-1][0]), int(found[-1][1])) if found else None


def states(screen: str) -> dict:
    """OMVST state lines by tag: {tag: (jscbauth, testauth, held)}; the last one wins."""
    return {t: (int(j), int(a), int(h)) for t, j, a, h in STATE.findall(screen)}


def exit_codes(screen: str) -> list:
    return [int(x) for x in EXIT_LINE.findall(screen)]


def redact(text: str, secrets) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "<redacted>")
    return text


# Every check the run must pass, with the card acceptance item it serves.
# The unrecovered-ABEND probe is recorded, not required (card 2a: "the last
# case's result is recorded either way").
REQUIRED = {
    "deploy": "setup",
    "baseline_clear": "2a",
    "start_prompt_exit": "1",
    "exit_clear": "2a",
    "repeat_starts": "1",
    "exit_code_7": "1",
    "unknown_command": "1",
    "bad_exit_operand": "1",
    "hooks_absent_in_omvs": "1",
    "hook_auth_held_then_cleared": "2a",
    "attention_message": "2",
    "attention_clear": "2a",
    "abend_recovered_message": "2",
    "abend_recovered_clear": "2a",
    "abendx_held_before_abend": "2a",
    "abendx_ready": "2",
    "next_start_clears": "2a",
    "mvsce02_refused_message": "3",
    "mvsce02_no_authority": "3",
    "mvsce02_no_abend": "3",
    "shutdown_clean": "setup",
}


def verdict(checks: dict) -> tuple:
    """(ok, missing, failed): ok only if every REQUIRED check is present and True."""
    missing = sorted(k for k in REQUIRED if k not in checks)
    failed = sorted(k for k in REQUIRED if k in checks and checks[k] is not True)
    return (not missing and not failed, missing, failed)
