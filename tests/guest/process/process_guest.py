"""OSE-203 guest tests for the process prototype (single-user lab only).

Runs inside the pinned tools image (tests/guest/process/run.sh starts it
through guest_run) in the MVSCE/ directory of a leased, disposable DASD volume.
One IPL; reuses the OSE-101 driver's TSO helpers (tests/guest/omvs/
omvs_guest.py) and its deploy job.

  deploy    OSELOAD.xmit -> MVSCE01.OSE.LOAD (OMVST, PROCT, PROCU, LDRCT,
            CTHREAD among the members)
  session P TSO as MVSCE01, CALL OMVST:
            positive binding (H-C3) with the RBCDE1 oracle (H-C5) and the
            driver address (H-C4); spawn with argv, environment and PWD, wait
            returns the exit code (acceptance 4); two children at once with
            distinct environments across an export, a foreground command
            between, a file built-in refused while they exist, a second spawn
            of a running module refused (acceptance 5, R203-5); literal
            envp/cwd through ose_spawn (_spawnlit, R203-9); end-status rows:
            U0042 and S0C4 caught, try() "fails", S13E by the shell
            (_endall); 49 words accepted and 50 refused
            (R203-3); attention (PA1) during wait is absorbed (R203-4); no
            pid reused over 20 spawns; exit refused once with a running
            child, then the child is ended; JSCBAUTH clear at READY
  session Q TSO as MVSCE01, CALL LDRCT: a foreign CTHREAD is in the job
            pack area before OMVST starts (collision, H-C3): every spawn
            refused and latched, no second IDENTIFY; then the gate bypassed
            once (_childhook 3): the RBCDE1 oracle must name the foreign
            CDE (H-C5 calibration) and the H-C4 value must differ
  session R TSO as MVSCE01, CALL OMVST: the address hook (_childhook 4)
            refuses, and the latch holds
  session E TSO as MVSCE01, CALL OMVST: a child sets JSCBAUTH (PROCT
            AUTH, the user's own grant); the second exit must end the shell
            fatally (R203-14), JSCBAUTH clear at READY
  session F TSO as MVSCE01, CALL OMVST: the forced end ABENDs U3907 at its
            DETACH (_childhook 5); after main's try() recovers, the shell
            must end fatally without its normal end (R203-13, R203-17)
  session D TSO as MVSCE01, CALL OMVST, last: an ABEND in the child
            outside try() (_childhook 2); what ends the shell, and when
  shutdown  clean

Every check is in REQUIRED with the card item or hypothesis it settles;
DEVIATIONS lists design expectations the guest showed do not hold (reported,
not part of the exit code; each needs a human decision).
Credentials come from the environment and are redacted from every saved file.
Exit 0 only if every required check passed and the shutdown was clean.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LIB = ROOT / "scripts" / "lib"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


og = _load("omvs_guest", ROOT / "tests" / "guest" / "omvs" / "omvs_guest.py")
guestjob, oc, hello = og.guestjob, og.oc, og.hello
READY, PROMPT, MORE = og.READY, og.PROMPT, og.MORE

REQUIRED = {
    "deploy": "setup",
    "p_baseline": "setup: no children, no IDENTIFY yet",
    "p_spawn_wait_rc": "acceptance 4: spawn, wait returns the exit code",
    "p_argv_env_pwd": "acceptance 4: argv, environment and working directory",
    "p_positive_bound": "H-C3 positive: IDENTIFY 4, not latched",
    "p_shell_major": "R203-12: the walk's shell major CDE is OMVST's (CDJPA, extent holds V(CTHREAD))",
    "p_hc4_driver": "H-C4: the driver's entry address is V(CTHREAD)",
    "p_hc5_oracle": "H-C5 positive: RBCDE1 names the shell's CDE",
    "p_two_running": "acceptance 5: two children run at the same time",
    "p_file_refused": "design §2: no file built-in while a child exists",
    "p_same_module_refused": "design §4: one running instance per module",
    "p_two_reaped": "acceptance 5 / R203-5: both reaped, each its own environment",
    "p_spawnlit": "R203-9: literal envp/cwd through ose_spawn, copies kept",
    "p_u0042": "design §5: ABEND in the module, caught",
    "p_s0c4": "design §5: S0C4 in the module, caught",
    "p_tryfail": "design §5: try() failed: not run",
    "p_s13e": "design §5: ended by the shell: S13E",
    # p_abend_outside runs last, in session D
    "p_argv49": "R203-3: 49 words accepted",
    "p_argv50": "R203-3: 50 words refused",
    "p_attention": "R203-4: attention during wait is absorbed",
    "p_pids_unique": "acceptance 5: no pid reused over 20 spawns",
    "p_exit_refused_once": "design §4: exit with a running child refused once",
    "p_exit_ends": "design §4: second exit ends the child, READY",
    "p_jscb_clear": "design §2: JSCBAUTH clear at READY",
    "q_collision_refused": "H-C3 collision: spawn refused (gate)",
    "q_latched": "R203-7/10: latched, no second IDENTIFY",
    "q_calibration": "H-C5 calibration: RBCDE1 names the foreign CDE",
    "q_hc4_differs": "H-C4: a foreign driver's address differs",
    "r_address_refused": "address hook refuses and latches",
    "e_forced_reap_auth_fatal": "R203-14: JSCBAUTH set by a child, found at the forced reap: fatal end",
    "e_jscb_clear_after": "R203-14: JSCBAUTH clear at READY after that end",
    "f_detach_abend_fatal": "R203-13/17: ABEND at the DETACH seam: recovered, child kept, fatal end",
    "f_jscb_clear_after": "R203-13: JSCBAUTH clear at READY after that end",
    "shutdown_clean": "OSE-003",
}

# Design expectations the guest showed do not hold. Reported on every run, not
# part of "ok": each needs a human decision (task card, phase 2 handoff).
DEVIATIONS = {
    "p_abend_outside": "design §5: ABEND outside try(): status from the ECB, shell continues "
                       "(runs 20261209T224140Z-131 and 20261209T225632Z-987: the shell ended "
                       "at its next terminal input, ENDED DUE TO ERROR)",
}

CHECKS, DATA = {}, {}


def norm(scr):
    """The screen as text, with Y-acute and diaeresis read as [ and ]: what
    s3270's default code page "bracket" showed for cc370's [ ]. Sessions run
    cp037 since OSE-210 F2 (b), where [ ] show as written; kept for old
    evidence and harmless otherwise. Rows are not joined: every row is padded to 80 columns,
    so a wrapped line cannot be told from a full one; the hooks this driver
    parses print lines shorter than 80 columns."""
    return "\n".join(r.rstrip() for r in scr.split("\n")).replace("Ý", "[").replace("¨", "]")


def nwait(s, pattern, label, timeout=60, fail=True):
    """Tso.wait on the normalized screen; returns the normalized text of
    every page shown while waiting (a full page ends in "***" and is kept
    before the Enter that clears it), so output split over pages is read."""
    end = time.time() + timeout
    pages = []
    while time.time() < end:
        time.sleep(2)
        s.t.do("Wait(3,Output)")
        scr = s.t.screen()
        if re.search(pattern, "\n".join(pages + [norm(scr)]), re.M):
            return "\n".join(pages + [norm(s.snap(label))])
        if re.search(MORE, scr, re.M):
            pages.append(norm(s.snap(label + "-more")))     # keep the screen the Enter clears
            s.t.do("Enter()")
    s.snap(label + "-timeout")
    if fail:
        raise TimeoutError(f"{s.tag} {label}: no {pattern!r} within {timeout}s")
    return None


def cmd(s, text, label, until, timeout=45):
    for _ in range(3):              # a full screen ends in "***": clear it first
        if not re.search(MORE, s.t.screen(), re.M):
            break
        s.t.do("Enter()")
        time.sleep(2)
    s.send(text)
    scr = nwait(s, until, label, timeout)
    time.sleep(1)
    return scr


_marks = [0]


def mark(s, label):
    """A unique line after a command with no output of its own."""
    _marks[0] += 1
    tag = f"M{_marks[0]:03d}"
    return cmd(s, f"_echo {tag}", label, re.escape(f"[_echo {tag}]"))


def pstatus(s, label):
    # Only output after the last "_pstatus" input line shown: since OSE-204
    # _pstatus prints six lines, and an earlier _pstatus still on the screen
    # matched while the new one waited behind "***" (OSE-204 run
    # 20261211T131806Z-569, q_pstatus_3). No extra command: session P times
    # two children against it (run 20261211T133301Z-1188).
    last = r"^_pstatus\s*$(?![\s\S]*^_pstatus\s*$)"
    scr = cmd(s, "_pstatus", label, last + r"[\s\S]*?OMVST PS4 RBSTAB=\w+ RBCDE=\w+ END")
    m = list(re.finditer(r"^_pstatus\s*$", scr, re.M))
    scr = scr[m[-1].end():] if m else scr
    p1 = re.findall(r"OMVST PS1 CH=(\d+) RUN=(\d+) ABN=(\d+) PID=(\d+) DRC=(-?\d+)", scr)
    p2 = re.findall(r"OMVST PS2 LATCH=(\d+) WHY=(\d+) IDRC=(\w+) IDS=(\d+) COMP=(\w+)", scr)
    p3 = re.findall(r"OMVST PS3 DRV=(\w+) BCDE=(\w+) LDRV=(\w+) SHL=(\w+)", scr)
    p4 = re.findall(r"OMVST PS4 RBSTAB=(\w+) RBCDE=(\w+) END", scr)
    if not (p1 and p2 and p3 and p4):
        return None
    d = dict(zip(("children", "running", "abnormal", "last_pid", "detach_rc"), map(int, p1[-1])))
    d.update(zip(("latched", "why", "idrc", "identifies", "last_comp"), p2[-1]))
    for f in ("latched", "why", "identifies"):
        d[f] = int(d[f])
    d.update(zip(("driver", "bind_cde", "last_drv", "bind_shell"), p3[-1]))
    d.update(zip(("rbstab", "rbcde"), p4[-1]))
    DATA[label] = d
    return d


def jpa(s, member, label):
    scr = cmd(s, f"_jpa {member}", label, rf"OMVST JPA {member} FOUND=\d CDE=\w+")
    m = re.findall(rf"OMVST JPA {member} FOUND=(\d) CDE=(\w+)", scr)
    DATA[label] = m[-1] if m else None
    return m[-1] if m else (None, None)


def spawn(s, line, label):
    """Run `line &`; the pid, or None (the refusal text is in DATA)."""
    # after this command's echo: an earlier "[n]" on the page must not match
    # (run 20261209T225632Z-987: "[17]" came after a "***" page break)
    # The anchor is the echo's last 14 characters at their last occurrence:
    # a long line wraps at column 80, but not within its last 14.
    a = re.escape(f"{line} &"[-14:])
    scr = cmd(s, f"{line} &", label,
              a + r"(?![\s\S]*" + a + r")[\s\S]*?(^\s*\[\d+\]\s*$|not started: [^\n]*)", 45)
    tail = scr[scr.rfind(line[:20]) if line[:20] in scr else 0:]
    m = re.findall(r"^\s*\[(\d+)\]\s*$", tail, re.M)
    if m:
        return int(m[-1])
    r = re.findall(r"not started: ([^\n]*)", tail)
    DATA[label] = r[-1].strip() if r else "?"
    return None


def wait_for(s, what, label, until, timeout=90):
    return cmd(s, f"wait {what}".strip(), label, until, timeout)


def session_p(s, dsn):
    og.call(s, dsn, "OMVST", "p-start", PROMPT)
    b = pstatus(s, "p_pstatus_0")
    CHECKS["p_baseline"] = b is not None and b["children"] == 0 and b["identifies"] == 0 and b["latched"] == 0
    jpa(s, "CTHREAD", "p_jpa_cthread_0")
    jpa(s, "OMVST", "p_jpa_omvst")

    # acceptance 4 and the positive binding case
    cmd(s, "export V=one", "p-export-one", r"\$")
    mark(s, "p-mark-1")
    pid = spawn(s, "proct 3 7 A x 'b c'", "p_spawn_a")
    DATA["p_pid_a"] = pid
    scr = wait_for(s, "$!", "p-wait-a", rf"\[{pid}\] exit status 7") if pid else ""
    CHECKS["p_spawn_wait_rc"] = bool(pid) and f"[{pid}] exit status 7" in scr
    CHECKS["p_argv_env_pwd"] = all(t in scr for t in ("PROCT A W1=[x]", "PROCT A W2=[b c]", "V=[one]")) \
        and re.search(r"PROCT A PWD=\[/[^\]]*\]", scr) is not None
    p = pstatus(s, "p_pstatus_a")
    cde = DATA.get("p_jpa_cthread_0") or (None, None)
    omvst = DATA.get("p_jpa_omvst") or (None, None)
    CHECKS["p_positive_bound"] = p is not None and p["identifies"] == 1 and p["latched"] == 0
    CHECKS["p_shell_major"] = (p is not None and omvst[1] not in (None, "000000")
                               and p["bind_shell"] == omvst[1])
    CHECKS["p_hc4_driver"] = p is not None and p["last_drv"] == p["driver"] and p["driver"] != "000000"
    CHECKS["p_hc5_oracle"] = (p is not None and int(p["rbstab"], 16) & 0xE0 == 0 and p["rbcde"] != "000000"
                              and p["rbcde"] in (p["bind_cde"], cde[1], omvst[1]))
    DATA["p_hc5_which"] = None if p is None else (
        "minor" if p["rbcde"] == p["bind_cde"] else "major" if p["rbcde"] == omvst[1] else "other")

    # acceptance 5, R203-5: two at once, across an export and a foreground command
    cmd(s, "export V=first", "p-export-first", r"\$")
    mark(s, "p-mark-2")
    p1 = spawn(s, "proct 25 0 P1 a1", "p_spawn_p1")
    cmd(s, "export V=second", "p-export-second", r"\$")
    mark(s, "p-mark-3")
    p2 = spawn(s, "procu 6 0 P2 b1", "p_spawn_p2")
    st = pstatus(s, "p_pstatus_two")
    CHECKS["p_two_running"] = bool(p1 and p2) and st is not None and st["running"] == 2
    scr = cmd(s, "ls /", "p-ls-refused", r"ls: file access is not available while processes exist")
    CHECKS["p_file_refused"] = "file access is not available while processes exist" in scr
    dup = spawn(s, "proct 1 0 Z", "p_spawn_dup")
    CHECKS["p_same_module_refused"] = dup is None and "already running" in str(DATA.get("p_spawn_dup"))
    cmd(s, "hello 5", "p-hello", r"OSE-004 HELLO RC=5")
    scr = wait_for(s, "", "p-wait-two", rf"\[{p1}\] exit status 0", 120) if p1 and p2 else ""
    CHECKS["p_two_reaped"] = (bool(scr) and f"[{p2}] exit status 0" in scr and "PROCT P1 PWD=" in scr
                              and re.search(r"PROCT P1 PWD=\[[^\]]*\] V=\[first\]", scr) is not None
                              and re.search(r"PROCT P2 PWD=\[[^\]]*\] V=\[second\]", scr) is not None)

    # R203-9: literal envp and cwd through ose_spawn
    scr = cmd(s, "_spawnlit", "p-spawnlit", r"OMVST SPAWNLIT RC1=-?\d+ PID1=\d+ RC2=-?\d+ PID2=\d+")
    m = re.findall(r"OMVST SPAWNLIT RC1=(-?\d+) PID1=(\d+) RC2=(-?\d+) PID2=(\d+)", scr)
    ok = bool(m) and m[-1][0] == "0" and m[-1][2] == "0"
    scr = wait_for(s, "", "p-wait-lit", rf"\[{m[-1][1]}\] exit status 0", 90) if ok else ""
    CHECKS["p_spawnlit"] = (ok and "PROCT L1 W1=[x y]" in scr and "PROCT L1 PWD=[/lit/one] V=[lit1]" in scr
                            and "PROCT L2 PWD=[/lit/two] V=[lit2]" in scr)

    # design §5 end-status rows
    pid = spawn(s, "proct 1 U42 U", "p_spawn_u42")
    scr = wait_for(s, "$!", "p-wait-u42", rf"\[{pid}\] ended by ABEND U0042") if pid else ""
    CHECKS["p_u0042"] = bool(scr)
    pid = spawn(s, "proct 1 S0C4 S", "p_spawn_s0c4")
    scr = wait_for(s, "$!", "p-wait-s0c4", rf"\[{pid}\] ended by ABEND S0C4") if pid else ""
    CHECKS["p_s0c4"] = bool(scr)
    cmd(s, "_childhook 1", "p-hook1", r"OMVST CHILDHOOK 1")
    pid = spawn(s, "proct 0 0 T", "p_spawn_tryfail")
    scr = wait_for(s, "$!", "p-wait-tryfail", rf"\[{pid}\] not run") if pid else ""
    CHECKS["p_tryfail"] = bool(scr) and "PROCT T " not in scr
    pid = spawn(s, "proct 60 0 K", "p_spawn_kill")
    scr = cmd(s, "_endall", "p-endall", r"OMVST ENDALL \d+")
    st = pstatus(s, "p_pstatus_endall")
    CHECKS["p_s13e"] = (bool(pid) and "OMVST ENDALL 1" in scr and st is not None and st["children"] == 0
                        and st["last_comp"] == "13E000" and st["detach_rc"] == 0)   # R203-13

    # R203-3: 49 words accepted, 50 refused (proct's own 3 words count)
    # "0 0" are two words: with 47 more the child gets 49 after argv[0]; the
    # first of the 47 is PROCT's tag, so it prints W1..W46 (the last is "u")
    words = " ".join(chr(ord("a") + i % 26) for i in range(47))
    pid = spawn(s, f"proct 0 0 {words}", "p_spawn_49")
    scr = wait_for(s, "$!", "p-wait-49", rf"\[{pid}\] exit status 0") if pid else ""
    CHECKS["p_argv49"] = bool(scr) and "W46=[u]" in scr and "W47=" not in scr
    pid = spawn(s, f"proct 0 0 {words} v", "p_spawn_50")
    CHECKS["p_argv50"] = pid is None and "49 words" in str(DATA.get("p_spawn_50"))
    if pid:                             # accepted by mistake: reap it
        wait_for(s, "$!", "p-wait-50", rf"\[{pid}\] ")

    # R203-4: attention during wait
    pid = spawn(s, "proct 10 0 Q", "p_spawn_attn")
    if pid:
        for _ in range(3):              # "wait" must reach the shell, not a "***" (run 20261211T133301Z-1188)
            if not re.search(MORE, s.t.screen(), re.M):
                break
            s.t.do("Enter()")
            time.sleep(2)
        s.send("wait $!")
        time.sleep(4)
        s.t.do("PA(1)")
        scr = nwait(s, rf"\[{pid}\] exit status 0", "p-wait-attn", 60, fail=False) or ""
        DATA["p_attn_screen"] = bool(scr)
        try:
            alive = mark(s, "p-mark-attn")
        except Exception as e:  # noqa: BLE001 - the shell left: start it again
            DATA["p_attn_left"] = str(e)[:200]
            alive = None
            og.call(s, dsn, "OMVST", "p-restart", PROMPT)
        DATA["p_attn_drained"] = "omvs: attention during wait ignored" in scr + (alive or "")
        CHECKS["p_attention"] = DATA["p_attn_screen"] and bool(alive) and DATA["p_attn_drained"]
    else:
        CHECKS["p_attention"] = False

    # acceptance 5: pids never reused
    pids = []
    for i in range(20):
        pid = spawn(s, f"procu 0 {i} R{i}", f"p_spawn_r{i}")
        if not pid:
            break
        wait_for(s, "$!", f"p-wait-r{i}", rf"\[{pid}\] exit status {i}")
        pids.append(pid)
    DATA["p_pids"] = pids
    CHECKS["p_pids_unique"] = len(pids) == 20 and pids == sorted(set(pids))

    # exit with a running child
    pid = spawn(s, "proct 60 0 X", "p_spawn_exit")
    scr = cmd(s, "exit", "p-exit-1", r"processes are running; wait for them, or exit again to end them")
    CHECKS["p_exit_refused_once"] = bool(pid) and "1 processes are running" in scr
    s.send("exit")
    scr = nwait(s, READY, "p-exit-2", 60, fail=False) or ""
    CHECKS["p_exit_ends"] = "omvs: ended 1 processes" in scr and "omvs: exit 0" in scr
    pr = og.probe(s, dsn, "p-ready", fail=False)
    DATA["p_probe_ready"] = pr
    CHECKS["p_jscb_clear"] = pr is not None and pr[0] == 0


def session_q(s, dsn):
    og.call(s, dsn, "LDRCT", "q-start", PROMPT)
    scr = norm(s.snap("q-entered"))
    DATA["q_ldrct"] = re.findall(r"LDRCT ENTER [^\n]*", scr)
    pid = spawn(s, "proct 0 0 C", "q_spawn_c")
    p = pstatus(s, "q_pstatus_1")
    CHECKS["q_collision_refused"] = (pid is None and "not bound" in str(DATA.get("q_spawn_c"))
                                     and p is not None and p["latched"] == 1 and p["why"] == 1
                                     and p["idrc"] in ("8", "14"))
    pid2 = spawn(s, "procu 0 0 C2", "q_spawn_c2")
    p2 = pstatus(s, "q_pstatus_2")
    CHECKS["q_latched"] = (pid2 is None and "spawn closed" in str(DATA.get("q_spawn_c2"))
                           and p2 is not None and p2["identifies"] == 1)
    foreign = jpa(s, "CTHREAD", "q_jpa_cthread")
    cmd(s, "_childhook 3", "q-hook3", r"OMVST CHILDHOOK 3")
    pid = spawn(s, "proct 0 0 K", "q_spawn_bypass")
    scr = wait_for(s, "$!", "q-wait-bypass", rf"\[{pid}\] (not run|exit status \d+|ended by ABEND \w+)", 90) \
        if pid else ""
    DATA["q_bypass_end"] = re.findall(rf"\[{pid}\] [^\n]*", scr) if pid else None
    p3 = pstatus(s, "q_pstatus_3")
    # Session Q has one CTHREAD CDE, the foreign one: IDENTIFY failed, so the
    # shell's minor CDE was never made (BCDE 000000). RBCDE1 must name it and
    # the driver address must be LDRCT's EPA of the foreign module. (Not
    # compared with session P: a separate address space with the same layout
    # gave the same address in run 20261209T225632Z-987.)
    epa = re.findall(r"LDRCT ENTER CTHREAD EPA=(\w+)", " ".join(DATA["q_ldrct"]))
    CHECKS["q_calibration"] = (bool(pid) and p3 is not None and foreign[1] not in (None, "000000")
                               and p3["bind_cde"] == "000000" and p3["rbcde"] == foreign[1]
                               and bool(epa) and p3["last_drv"] == epa[-1])
    CHECKS["q_hc4_differs"] = p3 is not None and p3["last_drv"] not in ("000000", p3["driver"])
    s.send("exit")
    scr = nwait(s, READY + "|exit again to end them", "q-exit", 60, fail=False) or ""
    if "exit again" in scr:             # a child still runs: the second exit ends it
        s.send("exit")
        scr = nwait(s, READY, "q-exit-2", 60, fail=False) or ""
    DATA["q_ldrct_leave"] = re.findall(r"LDRCT LEAVE [^\n]*", scr)


def session_d(s, dsn):
    """Last: an ABEND in the child outside try() (runs 20261209T222109Z-1602
    and 20261209T224140Z-131 ended the shell at its next command). Steps, each
    only while the shell is still there: a command that touches no process
    code (_echo), _pstatus (poll only), wait (reap). When TSO shows "ENDED DUE
    TO ERROR+", "?" asks for the completion code."""
    og.call(s, dsn, "OMVST", "d-start", PROMPT)
    cmd(s, "_childhook 2", "d-hook2", r"OMVST CHILDHOOK 2")
    pid = spawn(s, "proct 0 0 O", "d_spawn_outside")
    time.sleep(10)
    scr = norm(s.snap("d-after-10s"))
    DATA["d_screen_lines"] = [l for l in scr.split("\n") if l.strip()][-12:]
    steps, alive = [], None

    def gone():
        return re.search(READY + "|ENDED DUE TO ERROR", norm(s.t.screen()), re.M) is not None

    if pid and not gone():
        try:
            mark(s, "d-mark")
            steps.append("echo ok")
        except Exception:  # noqa: BLE001
            steps.append("echo ended the shell")
    if pid and not gone():
        try:
            DATA["d_pstatus"] = pstatus(s, "d_pstatus")
            steps.append("pstatus ok")
        except Exception:  # noqa: BLE001
            steps.append("pstatus ended the shell")
    if pid and not gone():
        s.send(f"wait {pid}")
        alive = nwait(s, rf"\[{pid}\] [^\n]+|{READY}|ENDED DUE TO ERROR", "d-wait-outside", 60, fail=False)
        steps.append("wait: " + ("; ".join(re.findall(rf"\[{pid}\] [^\n]+", alive or "")) or "no end line"))
    DATA["d_steps"] = steps
    DATA["d_wait"] = (alive or "").split("\n")[-8:]
    scr = norm(s.t.screen())
    DATA["d_ended"] = "ENDED DUE TO ERROR" in scr   # "?" gives no code here (run -987)
    if gone():                          # the shell ended: JSCBAUTH at READY
        DATA["d_probe_ready"] = og.probe(s, dsn, "d-ready", fail=False)
    CHECKS["p_abend_outside"] = bool(pid) and alive is not None and f"[{pid}] ended by ABEND U0043" in alive


