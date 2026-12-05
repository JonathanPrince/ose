"""OSE-202 EXP-004: the job of one end type (pure; host-tested by
tests/host/test_ose202_jcl.py)."""
MODES = {1: "RETURN", 2: "ABEND", 3: "S0C4", 4: "DETACH"}


def end_jcl(job, user, pw, loadlib, mode, dsn):
    return "\n".join([
        f"//{job:8} JOB (OSE),'OSE-202 EXP4',CLASS=A,MSGCLASS=A,",
        f"//             MSGLEVEL=(1,1),USER={user},PASSWORD={pw},",
        "//             REGION=8192K",
        f"//RUN      EXEC PGM=EXP4D,PARM='{MODES[mode]}'",
        f"//STEPLIB  DD  DSN={loadlib},DISP=SHR",
        "//SYSPRINT DD  SYSOUT=*",
        "//SYSTERM  DD  SYSOUT=*",
        "//STDOUT   DD  SYSOUT=*",
        "//STDERR   DD  SYSOUT=*",
        f"//EXP4OUT  DD  DSN={dsn},",
        "//             DISP=(NEW,CATLG,CATLG),UNIT=SYSDA,SPACE=(TRK,(1,1)),",
        "//             DCB=(RECFM=FB,LRECL=80,BLKSIZE=3120)",
        "//CHECK    EXEC PGM=IDCAMS,COND=EVEN",
        "//SYSPRINT DD  SYSOUT=*",
        "//SYSIN    DD  *",
        f"  LISTCAT ENTRIES({dsn}) ALL",
        f"  PRINT INDATASET({dsn}) CHARACTER",
        f"  DELETE {dsn} NONVSAM",
        "/*",
        "//",
    ]) + "\n"
