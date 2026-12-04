"""OSE-020 verdicts from ufstest records (pure; host-tested).

Every verdict names what was observed, never more:
- G-6: where did bytes read or written through a handle (or a relative path
  from a working directory) opened before `F UFSD,UNMOUNT` of an earlier disk
  go? "redirected" = to the disk that moved into the handle's index (the
  audit's hypothesis U-7.5); "own" = to the file it was opened on; "error" =
  the request failed; "unknown" = none of these.
- G-15: after an I/O error in blk_free_all (truncate or unlink of a file
  whose indirect block cannot be read), do the direct blocks of the damaged
  file show another file's data once the space is reused? "cross-linked" =
  yes (U-7.6a confirmed); "intact" = the damaged file still shows its own
  data; "unknown" otherwise.
"""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ufsd"))
import ufsdtest as ut  # noqa: E402

BLOCK = 4096
DIRECT = 16 * BLOCK


def where(rec, own_sha, other_sha):
    """Classify one READ/KREAD/KWRITE record by its sha256."""
    if rec is None:
        return "unknown"
    if rec.get("open") == "fail" or rec.get("handle") == "none":
        return "error"
    got = rec.get("sha256")
    if got == other_sha and other_sha != own_sha:
        return "redirected"
    if got == own_sha:
        return "own"
    if rec.get("rc") not in (None, "0") or rec.get("ferr") not in (None, "0"):
        return "error"
    return "unknown"


def landed(own_read, other_read, written_sha):
    """Where data written through a held handle ended up, from read-backs of
    the file on its own disk and of the same-named file on the other disk."""
    on_own = own_read is not None and own_read.get("sha256") == written_sha
    on_other = other_read is not None and other_read.get("sha256") == written_sha
    if on_other and not on_own:
        return "redirected"
    if on_own and not on_other:
        return "own"
    if not own_read and not other_read:
        return "unknown"
    return "neither" if not (on_own or on_other) else "both"


def g6_verdict(parts: dict) -> str:
    """parts: name -> where/landed result. Confirmed if anything was
    redirected; refuted only if every part stayed on its own file system."""
    vals = set(parts.values())
    if "redirected" in vals:
        return "confirmed"
    if vals and vals <= {"own"}:
        return "refuted"
    if vals and vals <= {"own", "error"}:
        return "refuted (fails with an error)"
    return "inconclusive"


def direct_sha(kind, seed, size=DIRECT):
    return ut.sha(kind, seed, size)


def filler_sha():
    """The reusing file is pattern B: it repeats every 256 bytes, so every
    4096-byte block is the same and the result does not depend on the order
    in which UFSD's LIFO free cache hands the blocks back."""
    return hashlib.sha256(ut.pattern("B", 0, DIRECT)).hexdigest()


def g15_state(read_rec, kind, seed):
    """State of a damaged file's first 16 blocks after its space was reused:
    "intact", "cross-linked k/16" or "unknown". blk_free_all pushes addr[0],
    addr[1], ... onto the free cache until the cache (51 entries) is full;
    the rest leak (ufsd_sb_free_block). The reusing pattern-B file takes
    the pushed blocks back, so the damaged file reads as k blocks of B
    followed by its own blocks k..15. Every k from 0 to 16 is tried."""
    if read_rec is None or read_rec.get("open") == "fail":
        return "unknown"
    if read_rec.get("bytes") != str(DIRECT):
        return "unknown"
    got = read_rec.get("sha256")
    own = ut.pattern(kind, seed, DIRECT)
    fill = ut.pattern("B", 0, BLOCK)
    for k in range(17):
        if hashlib.sha256(fill * k + own[k * BLOCK:]).hexdigest() == got:
            return "intact" if k == 0 else f"cross-linked {k}/16"
    return "unknown"