def session_e(s, dsn):
    """R203-14: a child sets JSCBAUTH with the lab user's own SVC 244 grant
    (ADR 0009's accepted exposure); the second exit's forced reap must find
    it and end the shell fatally, with the bit cleared, not return normally."""
    og.call(s, dsn, "OMVST", "e-start", PROMPT)
    pid = spawn(s, "proct 15 AUTH E", "e_spawn_auth")
    scr = cmd(s, "exit", "e-exit-1", r"exit again to end them") if pid else ""
    refused = "1 processes are running" in scr
    # The child sets the bit 15 s after its start. Its TPUT lines reached the
    # screen only after the next input (run 20261210T084059Z-1668), so this
    # wait may time out; the line is then read from the second exit's screen.
    seen = nwait(s, r"PROCT E AUTH RC=-?\d+ JSCBAUTH=\d", "e-auth-set", 30, fail=False) or ""
    s.send("exit")
    end = nwait(s, READY + "|ENDED DUE TO ERROR", "e-exit-2", 60, fail=False) or ""
    time.sleep(3)
    end += "\n" + norm(s.snap("e-after"))
    DATA["e_end_lines"] = [l for l in end.split("\n") if l.strip()][-14:]
    DATA["e_auth_line"] = re.findall(r"PROCT E AUTH [^\n]*", seen + "\n" + end)
    DATA["e_probe"] = og.probe(s, dsn, "e-ready", fail=False)
    CHECKS["e_forced_reap_auth_fatal"] = (
        bool(pid) and refused and "JSCBAUTH=1" in " ".join(DATA["e_auth_line"])
        and "JSCBAUTH was set when the processes were ended" in end
        and "not returning to READY normally" in end and "ENDED DUE TO ERROR" in end
        and "omvs: exit " not in end)
    CHECKS["e_jscb_clear_after"] = DATA["e_probe"] is not None and DATA["e_probe"][0] == 0


