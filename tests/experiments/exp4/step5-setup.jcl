//OSE4XS5S JOB (OSE),'OSE-202 EXP-004 S5',CLASS=A,MSGCLASS=A,
//             MSGLEVEL=(1,1),USER={USER},PASSWORD={PASS}
//*--------------------------------------------------------------------
//* OSE-202 EXP-004 STEP 5 SETUP.  DISPOSABLE GUEST ONLY.  HUMAN
//* APPROVAL A3 (2026-12-05): WRITE AND RUN THIS AUTHORIZED TEST HELPER;
//* IT RUNS ONLY AFTER ITS INDEPENDENT REVIEW (AGENTS.MD).  ADMIN USER;
//* USER AND PASSWORD ARE FILLED IN AT SUBMIT TIME, NEVER HERE.
//*  PROC:  SYS2.PROCLIB(OSEXP4)  RUNS OSEX4H PARM='HOLD' (FIXED)
//*         SYS2.PROCLIB(OSEXP4F) RUNS OSEX4H PARM='FREE=&A' (ONLY THE
//*         ADDRESS IS A SYMBOL; THE HELPER FREES NOTHING BUT A BLOCK
//*         THAT IT MARKED ITSELF, SEE BELOW)
//*  ASM/LKED: SYS2.LINKLIB(OSEX4H), AC=1.  SYS2.LINKLIB IS IN THE
//*         BASELINE'S APF LIST (SYSGEN JCL/SYSGEN04.JCL:101).  REMOVED
//*         BY STEP5-CLEANUP.JCL; THE VOLUME IS DISCARDED AFTER THE RUN.
//*--------------------------------------------------------------------
//PROC     EXEC PGM=IEBUPDTE,PARM=MOD
//SYSPRINT DD  SYSOUT=*
//SYSUT1   DD  DSN=SYS2.PROCLIB,DISP=OLD
//SYSUT2   DD  DSN=SYS2.PROCLIB,DISP=OLD
//SYSIN    DD  DATA,DLM=@@
./ ADD NAME=OSEXP4
//OSEXP4   PROC
//RUN      EXEC PGM=OSEX4H,PARM='HOLD',REGION=256K
//STEPLIB  DD  DSN=SYS2.LINKLIB,DISP=SHR
./ ADD NAME=OSEXP4F
//OSEXP4F  PROC A=000000
//RUN      EXEC PGM=OSEX4H,PARM='FREE=&A',REGION=256K
//STEPLIB  DD  DSN=SYS2.LINKLIB,DISP=SHR
@@
//ASM      EXEC PGM=IFOX00,PARM='OBJECT,NODECK'
//SYSLIB   DD  DSN=SYS1.MACLIB,DISP=SHR
//         DD  DSN=SYS1.AMODGEN,DISP=SHR
//SYSUT1   DD  UNIT=SYSDA,SPACE=(CYL,(1,1))
//SYSUT2   DD  UNIT=SYSDA,SPACE=(CYL,(1,1))
//SYSUT3   DD  UNIT=SYSDA,SPACE=(CYL,(1,1))
//SYSPRINT DD  SYSOUT=*
//SYSPUNCH DD  DUMMY
//SYSGO    DD  DSN=&&OBJ,UNIT=SYSDA,SPACE=(TRK,(5,5)),DISP=(,PASS)
//SYSIN    DD  *
*---------------------------------------------------------------------
* OSEX4H - OSE-202 EXP-004 STEP 5 TEST HELPER.  AUTHORIZED (AC=1).
* DISPOSABLE GUEST ONLY; NEVER INSTALLED ANYWHERE ELSE.
*
* PARM='HOLD'         GETMAIN 4096 BYTES OF CSA (SUBPOOL 241) IN KEY 0,
*                     MARK THE BLOCK (C'OSEX4H01' AND A STCK VALUE),
*                     WTO ITS ADDRESS, THEN STIMER WAIT 10 MINUTES.  THE
*                     EXPERIMENT CANCELS THE ADDRESS SPACE DURING THE
*                     WAIT.  IF IT IS NOT CANCELLED, THE HELPER FREES THE
*                     BLOCK ITSELF AND ENDS: IT NEVER LEAVES CSA BEHIND
*                     ON ITS OWN.
* PARM='FREE=HHHHHH'  FREE ONE BLOCK THAT A CANCELLED 'HOLD' LEFT.  ONLY
*                     IF THE ADDRESS IS 6 HEX DIGITS, DOUBLEWORD
*                     ALIGNED, THE WHOLE 4096 BYTES LIE INSIDE CSA
*                     (GDA CSAPQEP -> PQEREGN, PQESIZE) AND THE BLOCK
*                     STARTS WITH C'OSEX4H01'.  THE MARK IS CLEARED,
*                     THEN A CONDITIONAL FREEMAIN (RC FORM) OF SUBPOOL
*                     241.  RC 0 PROVES THE BLOCK WAS STILL ALLOCATED.
* ANY OTHER PARM: NOTHING IS DONE, RC 8.
* KEY 0 / SUPERVISOR STATE (MODESET) ONLY AROUND THE GETMAIN, THE MARK
* CHECK AND THE FREEMAIN.  ONE WTO PER RESULT (ROUTCDE 2,11):
*   EXP4 HELPER ACT=HOLD CSA=00HHHHHH RC=0000000N
*   EXP4 HELPER ACT=WEND CSA=00HHHHHH RC=0000000N  (NOT CANCELLED)
*   EXP4 HELPER ACT=FREE CSA=00HHHHHH RC=0000000N
*   EXP4 HELPER ACT=BADP / NOTC / NOTM (BAD PARM, NOT IN CSA, NO MARK)
* FIELDS: CVTGDA CVT+X'230' (AMODGEN CVT.MACRO:910); CSAPQEP GDA+8
* (AMODGEN IHAGDA.MACRO:28); PQESIZE PQE+X'14', PQEREGN PQE+X'18'
* (SYSGEN JCL/ZP60041.JCL:14272-14273, IHAPQE).
*---------------------------------------------------------------------
OSEX4H   CSECT
         SAVE  (14,12),,OSEX4H
         LR    12,15
         USING OSEX4H,12
         LA    2,SAVE
         ST    13,4(,2)
         ST    2,8(,13)
         LR    13,2
         L     1,0(,1)            A(PARM): HALFWORD LENGTH, TEXT
         LA    1,0(,1)
         LH    3,0(,1)            LENGTH
         LA    4,2(,1)            TEXT
         C     3,=F'4'
         BNE   TRYFREE
         CLC   0(4,4),=C'HOLD'
         BE    HOLD
         B     BADPARM
