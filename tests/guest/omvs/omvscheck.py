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
# review R104-1: the UFSD session was not proven closed
FS_LEFT = "omvs: the UFSD session of this shell may still be open in UFSD."
FS_AUTH_REFUSED = "omvs: the UFSD session could not be closed: authorization was refused"
FS_CLOSE_ABEND = "omvs: the UFSD session close ended by ABEND U3906"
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


def fs_fatal_ok(screen: str) -> bool:
    """The end for a UFSD session not proven closed (R104-1): its messages,
    no normal exit line, no SECURITY line, and JSCBAUTH clear in FATAL."""
    st = states(screen).get("FATAL")
    return (st is not None and st[0] == 0 and FS_LEFT in screen and NOT_NORMAL in screen
            and not exit_codes(screen) and SECURITY not in screen and STAX_FAIL.search(screen) is None)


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
    # OSE-103 external commands (card acceptance numbers prefixed 103-)
    "x_library_dcb": "103-setup",
    "x_hello_runs": "103-1",
    "x_exit_status_shown": "103-1",
    "x_args_do_not_redirect": "103-4a",
    "x_refused_no_link": "103-2/4a",
    "x_no_linklist_fallback": "103-2",
    "x_abend_reported_shell_survives": "103-3",
    "x_jscbauth_clear_in_command": "103-6",
    "x_jscbauth_clear_at_ready": "103-6",
    "x_test_entries_absent_in_omvs": "103-4a",
    "x_unloaded_after_run": "R103-1",
    "x_loaded_copy_refused": "R103-1",
    "x_load_bound_to_entry": "R103-1",
    # OSE-104
    "c_no_grant_refused": "104-1",
    "c_ufsd_up": "104-setup",
    "c_pwd": "104-1",
    "c_mkdir": "104-1",
    "c_cd": "104-1",
    "c_cat": "104-1",
    "c_ls": "104-1",
    "c_cp": "104-1",
    "c_cp_binary": "104-2",
    "c_rm": "104-1",
    "c_echo": "104-1",
    "c_env_visible": "104-4",
    "c_env_not_changed": "104-4",
    "c_jscbauth_clear_at_ready": "104-1",
    "c_fs_closed_at_exit": "R104-1",
    "c_fs_termauthfail_caught": "R104-1",
    "c_fs_termabend_caught": "R104-1",
    "x_mvsce02_update_refused": "103-4b",
    "x_registry_unchanged_after_attempt": "103-4b",
    "shutdown_clean": "setup",
}

# OSE-103
STATUS = re.compile(r"OMVST STATUS RUNS=(\d+) RC=(-?\d+) ABEND=([0-9A-F]{6}) LOADCODE=([0-9A-F]{3}) "
                    r"REFUSED=(\d+) JLB=([0-9A-F]{6})")
JPA = re.compile(r"OMVST JPA (\S+) FOUND=(\d) CDE=([0-9A-F]{6})")
HELLO = re.compile(r"OSE-004 HELLO RC=(-?\d+)")
NOT_FOUND = "command not found"


def last_status(screen: str):
    """The last _status line on the screen as a dict, or None."""
    found = STATUS.findall(screen or "")
    if not found:
        return None
    runs, rc, abend, code, refused, jlb = found[-1]
    return {"runs": int(runs), "rc": int(rc), "abend": abend, "load_code": code, "refused": int(refused),
            "jlb": jlb}


def last_jpa(screen: str):
    """The last _jpa line: (name, where 0/1/2, CDE address), or None."""
    found = JPA.findall(screen or "")
    return (found[-1][0], int(found[-1][1]), found[-1][2]) if found else None


def verdict(checks: dict) -> tuple:
    """(ok, missing, failed): ok only if every REQUIRED check is present and True."""
    missing = sorted(k for k in REQUIRED if k not in checks)
    failed = sorted(k for k in REQUIRED if k in checks and checks[k] is not True)
    return (not missing and not failed, missing, failed)
