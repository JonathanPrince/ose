"""OSE-101 guest checks that need no guest: screen parsing and the verdict.

Used by omvs_guest.py inside the tools container and by the host suite
(tests/host/test_omvs_guest.py). Standard library only.
"""
import re

PROBE = re.compile(r"OSEJSCB JSCBAUTH=(\d) TESTAUTH=(\d+)")
RESOURCES = re.compile(r"OSEJSCB JSCBAUTH=(\d) TESTAUTH=(\d+) TASKS=(-?\d+) FREEK=(-?\d+) TOTALK=(-?\d+)")
ADDR = re.compile(r"OSEJSCB-ADDR JSCB=([0-9A-F]{6}) JSTCB=([0-9A-F]{6})")
STATE = re.compile(r"OMVST (\S+) JSCBAUTH=(\d) TESTAUTH=(\d+) HELD=(\d)")
STATE_JSCB = re.compile(r"OMVST \S+ JSCBAUTH=\d TESTAUTH=\d+ HELD=\d JSCB=([0-9A-F]{6})")
NOSTAX = re.compile(r"omvs: attention exit could not be set \(STAX rc=(\d+)\) - not starting")
SECURITY = "omvs: SECURITY: JSCBAUTH is still set after the SVC 244 clear."
STAX_FAIL = re.compile(r"omvs: the attention exit was not cancelled \(STAX rc=(\d+)\)")
NOT_NORMAL = "omvs: not returning to READY normally. LOGOFF now"
CLEARED = "omvs: authorization cleared (JSCBAUTH checked)"
EXIT_LINE = re.compile(r"omvs: exit (\d+)")
RECOVERED = re.compile(r"omvs: recovered from ABEND S([0-9A-F]{3}) U(\d{4})")
ECHO = re.compile(r"OMVST ECHO len=(\d+) \[(.*)\]")


def last_probe(screen: str):
    """The last OSEJSCB line on a screen as (bit, testauth rc), or None."""
    found = PROBE.findall(screen)
    return (int(found[-1][0]), int(found[-1][1])) if found else None


def last_resources(screen: str):
    """The last OSEJSCB lines as {bit, testauth, tasks, freek, totalk, jscb, jstcb}, or None."""
    found, addr = RESOURCES.findall(screen), ADDR.findall(screen)
    if not found or not addr:
        return None
    b, a, t, f, tk = found[-1]
    j, s = addr[-1]
    return {"bit": int(b), "testauth": int(a), "tasks": int(t), "freek": int(f), "totalk": int(tk),
            "jscb": j, "jstcb": s}


def resources_stable(probes: dict, base: str) -> bool:
    """Acceptance 1 (R101-3, R101-5), against the first probe of the session
    (`base`, taken before any shell ran): every probe counts the same tasks,
    and no less largest-block or total subpool 0 storage."""
    b = probes.get(base)
    if b is None or any(p is None for p in probes.values()):
        return False
    if b["tasks"] < 1 or b["freek"] <= 0 or b["totalk"] < b["freek"]:
        return False
    return all(p["tasks"] == b["tasks"] and p["freek"] >= b["freek"] and p["totalk"] >= b["totalk"]
               for p in probes.values())


def fatal_end_ok(screen: str, auth_set: bool, stax_rc=None) -> bool:
    """The shell's failure end (R101-1/2): the right messages, no normal exit
    line, and the FATAL state line showing the bit as the case expects."""
    st = states(screen).get("FATAL")
    if st is None or NOT_NORMAL not in screen or exit_codes(screen):
        return False
    if (SECURITY in screen) != auth_set or st[0] != (1 if auth_set else 0):
        return False
    m = STAX_FAIL.search(screen)
    return (m is not None and int(m.group(1)) == stax_rc) if stax_rc is not None else m is None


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
    "abend_recovered_verified_message": "2a",
    "abendx_held_before_abend": "2a",
    "abendx_ready": "2",
    "next_start_clears": "2a",
    "resources_stable": "1",
    "staxfail_caught": "R101-2",
    "staxfail_clear": "R101-2",
    "staxfail_pa1_safe": "R101-2",
    "nostax_refused": "R101-6",
    "clearfail_caught": "R101-1",
    "logoff_clears": "R101-1",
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