def session_f(s, dsn):
    """R203-13/R203-17: the forced end ABENDs U3907 where its DETACH would be
    issued, after the child is marked forced (_childhook 5). The ABEND is a
    test seam, not an observed SVC 62 failure. main's try() must catch it,
    and main's own cleanup must find the child still recorded and end the
    shell fatally, without its normal end (no fs_close, no "omvs: exit")."""
    og.call(s, dsn, "OMVST", "f-start", PROMPT)
    pid = spawn(s, "proct 60 0 F", "f_spawn")
    cmd(s, "_childhook 5", "f-hook5", r"OMVST CHILDHOOK 5")
    scr = cmd(s, "exit", "f-exit-1", r"exit again to end them") if pid else ""
    refused = "1 processes are running" in scr
    s.send("exit")
    end = nwait(s, READY + "|ENDED DUE TO ERROR", "f-exit-2", 60, fail=False) or ""
    time.sleep(3)
    end += "\n" + norm(s.snap("f-after"))
    DATA["f_end_lines"] = [l for l in end.split("\n") if l.strip()][-14:]
    DATA["f_probe"] = og.probe(s, dsn, "f-ready", fail=False)
    CHECKS["f_detach_abend_fatal"] = (
        bool(pid) and refused and "recovered from ABEND S000 U3907" in end
        and "a process could not be ended (DETACH failed)" in end
        and "not returning to READY normally" in end and "ENDED DUE TO ERROR" in end
        and "omvs: ended" not in end and "omvs: exit " not in end)
    CHECKS["f_jscb_clear_after"] = DATA["f_probe"] is not None and DATA["f_probe"][0] == 0