TRYFREE  C     3,=F'11'           FREE= AND 6 HEX DIGITS
         BNE   BADPARM
         CLC   0(5,4),=C'FREE='
         BNE   BADPARM
         MVC   HEXIN,5(4)
         BAL   14,FROMHEX         R5 = ADDRESS, R15 = 0 IF VALID HEX
         LTR   15,15
         BNZ   BADPARM
         B     FREE
*---------------------------------------------------------------------
HOLD     SR    5,5
         MODESET KEY=ZERO,MODE=SUP
         GETMAIN RC,LV=4096,SP=241
         LR    6,15               GETMAIN RC
         LTR   15,15
         BNZ   HOLDBACK
         LR    5,1                THE BLOCK
         MVC   0(8,5),MARK
         STCK  8(5)
HOLDBACK MODESET KEY=NZERO,MODE=PROB
         MVC   ACT,=C'HOLD'
         BAL   14,SAY
         LTR   6,6
         BNZ   RETURN8
         STIMER WAIT,BINTVL=TENMIN
*        NOT CANCELLED: FREE THE BLOCK, LEAVE NOTHING BEHIND
         MODESET KEY=ZERO,MODE=SUP
         XC    0(8,5),0(5)
         FREEMAIN RC,A=(5),LV=4096,SP=241
         LR    6,15
         MODESET KEY=NZERO,MODE=PROB
         MVC   ACT,=C'WEND'
         BAL   14,SAY
         B     RETURN0
*---------------------------------------------------------------------
FREE     LR    6,5
         N     6,=F'7'            DOUBLEWORD ALIGNED?
         BNZ   NOTCSA
         L     8,16               CVT
         L     8,X'230'(,8)       CVTGDA
         L     8,8(,8)            CSAPQEP
         L     9,X'18'(,8)        PQEREGN: CSA START
         L     10,X'14'(,8)       PQESIZE
         AR    10,9               CSA END
         CR    5,9
         BL    NOTCSA
         LA    11,4095(,5)        LAST BYTE OF THE BLOCK
         CR    11,10
         BNL   NOTCSA
         LA    6,8                RC 8 UNLESS THE MARK IS THERE
         MODESET KEY=ZERO,MODE=SUP
         CLC   0(8,5),MARK
         BNE   FREEBACK
         XC    0(8,5),0(5)
         FREEMAIN RC,A=(5),LV=4096,SP=241
         LR    6,15
         MVC   ACT,=C'FREE'
