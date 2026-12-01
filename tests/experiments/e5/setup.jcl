//E5SETUP  JOB (OSE),'OSE-007 E-5 SETUP',CLASS=A,MSGCLASS=A,
//             MSGLEVEL=(1,1),USER=&USER,PASSWORD=&PASS
//*--------------------------------------------------------------------
//* OSE-007 EXPERIMENT E-5 (DISPOSABLE GUEST ONLY).  RUNS AS THE ADMIN
//* USER; USER AND PASSWORD ARE FILLED IN AT SUBMIT TIME, NEVER HERE.
//*  ALLOC: MVSCE01.E5.CNTL(E5A) = PROBE JOB WHOSE CARD NAMES NEITHER
//*         USER= NOR PASSWORD=.  MVSCE02 SUBMITS IT FROM TSO (CASE A).
//*  GEN:   THE SAME PROBE, JOB E5PRODB, TO THE INTERNAL READER WITHOUT
//*         THE TSO SUBMIT COMMAND (CASE B).
//* THE PROBE ONLY READS ITS OWN ASCB/ASXB/ACEE.  IT NEVER READS
//* ASXBPSWD.
//*--------------------------------------------------------------------
//ALLOC    EXEC PGM=IEBUPDTE,PARM=NEW
//SYSPRINT DD  SYSOUT=*
//SYSUT2   DD  DSN=MVSCE01.E5.CNTL,DISP=(NEW,CATLG),UNIT=SYSDA,
//             SPACE=(TRK,(5,5,5)),DCB=(RECFM=FB,LRECL=80,BLKSIZE=3120)
//SYSIN    DD  DATA,DLM=@@
./ ADD NAME=E5A
//MVSCE02A JOB (OSE),'OSE-007 E-5 A',CLASS=A,MSGCLASS=A,MSGLEVEL=(1,1)
//PROBE    EXEC PGM=BREXX,REGION=8192K,PARM='RXRUN'
//STDIN    DD  DUMMY
//STDOUT   DD  SYSOUT=*
//STDERR   DD  SYSOUT=*
//RXRUN    DD  *
 /* REXX: E-5 identity probe, reads only its own control blocks */
signal on syntax
m = 16777216
ascb = x2d(c2x(storage('00000224', 4))) // m
asxb = x2d(c2x(storage(d2x(ascb + 108, 8), 4))) // m
say 'E5OUT ASXBUSER' storage(d2x(asxb + 192, 8), 7)
acee = x2d(c2x(storage(d2x(asxb + 200, 8), 4))) // m
if acee = 0 then say 'E5OUT ACEE NONE'
else do
  say 'E5OUT ACEEID' storage(d2x(acee, 8), 4)
  say 'E5OUT ACEESP' x2d(c2x(storage(d2x(acee + 4, 8), 1)))
  l = x2d(c2x(storage(d2x(acee + 20, 8), 1)))
  say 'E5OUT USER' substr(storage(d2x(acee + 21, 8), 8), 1, l)
  l = x2d(c2x(storage(d2x(acee + 29, 8), 1)))
  say 'E5OUT GROUP' substr(storage(d2x(acee + 30, 8), 8), 1, l)
end
say 'E5OUT END'
exit 0
syntax:
say 'E5OUT ERROR' rc 'line' sigl
exit 8
/*
@@
//GEN      EXEC PGM=IEBGENER
//SYSPRINT DD  SYSOUT=*
//SYSIN    DD  DUMMY
//SYSUT2   DD  SYSOUT=(A,INTRDR)
//SYSUT1   DD  DATA,DLM=@@
//E5PRODB  JOB (OSE),'OSE-007 E-5 B',CLASS=A,MSGCLASS=A,MSGLEVEL=(1,1)
//PROBE    EXEC PGM=BREXX,REGION=8192K,PARM='RXRUN'
//STDIN    DD  DUMMY
//STDOUT   DD  SYSOUT=*
//STDERR   DD  SYSOUT=*
//RXRUN    DD  *
 /* REXX: E-5 identity probe, reads only its own control blocks */
signal on syntax
m = 16777216
ascb = x2d(c2x(storage('00000224', 4))) // m
asxb = x2d(c2x(storage(d2x(ascb + 108, 8), 4))) // m
say 'E5OUT ASXBUSER' storage(d2x(asxb + 192, 8), 7)
acee = x2d(c2x(storage(d2x(asxb + 200, 8), 4))) // m
if acee = 0 then say 'E5OUT ACEE NONE'
else do
  say 'E5OUT ACEEID' storage(d2x(acee, 8), 4)
  say 'E5OUT ACEESP' x2d(c2x(storage(d2x(acee + 4, 8), 1)))
  l = x2d(c2x(storage(d2x(acee + 20, 8), 1)))
  say 'E5OUT USER' substr(storage(d2x(acee + 21, 8), 8), 1, l)
  l = x2d(c2x(storage(d2x(acee + 29, 8), 1)))
  say 'E5OUT GROUP' substr(storage(d2x(acee + 30, 8), 8), 1, l)
end
say 'E5OUT END'
exit 0
syntax:
say 'E5OUT ERROR' rc 'line' sigl
exit 8
/*
//
@@
//