def session_r(s, dsn):
    og.call(s, dsn, "OMVST", "r-start", PROMPT)
    cmd(s, "_childhook 4", "r-hook4", r"OMVST CHILDHOOK 4")
    pid = spawn(s, "proct 0 0 A", "r_spawn_a")
    pid2 = spawn(s, "proct 0 0 B", "r_spawn_b")
    p = pstatus(s, "r_pstatus")
    CHECKS["r_address_refused"] = (pid is None and "entry point" in str(DATA.get("r_spawn_a"))
                                   and pid2 is None and "spawn closed" in str(DATA.get("r_spawn_b"))
                                   and p is not None and p["latched"] == 1 and p["why"] == 4
                                   and p["identifies"] == 1)
    s.send("exit")
    s.wait(READY, "r-exit", 60, fail=False)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--mvsce", type=Path, default=Path("/work/sysgen/MVSCE"))
    a.add_argument("--evidence", type=Path, required=True)
    a.add_argument("--xmit", type=Path, required=True)
    a.add_argument("--volume", default="PUB000", help="RECEIVE VOLUME()")
    args = a.parse_args()
    au, ap = os.environ["GUEST_ADMIN_USER"], os.environ["GUEST_ADMIN_PASS"]
    secrets = [ap, os.environ.get("GUEST_PASS", "")]
    secrets = [x for x in secrets if x]
    ev = args.evidence
    ev.mkdir(parents=True, exist_ok=True)
    smoke = guestjob.load("mvs_smoke", LIB / "mvs-smoke.py")
    tso = guestjob.load("tso_smoke", LIB / "tso-smoke.py")
    dsn = f"{au}.OSE.LOAD"
    xmit = args.xmit.read_bytes()
    result = {"dsn": dsn, "xmit_sha256": hashlib.sha256(xmit).hexdigest(), "admin": au}
    print(f"xmit {args.xmit} sha256 {result['xmit_sha256']}")
    t0 = time.time()
    h = smoke.Herc(args.mvsce, ev / "hercules.log")
    try:
        for _mid, rx in smoke.IPL_SEQUENCE:
            h.wait(rx, smoke.IPL_TIMEOUT)
        print(f"IPL complete after {round(time.time() - t0)}s")
        h.send("/$S PRT1")
        h.wait(r"\$HASP(160|170|000).*PRINTER1|\$HASP150|PRINTER1", 60)
        values = {"USER": au, "PASS": ap, "HLQ": au, "VOLUME": args.volume}
        good, text = guestjob.run_job(smoke, h, args.mvsce, "OSEODEP", og.deploy_deck(xmit, values),
                                      {"DELOLD": "0000", "GONE": "0004", "STAGE": "0000", "RECV": "0000",
                                       "CLEANUP": "0000"}, result)
        members = hello.members_listed(text, dsn)
        DATA["members"] = members
        CHECKS["deploy"] = good and {"OMVST", "PROCT", "PROCU", "LDRCT", "CTHREAD"} <= set(members)
        print(f"deploy: members {members}")
        if CHECKS["deploy"]:
            mark0 = len(h.console)
            for tag, fn in (("p", session_p), ("q", session_q), ("r", session_r),
                            ("e", session_e), ("f", session_f), ("d", session_d)):
                s = og.Tso(tso, ev, tag, secrets)
                s.herc = h
                try:
                    s.logon(au, ap)
                    fn(s, dsn)
                except Exception as e:  # noqa: BLE001
                    DATA[f"session_{tag}_error"] = str(e)
                    print(f"session {tag}: ERROR {e}", file=sys.stderr)
                finally:
                    s.logoff()
                    (ev / f"{tag}-transcript.txt").write_text("\n".join(s.transcript) + "\n", encoding="utf-8")
            window = h.console[mark0:]
            DATA["console_abend_lines"] = [oc.redact(l, secrets) for l in window
                                           if re.search(r"ABEND|IEA995I|IEF450I|S806|CSV", l)]
    except Exception as e:  # noqa: BLE001
        result["error"] = str(e)
        print(f"ERROR {e}", file=sys.stderr)
    finally:
        rc = h.stop()
        mark = h.stop_mark if h.stop_mark is not None else len(h.console)
        _stopped, missing = smoke.shutdown_check(h.console, mark)
        CHECKS["shutdown_clean"] = not (h.quit_fallback or rc != 0 or h.exited_early or missing)
        failed = [k for k in REQUIRED if CHECKS.get(k) is not True]
        ok = not failed
        result.update(checks=CHECKS, data=DATA, failed=failed, ok=ok, deviations=sorted(DEVIATIONS),
                      required_count=len(REQUIRED), passed_count=len(REQUIRED) - len(failed), hercules_rc=rc,
                      shutdown_missing=missing, total_seconds=round(time.time() - t0))
        (ev / "mvslog.txt").write_text(oc.redact("\n".join(h.console), secrets) + "\n", encoding="utf-8")
        (ev / "result.json").write_text(oc.redact(json.dumps(result, indent=1), secrets) + "\n", encoding="utf-8")
        for k in REQUIRED:
            print(f"CHECK {k} ({REQUIRED[k]}): {CHECKS.get(k, 'MISSING')}")
        for k in DEVIATIONS:
            print(f"DEVIATION {k} ({DEVIATIONS[k]}): holds={CHECKS.get(k, 'MISSING')}")
        print(f"DATA {oc.redact(json.dumps(DATA), secrets)}")
        print(f"process: ok={ok} hercules rc={rc} total {result['total_seconds']}s")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
