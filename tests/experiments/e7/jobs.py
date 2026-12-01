"""Card-reader jobs for OSE-008 EXP-007 cases 7a, 7c and 7e (all run as MVSCE02).

USER/PASSWORD placeholders are filled in at submit time; nothing secret is stored.
"""

E7A = """//E7A      JOB (OSE),'OSE EXP-007 A',CLASS=A,MSGCLASS=A,
//             MSGLEVEL=(1,1),USER=&USER,PASSWORD=&PASS
//* CASE 7A: AN UNAUTHORIZED PROGRAM ISSUES SVC 34 'S OSEXP7'
//GO       EXEC PGM=TEST7A
//STEPLIB  DD  DSN=MVSCE01.E7.LOAD,DISP=SHR
//
"""

# 7c: a JCL command statement, written to the internal reader (no TSO SUBMIT)
E7C = """//E7C      JOB (OSE),'OSE EXP-007 C',CLASS=A,MSGCLASS=A,
//             MSGLEVEL=(1,1),USER=&USER,PASSWORD=&PASS
//GEN      EXEC PGM=IEBGENER
//SYSPRINT DD  SYSOUT=*
//SYSIN    DD  DUMMY
//SYSUT2   DD  SYSOUT=(A,INTRDR)
//SYSUT1   DD  DATA,DLM=@@
//E7CJCL   JOB (OSE),'OSE EXP-007 C2',CLASS=A,MSGCLASS=A,MSGLEVEL=(1,1)
// S OSEXP7
//BR14     EXEC PGM=IEFBR14
//
@@
//
"""

# 7e: a JES2 command card before the JOB statement, to the internal reader
E7E = """//E7E      JOB (OSE),'OSE EXP-007 E',CLASS=A,MSGCLASS=A,
//             MSGLEVEL=(1,1),USER=&USER,PASSWORD=&PASS
//GEN      EXEC PGM=IEBGENER
//SYSPRINT DD  SYSOUT=*
//SYSIN    DD  DUMMY
//SYSUT2   DD  SYSOUT=(A,INTRDR)
//SYSUT1   DD  DATA,DLM=@@
/*$VS,'S OSEXP7'
//E7EJES   JOB (OSE),'OSE EXP-007 E2',CLASS=A,MSGCLASS=A,MSGLEVEL=(1,1)
//BR14     EXEC PGM=IEFBR14
//
@@
//
"""