FREEBACK MODESET KEY=NZERO,MODE=PROB
         CLC   ACT,=C'FREE'
         BE    FREESAY
         MVC   ACT,=C'NOTM'
FREESAY  BAL   14,SAY
         LTR   6,6
         BNZ   RETURN8
         B     RETURN0
NOTCSA   MVC   ACT,=C'NOTC'
         LA    6,8
         BAL   14,SAY
         B     RETURN8
BADPARM  MVC   ACT,=C'BADP'
         SR    5,5
         LA    6,8
         BAL   14,SAY
*---------------------------------------------------------------------
RETURN8  LA    15,8
         B     RETURN
RETURN0  SR    15,15
RETURN   L     13,4(,13)
         RETURN (14,12),RC=(15)
*---------------------------------------------------------------------
* SAY: WTO 'EXP4 HELPER ACT=.... CSA=(R5) RC=(R6)'
SAY      ST    14,SAYR14
         LR    0,5
         LA    1,CSA
         BAL   14,TOHEX
         LR    0,6
         LA    1,RC
         BAL   14,TOHEX
         WTO   MF=(E,MSG)
         L     14,SAYR14
         BR    14
* TOHEX: R0 AS 8 HEX DIGITS AT 0(R1)
TOHEX    ST    0,HXWORK
         UNPK  HXOUT(9),HXWORK(5)
         TR    HXOUT(8),HXTAB-240
         MVC   0(8,1),HXOUT
         BR    14
* FROMHEX: HEXIN (6 CHARACTERS 0-9, A-F) TO R5; R15 0 OK, 4 BAD
FROMHEX  SR    5,5
         LA    6,HEXIN
         LA    7,6
FHLOOP   SR    8,8
         IC    8,0(,6)
         CLI   0(6),C'0'
         BL    FHALPHA
         CLI   0(6),C'9'
         BH    FHBAD
         S     8,=F'240'          C'0' IS X'F0'
         B     FHADD
FHALPHA  CLI   0(6),C'A'
         BL    FHBAD
         CLI   0(6),C'F'
         BH    FHBAD
         S     8,=F'183'          C'A' IS X'C1', 193 - 10
FHADD    SLL   5,4
         OR    5,8
         LA    6,1(,6)
         BCT   7,FHLOOP
         SR    15,15
         BR    14
FHBAD    LA    15,4
         BR    14
*---------------------------------------------------------------------
SAVE     DS    18F
SAYR14   DS    F
TENMIN   DC    F'60000'           10 MINUTES IN 0.01 S
MARK     DC    C'OSEX4H01'
HEXIN    DS    CL6
HXWORK   DS    F
         DS    X                  5TH BYTE FOR THE UNPK SOURCE
HXOUT    DS    CL9
HXTAB    DC    C'0123456789ABCDEF'
MSG      WTO   'EXP4 HELPER ACT=XXXX CSA=XXXXXXXX RC=XXXXXXXX',        X
               ROUTCDE=(2,11),MF=L
MSGEND   EQU   *
         ORG   MSG+4+16           TEXT 'EXP4 HELPER ACT=' IS 16 BYTES
ACT      DS    CL4
         ORG   MSG+4+25           ' CSA=' AFTER ACT
CSA      DS    CL8
         ORG   MSG+4+37           ' RC=' AFTER CSA
RC       DS    CL8
         ORG   MSGEND
         LTORG
         END   OSEX4H
/*
//LKED     EXEC PGM=IEWL,PARM='LIST,MAP',COND=(4,LT,ASM)
//SYSLIN   DD  DSN=&&OBJ,DISP=(OLD,DELETE)
//         DD  *
 SETCODE AC(1)
 NAME OSEX4H(R)
/*
//SYSLMOD  DD  DSN=SYS2.LINKLIB,DISP=SHR
//SYSUT1   DD  UNIT=SYSDA,SPACE=(CYL,(1,1))
//SYSPRINT DD  SYSOUT=*
//
