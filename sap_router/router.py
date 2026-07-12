"""
router.py
---------
Self-contained SAP incident group router.
Uses sentence-transformers (all-MiniLM-L6-v2, ~90 MB) for semantic similarity
against a labelled example bank — no Ollama, no LLM server required.

On first run the model is downloaded once and cached in ~/.cache/huggingface.
Subsequent runs are fully offline.
"""

from __future__ import annotations
import os
import re
from pathlib import Path
from typing import Optional

# Suppress noisy HuggingFace warnings on Windows
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

# ---------------------------------------------------------------------------
# Known groups (ordered by frequency in incident history)
# ---------------------------------------------------------------------------
KNOWN_GROUPS: list[str] = [
    "APPS-SAP-SUPPORT-SD",
    "APPS-SAP-SUPPORT-TECH",
    "APPS-SAP-SUPPORT-FI",
    "APPS-SAP-SUPPORT-WM,IM",
    "APPS-SAP-SUPPORT-VIM",
    "APPS-SAP-SUPPORT-ARIBA",
    "APPS-SAP-SUPPORT-EDI",
    "APPS-SAP-SUPPORT-AUTHORIZATION",
    "APPS-SAP-SUPPORT-PUR",
    "APPS-SAP-SUPPORT-PP,PI",
    "APPS-SAP-SUPPORT-QM",
    "APPS-SAP-SUPPORT-MDM",
    "APPS-SAP-SUPPORT-PM",
    "APPS-SAP-SUPPORT-CMO",
    "APPS-SAP-SUPPORT-BM",
    "APPS-SAP-SUPPORT-CO",
    "APPS-SAP-SUPPORT-PI",
    "APPS-SAP-SUPPORT-ABAP",
    "APPS-SAP-SUPPORT-CA",
    "APPS-SAP-SUPPORT-PP",
    "APPS-SAP-SUPPORT-PL",
]

# ---------------------------------------------------------------------------
# Routing rules: keyword → group  (used in Step 1 & 2)
# ---------------------------------------------------------------------------
TCODES: dict[str, str] = {
    # SD
    "VA01": "SD", "VA02": "SD", "VA03": "SD", "VF01": "SD", "VF02": "SD",
    "VL01N": "SD", "VL02N": "SD", "VL32N": "SD", "Z3PL": "SD",
    "ZSD_3PL_INV": "SD", "ZSD_CTMS": "SD",
    # FI
    "F110": "FI", "FEBAN": "FI", "FB60": "FI", "FB65": "FI", "FBL1N": "FI",
    "FBL3N": "FI", "FBL5N": "FI", "ZFI_": "FI", "F-": "FI",
    # MM / PUR
    "ME21N": "PUR", "ME22N": "PUR", "ME23N": "PUR", "ME51N": "PUR",
    "ZMM_REQ_EMAIL": "PUR", "ZMM_ETS": "CO", "ZMM_EVENT": "PUR",
    # MM / MDM
    "MM01": "MDM", "MM02": "MDM", "MM17": "MDM", "XK01": "MDM",
    "XK02": "MDM", "XK03": "MDM", "MK01": "MDM", "MK02": "MDM",
    # WM
    "LT01": "WM,IM", "LT0A": "WM,IM", "LT10": "WM,IM", "LT11": "WM,IM",
    "LT1A": "WM,IM", "LU01": "WM,IM", "LU04": "WM,IM",
    "MIGO": "WM,IM", "MB01": "WM,IM", "MB31": "WM,IM",
    "HUMO": "WM,IM", "HU02": "WM,IM", "VLPOD": "WM,IM",
    "VL31N": "WM,IM",   # Create Inbound Delivery → WM replenishment
    # PM
    "IE01": "PM", "IE02": "PM", "IE03": "PM",
    "IW31": "PM", "IW32": "PM", "IW33": "PM",
    # PP
    "CO01": "PP,PI", "CO02": "PP,PI", "CO11N": "PP,PI", "COR6N": "PP,PI",
    # QM
    "QA01": "QM", "QA11": "QM", "QE01": "QM", "QM01": "QM",
    # CO
    "CJ01": "CO", "CJ02": "CO", "CJ20N": "CO", "KS01": "CO",
    "ZMM_ETS_COCKPIT": "CO",
    # SM / BASIS
    "SM37": "TECH", "ST22": "TECH", "SM21": "TECH", "AL11": "TECH",
    # VIM
    "/OPT/VIM": "VIM",
    # Ariba / Guided Buying
    "ZMM_POCLOSE": "ARIBA",
}

KEYWORD_MAP: dict[str, str] = {
    # AUTHORIZATION
    "access": "AUTHORIZATION", "role": "AUTHORIZATION", "authorization": "AUTHORIZATION",
    "permission": "AUTHORIZATION", "login": "AUTHORIZATION", "logon": "AUTHORIZATION",
    "t-code access": "AUTHORIZATION", "transaction access": "AUTHORIZATION",
    "emergency role": "AUTHORIZATION", "activity '06'": "AUTHORIZATION",
    "firefighter": "AUTHORIZATION", "grc": "AUTHORIZATION",
    # TECH
    "dump": "TECH", "short dump": "TECH", "st22": "TECH", "sm37": "TECH",
    "basis": "TECH", "kernel": "TECH", "certificate": "TECH",
    "idoc edit": "TECH", "idoc segment": "TECH", "reprocess idoc": "TECH",
    "blank file": "TECH", "al11": "TECH", "printer": "TECH",
    "middleware": "TECH", "stuck queue": "PI", "pi2": "PI",
    # FI
    "gl account": "FI", "general ledger": "FI", "payment run": "FI",
    "f110": "FI", "feban": "FI", "tax code": "FI", "reconciliation": "FI",
    "journal entry": "FI", "clearing": "FI", "mt940": "FI",
    # WM
    "warehouse": "WM,IM", "goods receipt": "WM,IM", "goods issue": "WM,IM",
    "pgr": "WM,IM", "transfer order": "WM,IM", "lt10": "WM,IM",
    "storage location": "WM,IM", "inventory": "WM,IM",
    # VIM
    "vendor invoice": "VIM", "vim": "VIM", "ocr": "VIM",
    "invoice scanning": "VIM", "dp ": "VIM", "trainable field": "VIM",
    "myinbox": "VIM", "e-payment": "VIM", "epayment": "VIM",
    "decimal issue": "VIM", "incorrect amount": "VIM", "amount posting": "VIM",
    "bcc": "VIM", "invoice amount": "VIM", "/opt/vim": "VIM",
    "wrong amount": "VIM", "decimal shift": "VIM",
    # ARIBA
    "guided buying": "ARIBA", "ariba": "ARIBA", "cig": "ARIBA",
    "catalog syndication": "ARIBA", "slp": "ARIBA", "ariba slp": "ARIBA",
    # EDI
    "edi": "EDI", "as2": "EDI", "ftp": "EDI", "pay run": "EDI",
    "translation failure": "EDI", "edpar": "EDI",
    # PUR
    "purchase order": "PUR", "srm": "PUR", "procurement": "PUR",
    "zmm_req_email": "PUR", "event repository": "PUR",
    # SD
    "sales order": "SD", "delivery": "SD", "billing": "SD",
    "pricing procedure": "SD", "incoterm": "SD",
    "condition": "SD",
    "3pl outbound": "SD", "outbound 3pl": "SD",
    # WM — 3PL in replenishment/inbound context
    "3pl replenishment": "WM,IM", "3pl inbound": "WM,IM",
    "replsmnt to 3pl": "WM,IM", "replenishment to 3pl": "WM,IM",
    "ibd to 3pl": "WM,IM", "inbound delivery 3pl": "WM,IM",
    # PP/PI
    "production order": "PP,PI", "process order": "PP,PI",
    "xfp": "PP,PI", "mes": "PP,PI", "goods issue production": "PP,PI",
    # PM
    "equipment": "PM", "plant maintenance": "PM", "work order": "PM",
    "instrument": "PM", "iw32": "PM", "ie03": "PM",
    # QM
    "inspection lot": "QM", "quality": "QM", "batch inspection": "QM",
    "qm idoc": "QM", "specification": "QM",
    # MDM
    "material master": "MDM", "vendor master": "MDM", "mm17": "MDM",
    "ampl": "MDM", "mpn": "MDM", "lsmw": "MDM", "ympn": "MDM",
    "unflag": "MDM", "deletion indicator": "MDM",
    # CMO
    "cmo": "CMO", "aesica": "CMO", "recipharm": "CMO", "monheim": "CMO",
    "flori": "CMO",
    # BM
    "batch creation": "BM", "batch management": "BM", "batch classification": "BM",
    # CO
    "wbs": "CO", "cost center": "CO", "eppm": "CO", "controlling": "CO",
    "budget": "CO",
    # PI
    "stuck queue": "PI", "integration engine": "PI", "sap pi": "PI",
    "sap po": "PI",
    # ABAP
    "abap": "ABAP", "badi": "ABAP", "user exit": "ABAP",
    "fiori app": "ABAP", "cts": "ABAP", "transport": "ABAP",
    # CA
    "iddb": "CA", "myaccess": "CA",
    # PP
    "mrp": "PP", "production planning": "PP",
    # PL
    "omp": "PL", "procurement key": "PL",
}


# ---------------------------------------------------------------------------
# Labelled example bank  (used for semantic similarity fallback)
# ---------------------------------------------------------------------------
EXAMPLES: list[tuple[str, str]] = [
    # AUTHORIZATION
    ("User cannot log in to SAP GUI — double-clicking gives an error.", "AUTHORIZATION"),
    ("Need to grant access to transaction MD15 for a user.", "AUTHORIZATION"),
    ("Emergency role needed to run MM17 and unflag YMPN materials. Activity 06 missing.", "AUTHORIZATION"),
    ("External user from KPMG needs access to SAP PE1 via Citrix.", "AUTHORIZATION"),
    ("GRC failure — user cannot get approval for transaction.", "AUTHORIZATION"),
    # TECH
    ("Please update IDoc segment 000006 field BATCH from 33401 to 333401.", "TECH"),
    ("Basis team import certificates in DT1 and AT1 as CC request response is failing.", "TECH"),
    ("SM37 job ZPE1_PM failed — please investigate.", "TECH"),
    ("ST22 runtime error TSV_TNEW_PAGE_ALLOC_FAILED on server sape1013.", "TECH"),
    ("Delete blank files in AL11 and reprocess IDOCs from status 64 to 53.", "TECH"),
    ("Printer output device not defined — update default printer for labelling.", "TECH"),
    # FI
    ("F110 payment run: 279 documents not cleared automatically.", "FI"),
    ("GL account 4200000900 cannot insert tax code to record an invoice.", "FI"),
    ("Data reload needed for GL 1500099001 entity 1660 as on 31.12.2021.", "FI"),
    ("FEBAN: range 2* not taken into account.", "FI"),
    ("ZFI_MT940_UPLOAD_CHINA job failed — please investigate.", "FI"),
    # WM,IM
    ("LT10: colleague cannot select material — missing tick box.", "WM,IM"),
    ("IDOC 74390615 is green but PGR not applied on SAP, error 51.", "WM,IM"),
    ("Manufacturer designation on Packing List needs update for CN affiliate.", "WM,IM"),
    ("L3804 error: No stocks from HU storage locations can be managed on SU. Stock stored in wrong storage location after transfer order.", "WM,IM"),
    ("Material stored in HU managed storage location 1300 but bin type 250 is non-HU managed. Stock movement not allowed.", "WM,IM"),
    ("Handling unit mismatch — stock ended up in wrong bin type after TO. Need to move to correct storage location.", "WM,IM"),
    ("Storage unit cannot be managed in HU storage location. Wrong sloc after transfer order.", "WM,IM"),
    ("Stock in wrong storage location after goods movement. HU managed vs non-HU managed bin conflict.", "WM,IM"),
    ("Output determination for Z002 JP replenishment to 3PL via VL31N/VL32N — access sequence Y003 should be replaced with Y951 for inbound deliveries to 3PL warehouses.", "WM,IM"),
    ("Access sequence for output type on inbound delivery replenishment to 3PL needs to be changed. Condition tables 009 021 950 951 without requirement.", "WM,IM"),
    ("VL31N VL32N inbound delivery output not determined as expected for Japan 3PL replenishment. Rename access sequence Y951 to EDI to 3PL without requirement.", "WM,IM"),
    ("Replenishment inbound delivery output configuration change — switch access sequence for warehouse 3PL output type.", "WM,IM"),
    # VIM
    ("DP 1793002 exception: invoice unit price differs from PO price.", "VIM"),
    ("Mark invoice date as trainable field in VIM.", "VIM"),
    ("Add JPY currency in OCR for Western EU region.", "VIM"),
    ("ePayment 1000000539 does not show the approve button.", "VIM"),
    ("Decimal issue in Korea entity 3410 — invoices from BCC move to VIM with 2 additional zeros. Risk of incorrect amount posting.", "VIM"),
    ("Invoice amount in VIM has incorrect decimal — 2 extra zeros added when moving from BCC to VIM.", "VIM"),
    ("VIM invoice posting incorrect amount due to decimal multiplier issue for Korean entity.", "VIM"),
    ("Transaction VIM: wrong invoice amount, decimal shift causing incorrect payment posting.", "VIM"),
    # ARIBA
    ("Guided Buying catalog syndication: service master not loaded.", "ARIBA"),
    ("GR-based invoice verification error when submitting change request in Guided Buying.", "ARIBA"),
    ("Ariba SLP sync changed vendor from NON-PO to PO vendor incorrectly.", "ARIBA"),
    ("PR stuck in approval, failed to generate POs — CIG-PLT-00671 error.", "ARIBA"),
    # EDI
    ("EDI AS2 translation failure for Brazil Luft partner.", "EDI"),
    ("BOA 820 payment EDI translation failure for UCB US partner.", "EDI"),
    ("Pay run FW012 failed: missing state code for payee.", "EDI"),
    ("EDPAR update needed with new ship-to for Spain.", "EDI"),
    # PUR
    ("Unable to find purchase orders in PE1 — Display PO menu missing.", "PUR"),
    ("Events approved in ORBIT but SAP table ZMM_EVENT_ACTVTY shows reconciliation.", "PUR"),
    ("ZMM_REQ_EMAIL not cleaned automatically — duplicate IDs causing issues.", "PUR"),
    # SD
    ("Sales order 2424312: item 20 CIA04567 quantities not confirmed despite stock.", "SD"),
    ("Condition YG09 missing in pricing procedure A V Z00032.", "SD"),
    ("Billing document picking wrong WBS — accounting document not generated.", "SD"),
    ("ZSD_3PL_INV stock comparison report showing discrepancy for plant ES01.", "SD"),
    ("3PL interface: item 000180 only 0 EA available for material CIA00397.", "SD"),
    # PP,PI
    ("Production order 92147883 HU and Sub-HU sent to AE1 for stock adjustment from XFP.", "PP,PI"),
    ("OF 92204085 present in SAP but not delivered to XFP console.", "PP,PI"),
    ("ZQA_ACTIVITY_UCB IDOC remains in status 51 due to missing quantity in BATMAS xml.", "PP,PI"),
    ("Inbound IDocs from Optimu to SAP are failing every month. Thousands of IDoc records not processed, causing delays in production.", "PP,PI"),
    ("Optimu to SAP IDoc interface recurring failures — work orders not created in SAP from MES system.", "PP,PI"),
    ("IDocs from Optimu MES failing in SAP — inbound IDoc processing errors impacting production transactions.", "PP,PI"),
    ("Recurring monthly IDoc failures from manufacturing execution system Optimu to SAP PE1.", "PP,PI"),
    # PM
    ("IW32: output device not defined when printing from PE1.", "PM"),
    ("Instruments 10008918/10008945 automatic date update not happening in Valid Until Date.", "PM"),
    ("Personnel number does not exist — cannot encode partner 63333 in YL instrumentation.", "PM"),
    # QM
    ("QM IDoc ZPCC 74219796 segment 1 missing field QPLOS.", "QM"),
    ("Global Specification version not updated in outbound IDOC ZQMILREQREP_01.", "QM"),
    ("Cancel reception on IBD 180716169 — vendor batch incorrectly entered as UCB batch.", "QM"),
    # MDM
    ("MARA-TEMPB temperature indicator Y3 description must be updated for FDA inspection.", "MDM"),
    ("Change status for code DEV01231 — sales status not changed before Y8 to Y1.", "MDM"),
    ("Special procurement key I3 does not exist for plant RO01.", "MDM"),
    # CMO
    ("CMO Aesica: Z001 output missing, goods receipt not posted automatically.", "CMO"),
    ("MBGMCR IDoc in error for PO 4500637892: batch mismatch in purchase order.", "CMO"),
    # BM
    ("Rounding value issue on leap year for BE02 packaging B4A urgent shipment.", "BM"),
    ("Batch creation not possible for material 2059810 during reception.", "BM"),
    # CO
    ("WBS budget blocked — cannot add budget to new WBS element, EPPM cockpit error.", "CO"),
    ("EPPM Cockpit maintenance error 14: no entry found in table ZCO for CC BE02242001.", "CO"),
    # PI
    ("Stuck queue entry found in PI2 system — please investigate and fix.", "PI"),
    ("Two stuck queue entries in PI2 — details attached.", "PI"),
    # ABAP
    ("Fiori P2C app: PM list empty, Gantt Chart Display All Projects broken.", "ABAP"),
    ("CTS transport: No CTS projects found in the backend system.", "ABAP"),
    # CA
    ("MyAccess data for user U013062 not in sync with SAP IDDB database.", "CA"),
    ("Change status from 51 to 68 for IDocs 77533473 & 76976570.", "CA"),
    # PP
    ("MRP run: storage location missing in PR for CIA30222.", "PP"),
    ("Process order type Y003 not transferred to OMP despite multiple downloads.", "PL"),
    # PL
    ("OMP: process order 92180583 not transferred despite multiple downloads.", "PL"),

    # --- Auto-enriched from Excel labelled data ---
    ("P2C cockpit on SAP Fiori I have 2 problems in P2C app on Fiori: 1. The list of PM is empty, I cannot select a PM for a new projects 2. The function Display All Projects ( in Ghantt Chart) does not function anymore - the ", "ABAP"),
    ("CRQ management cockpit No Approvers could be determined. Please check your Authorization or contact CRQ Cockpit Admin When I click on the button send for approval for an Impact assessment, I received the following error:", "ABAP"),
    ("T>No CTS projects found in the backend system. D>I am getting some error in CRQ Cockpit while requesting for a new UDD Version. Here is the error details:- No CTS projects found in the backend system.CRQ-CRQ000010010414", "ABAP"),
    ("PT1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : ST22 Details : Date and Time : 20.03.2025 14:39:13 Runtime Error : ASSERTION_FAILED Users : E614981 Cancelled ", "ABAP"),
    ("T: Missing action tab inside the CRQ cockpit for the CRQ0000100440316. D: I unable to find a \"Actions\" tab in CRQ cockpit Can you help me to craate a ticket to fix this issue?", "ABAP"),
    ("Hello, i didn't receive notification when i received invoices on my SAP inbox. could you activate the notification in order to receive an email when a invoice must be approved ? thank you ;-)", "ABAP"),
    ("Within the project roadmaps, the project end dates of the in progress CA projects are not corresponding to what's maintained in the projects itself. Can you please check and resolve this issue? Thank you! (see document a", "ABAP"),
    ("Several vendors I have been using are currently unavailable. （I cannot find them） Ⅰneed them for payment processing, so please confirm their status. Koike Kaori： 1139882 Tashima Mizuho： 1133720 Mineji Ikuko： 1134723", "ABAP"),
    ("Test System Guided Buying - Please can you disable the parameters for sending notifications to users in Test ID Application.Base.EmailApprovalEnabled Name Enable email approval https://help.sap.com/viewer/009918e7fb2a435", "ARIBA"),
    ("SR#002075129500000988962022: Error Message - User is already processing Purchase order Error Message = User U060628 already processing Purchase order 4300038423 Please can you check what is the ERP push error the user is", "ARIBA"),
    ("Guided Buying With GR-based invoice verification please enter GR and IR indicators Hello team, Could you please investigate why we have this error With GR-based invoice verification please enter GR and IR indicators when", "ARIBA"),
    ("Guided Buying GR not reflected in Guided Buying Hello team, We are unable to understand whu the GR done on the PO 4300026794 was not sent in Guided Buying and was not reflected there, even thoough there is a succesfull o", "ARIBA"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : ST22 Details : Date and Time : 16.02.2022 15:59:17 ABAP Program : SAPLFC03 Related to : Runtime Error: DYNPRO_", "ARIBA"),
    ("Guided Buying Delivery address not transmitted correctly in SAP Hello team, Could you please check why the delivery address of the PO 4300038796 is not the same with what the user entered in Guided Buying on PR34662 ? Th", "ARIBA"),
    ("GL account 1500006000 unavailable to use Since the GL is a Balance sheet account and a cost element cannot be assigned. we have a rule 3. GL account has an associated cost element in the CSKA table Since we cannot remove", "ARIBA"),
    ("Not able to change the requisitioner Please can you check why we cannot change the requisitioner in the Guided Buying POs? The requisitioner is present in both the tables ZMM_REQ_EMAIL ZMM_EMP_Vendor Example - PR20213 an", "ARIBA"),
    ("T - Issue to get access to SAP AE2 Request raised and completed but with an error REQ000003168033 D - I have raised a request to get access to SAP AE2 Request is completed but i have still no access to AE2 During request", "AUTHORIZATION"),
    ("Dear Team, I cannot log in to PE1 in SAP GUI as when I double click it, I get the attached error message. I have SAP since last Friday and I only attempted to log in today and it didn't work. I also checked and saplogon.", "AUTHORIZATION"),
    ("MIGO_GI Dear , Marco can not perform a movement type 222 (see attachment). Please provide which role can allow it or fix this technical issue. Thanks in advance", "AUTHORIZATION"),
    ("During SAP Monthly periodic review -september 2021 - Reminder mail sent to manager and VIPs ,wrongly addressed receivers who are VIPs . Attached hereby mail.Please investigate root causes and ensure this not to happen ag", "AUTHORIZATION"),
    ("https://sapfiori.ucb.com/sap/bc/ui2/flp#vendorContacts-manage Dear Team, I need to have access to Vendor Contact Creation from Ariba : https://s1.ariba.com/gb/?realm=UCB-1&locale=en Could you please help me to got access", "AUTHORIZATION"),
    ("NA Dear Team, Please provide the SAP access roles for the attached list of users. Regards, Aditya Dear Team, Please provide the SAP access roles for the attached list of users. Regards, Aditya", "AUTHORIZATION"),
    ("I am unable to set my ID as requisitioner while creating PO in AE1-500. Attached is error received. But it works fine for me in DE1-510. Please provide me necessary access or suggest what roles to be requested.", "AUTHORIZATION"),
    ("1. This is related to Incident INC000002561515 where fire fighter access was raised and approved to do the manual activity in the Transaction MRBR in System PE1 500. We were not able to proceed with the activity as we ca", "AUTHORIZATION"),
    ("COR1 Issue 1) All Finished Goods: Receive error of Derivation incorrect when we create Process Order in COR1, starting from Mar 2022 Issue 2) Visual Inspection Process: No derivation is set since before. Would like to se", "BM"),
    ("77952356 51 BATMAS Internal error in: CIA21540 2A87RD3 MCH1 023 Y_UCBBATCH 77866721 51 BATMAS Internal error in: CIA21539 2B77RC2 MCH1 023 Y_UCBBATCH 77952359 51 BATMAS Internal error in: CIA21540 2C84RD1 MCH1 023 Y_UCBB", "BM"),
    ("MIGO_GI Invalid batch according to selection criteria in batch determination Consumption in MIGO_GI of the material CIA60703 batch - 312128 is impossible; there is an error message Invalid batch according to selection cr", "BM"),
    ("ZBM_COO_COCKPIT Delivery block Y3 COO Check appears to have been activated for CTS products, and needs to be turned off. The transaction calculates the COO Flags, as with commercial, and SKUs/batches with missing info wo", "BM"),
    ("QA33 Inspection lot 40000185747 not synchronised with LIMS System status CRTD CHCR No link to the LIMS : Inspection plan data > Insp. Specifications > Task list/Spec : error message No inspection plan could be found Insp", "BM"),
    ("QA33 Inspection lot 40000185747 not synchronised with LIMS System status CRTD CHCR No link to the LIMS : Inspection plan data > Insp. Specifications > Task list/Spec : error message No inspection plan could be found Insp", "BM"),
    ("ZBM_COO_COKPIT - Batch Cockpit Report for COO No error message Hello, I have a problem with a SKU in SAP: DEV20091 - BIMEKIZUMAB 160MG/ML 1ML PFS P5 VIN. It is confirmed that there is stock on this product, but I would n", "BM"),
    ("ZBM_COO_COKPIT - Batch Cockpit Report for COO No error message Hello, I have a problem with a SKU in SAP: DEV20091 - BIMEKIZUMAB 160MG/ML 1ML PFS P5 VIN. It is confirmed that there is stock on this product, but I would n", "BM"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : ST22 Details : Date and Time : 14.02.2022 08:40:58 Server : sape1013_PE1_01 Runtime Error : CALL_FUNCTION_OPEN", "CA"),
    ("Dear SAP security Team, I am not able to create or assign TR for an ATTP CRQ in the CRQ management cockpit. I am getting the attached error. The Transports I am adding are in the DT1 SAP system. Please also find the SU53", "CA"),
    ("We observed that My Access data for below users is not in sync with SAP IDDB Database. 1. U013062 : Annick Peeters : Please help us with the information about data maintained in IDDB data base for user and last updated d", "CA"),
    ("None of the RFC connections for to EDI/GIS are working after the OS migration. I have attached a screenshot of an example of one of the RFC connections.", "CA"),
    ("Dear Basis Team, Please, change status from 51 to 68, for below 2 Idocs: 77533473 & 76976570 .", "CA"),
    ("In IA UAT section Radio Buttons getting refreshed after pressing the Save button.", "CA"),
    ("IA Download issue in section 2.1", "CA"),
    ("le msie de jour des donnée dasn mon rapport ne c'est pas faite ce matin", "CA"),
    ("Flori Application: Following eASNElectronicLabelPost_0000000020496432_4500630347.xml is not integrated in SAP ECC while concerned file is well in the repository \\\\BATCHSAPSRZ\\sapbatchsrlzprd\\TIBCO\\xml-test\\archive. Pleas", "CMO"),
    ("for SAP PI Flori Application: Dear Colleague, Following ASN are not integrated in SAP ECC eASNElectronicLabelPost_4500627977_20220329150602.xml 30 Mar 2022 03:02:45 30 Mar 2022 03:02:45 8.0 kB SUCCESS eASNElectronicLabel", "CMO"),
    ("VL32N Goods issue from delivery not possible due to block Flori Application: The following list of Inbound Deliveries have not been posted automatically, as per Output Delivery Type Z001: 180619999 180620000 180620069 18", "CMO"),
    ("Flori Application: Dear Team, Please help to integrate below eASN in SAP: eASNElectronicLabelPost_4500622544_20220405140513.xml eASNElectronicLabelPost_4500627929_20220405140621.xml Thanks for your prompt help Kind regar", "CMO"),
    ("Invalid Batch Flori Application: Dear support team, I received the attached error message when helping a user manually post a consumption movement in SAP PE1. The batch however exists, has been previously used and also h", "CMO"),
    ("For CMO/WM Tech. expert Dear CMO support team, Could you please execute the program mentioned in the below documentation, to solve a multiple reservation issue witnessed on Material Code 58-5051-24 ? You will find in att", "CMO"),
    ("eASN integration Flori Application: Dear colleagues, For PO 4500629969, an eASN file has been posted in the TIBCO middleware (on 12.04.2022), but no Delivery has been created. I do not see any DESADV IDoc in error for th", "CMO"),
    ("Flori Application: Dear colleagues, We have an issue in SAP AE1 Acceptance environment. Yesterday, we received 5 eASN files from a partner CMO (Aesica Monheim), which were well received on our middleware (see attachment ", "CMO"),
    ("COR7 Distribution rule cannot be created automatically We do received the following error message after the upload when trying to make the conversion of a planned order into process order within OMP: “Distribution rule c", "CO"),
    ("KKAO There are values for cost element 4003000300 that are not assigned to any line ID I meet error log in do the WIP calculation and log as attachment would you please help to check the error log of order 92171386, than", "CO"),
    ("VFX3 0094323886 000000 Item 001 WBS element A/BE11.2018.0167.001 budget exceeded. Due to this error we are not able to release the Document. 0094323886 000000 Item 001 WBS element A/BE11.2018.0167.001 budget exceeded. Du", "CO"),
    ("PE1 SAP Monitoring alert. Could you investigate and find out the reason why this job failed? Issue description Transactions : SM37 Details : Date and Time: 01.07.2022 06:20:15 Server : sape1001r_PE1_00 Job Name : BE0223-", "CO"),
    ("CPTD/KKS1/COR2 There is cosing issue with process order ,Process order 92173495 is without Overheads&Variance key informaiton in Control area, how can I correct it as process order 92173539 There is cosing issue with pro", "CO"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : ST22 Details : Date and Time : 17.08.2022 06:13:47 Server : sape1001r_PE1_00 Runtime Error : CONVT_NO_NUMBER U", "CO"),
    ("Hello, I did the extract of the job log (see CPTD file) and I think the issue comes from this 2 lines. 01.09.2022 04:48:19 No control record for Business proc. CUCB/BE0263 in version 000 / 2022 activity planning/qty plan", "CO"),
    ("KO88 Error Message: There are value for cost element 4009000200 that are not assigned to any line ID There are value for cost element 4009000200 that are not assigned to any line ID This is the follow up of the incident ", "CO"),
    ("EDI Applications Issues SAP - EDPAR Add the following new customers to the EDPAR Table: External ID: 08002459000560 SAP Customer#: 20051116 External ID: 08002459000489 SAP Customer#: 20051117 External ID: 08002459000136 ", "EDI"),
    ("IDOC failure in SAP Hi Shawn/Malli – We had a failed Idoc which contained the wrong sku (CIA03631) associated with NDC 50474080517 (CIA04895). I was wondering if the Idoc or EDI data from SPS contained the wrong SKU or w", "EDI"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : SM58 Details : Date and Time : 04.10.2022 Functional Module : IDOC_INBOUND_ASYNCHRONOUS Target System : ZUCBRF", "EDI"),
    ("EDI Applications Issues Hi – I’d noticed in today’s (Sunday) Stock Comparison report that the 3PL stock counts (column) seem to be off or higher than in SAP which I assume the Inventory files from the nightly feed for th", "EDI"),
    ("EDI Applications Issues Good morning Malli! We have an issue with the report. There is no on hand inventory for us26 at the 3PL. Every SKU is zero. I believe there may be other issues but that is the very first thing tha", "EDI"),
    ("EDI transmission failure UCB has not received EDI 856 (WHSCON) from 3PL SPS Cardinal since 12:00AM US EST on 2 Feb. Please investigate with SPS Cardinal EDI to resolve this issue as soon as possible as it is impacting de", "EDI"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : SM58 Details : Date and Time : Functional Module : IDOC_INBOUND_ASYNCHRONOUS Target System : ZUCBRFC_GIS_SPAIN", "EDI"),
    ("EDI Translation Failure BOA Issue / Problem : EDI translation failure due to missing value in EDI 820 field \"RMR02\" Analysis /Root Cause : IDOC #95602896 with segment \"E2IDPU1\", field \"DOCNUMMR\" contains null value and m", "EDI"),
    ("E-Payment 1000000539 and 1000000168 does not shows the approve button and also the compliance reference number disappears. Please help to resolve the issue", "FI"),
    ("PE1 SAP Monitoring Could you investigate and find out the reason why this job failed? Issue description Transactions : SM37 Job Name : ZFI_MT940_UPLOAD_CHINA, ZFI_MT940_UPLOAD_CHINA_EXEC2 User : E611873", "FI"),
    ("SAP Extractor I will update variant VAT_3951_SK_M and let you know. By the way do you need re-execution for this variant? It’s a monthly job. I will update variant VAT_3951_SK_M and let you know. By the way do you need r", "FI"),
    ("MB5L MBLB MB52 MB58 We need to check, if it’s possible to have these extract automatically done by SAP in the same time? We had some issues in December between MB5L & MBLB. Prices have been changed between the 2 extracts", "FI"),
    ("ZFI_INV_DOCEXTRACT Adobe Acrobat could not open the SAP attachment It seems there's an issue with mass download of AP invoices with transaction ZFI_INV_DOCEXTRACT. The examples we’ve seen relate to interco invoices. It s", "FI"),
    ("F110 Please check why document 5100000100 in the company 4090 is not picked in the payment proposal and giving error 006 where the payment method is already defined. Please check why document 5100000100 in the company 40", "FI"),
    ("Hello, The issue is linked with the ePayment Request Fiori app. When downloading an attachment from Fiori (ePayment Request app or MyInbox) with non Latin characters in its name, the non Latin characters are replaced by ", "FI"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : ST22 Details : Date and Time : 15.02.2022 15:56:08 Server : sape1001r_PE1_00 Runtime Error : UNCAUGHT_EXCEPTIO", "FI"),
    ("PE1 SAP Monitoring alert. Could you investigate and find out the reason why this job failed? Issue description Transactions : SM37 Details : Date and Time: 01.03.2022 Server : sape1001r_PE1_00 Job Name : BE02_3PL_ESSERS_", "MDM"),
    ("ZMDM_SRZ_CONS_CHECK ATTP HYPERCARE Dear MDM team, as part of the ATTP Hypercare, can you please fix the transaction ZMDM_SRZ_CONS_CHECK to consider the new ATTP fields in ECC. Thank you. Geneviève", "MDM"),
    ("ZMDM_ATTP_MAT_UPDEU HYPERCARE ATTP: COMPLIANCE ISSUE Dear MDM team, There is an issue with the transaction ZMDM_ATTP_MAT_UPDEU with regards to the char. RR_EU_MAH_PROF. When the transaction is run for DE and non DE SKUs ", "MDM"),
    ("ZMDM_ATTP_MAT_UPDEU HYPERCARE ATTP: COMPLIANCE ISSUE Dear MDM team, There is an issue with the transaction ZMDM_ATTP_MAT_UPDEU with regards to the char. RR_EU_MAH_PROF. When the transaction is run for DE and non DE SKUs ", "MDM"),
    ("ZMDM_ATTP_MAT_UPDEU HYPERCARE ATTP: COMPLIANCE ISSUE Dear MDM team, There is an issue with the transaction ZMDM_ATTP_MAT_UPDEU with regards to the char. RR_EU_MAH_PROF. When the transaction is run for DE and non DE SKUs ", "MDM"),
    ("ZMDM_ATTP_MAT_UPD and ZMDM_ATTP_MAT_UPDEU AS PART OF ATTP HYPERCARE - MDM TEAM Dear team, we have a new bug from a conflict between the transaction ZMDM_ATTP_MAT_UPD and ZMDM_ATTP_MAT_UPDEU for shared packs where a NPC h", "MDM"),
    ("ZMM_MAT_UNSCHEDULE Flori Application: Dear team, When the transaction ZMM_MAT_UNSCHEDULE is run to postpone a scheduled change prepared with MM12, not all the scheduled changes for a specific material at a specific date ", "MDM"),
    ("ADQM variants run in automatic jobs Hello MDM team, there is an issue with the output of the automatic jobs that were created lately on the ADQM variants. Although the header of the file mentions the right quantity of re", "MDM"),
    ("Hi Team, I have found one stuck queue entry in PI2 system Could you investigate and fix the following issue. I have attached the details of the stuck queue.", "PI"),
    ("Hi Team, I have found one stuck queue entry in PI2 system Could you investigate and fix the following issue. I have attached the details of the stuck queue.", "PI"),
    ("Hi Team, I have found some stuck queue entries in PI2 system Could you investigate and fix the following issue. I have attached the details of the stuck queue.", "PI"),
    ("Hi Team, I have found one stuck queue entry in PI2 system Could you investigate and fix the following issue. I have attached the details of the stuck queue.", "PI"),
    ("Hi Team, I have found one stuck queue entry in PI2 system Could you investigate and fix the following issue. I have attached the details of the stuck queue.", "PI"),
    ("Hi Team, I have found one stuck queue entry in PI2 system Could you investigate and fix the following issue. I have attached the details of the stuck queue.", "PI"),
    ("Hi Team, I have found two stuck queue entries in PI2 system Could you investigate and fix the following issue. I have attached the details of the stuck queue.", "PI"),
    ("Hi Team, I have found two stuck queue entries in PI2 system Could you investigate and fix the following issue. I have attached the details of the stuck queue.", "PI"),
    ("COR3 The process order 92180583 has been created in SAP on Wednesday in SAP with Process order type Y003 and it has not been transferred to OMP with multiples download. The product codes does exist in OMP (table Product,", "PL"),
    ("MM02 The special procurement key I3 does not exist for plant RO01 Hello, For the SKU CIA05686, I have to enter I3 in the procurement key (Transaction MM02) but I3 is not allowed for the plant RO01. Could you please allow", "PL"),
    ("COR3 Order locked Debugging meeting took place on the 27.02.2023", "PL"),
    ("IW32 Output device is not defined Getting error message Output device is not defined when I want to print from SAP Pe1 Printer is working for other prints but not working from SAP", "PM"),
    ("Could you investigate and fix the following issue? Issue description Transactions : SM37 Details : Date and Time : 07.02.2022 15:15:05 Job Name : ZPE1_PM_GLO_H_UCB_I_IDOC_OPTIMU User : E614266", "PM"),
    ("When I use transaction ZPM_EQPT_UPL_CRE - Create or change equipment in mass in AE1, I have an ABAP error message ( see print screen in attachment). You will find also uploaded files. I don't understand what is wrong", "PM"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : SM58 Details : Date and Time : 28.02.2022 11:26:52 Functional Module : IDOC_INBOUND_ASYNCHRONOUS Target System", "PM"),
    ("Could you investigate and fix the following issue? Issue description Transactions : SM37 Details : Date and Time : 07.03.2022 16:30:40 Job Name : ZPE1_PM_GLO_H_UCB_I_IDOC_OPTIMU User : E614266", "PM"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : ST22 Details : Date and Time : 16.03.2022 18:21:15 Runtime Error : SAPSQL_DATA_LOSS User : U062922, E624708 Re", "PM"),
    ("Could you investigate and fix the following issue? Issue description Transactions : SM37 Details : Date and Time : 22.03.2022 16:45:23 Job Name : ZPE1_PM_GLO_H_UCB_I_IDOC_OPTIMU User : E614266", "PM"),
    ("Could you investigate and fix the following issue? Issue description Transactions : SM37 Details : Date and Time : 11.04.2022 17:45:00 Job Name : ZPE1_PM_GLO_H_UCB_I_IDOC_OPTIMU User : E614266", "PM"),
    ("Pe1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : ST22 Details : Date and Time : 18.03.2022 11:50:54 Server : sape10013_PE1_01 Runtime Error : CALL_FUNCTION_REM", "PP"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : SM13 Details : Date and Time : 11.04.2022 12:47:51 Transaction : C223 User : U026673 Functional Module : CM_FV", "PP"),
    ("Lot number not found in SAP to complete information while it exists in XFP. It needs to be created or found in SAP. Code CIA50199 lot number 347749 d’eaux-mères. We need it to make the consumption in SAP and release the ", "PP"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : SM58 Details : Date and Time : 20.12.2022 11:13:25 Functional Module : IDOC_INBOUND_ASYNCHRONOUS Target System", "PP"),
    ("Flori Application: Dear colleagues, I have received a question regarding the stor loc in a PR/PO after MRP Run. For the CIA30222 when the MRP is running the Stor loc is not anymore visible in the PR. In the past, when it", "PP"),
    ("Related to the PQ for Filling & Mirage project, a Process order 92147883 on which HU and Sub-HU have been created in XFP acceptance has been sent to SAP AE1 for stock adjustment; 1 stock HU equal to 1 and 20 Sub-HU with ", "PP,PI"),
    ("For the PQ of the Filling and Mirage project, we're wondering on what is the current process in production versus acceptance of the update of the manufacturing date in SAP after the production declaration in XFP? I do en", "PP,PI"),
    ("I would like released an ECO in transaction CC32 but when i sign with my password i have this error message -> Configuration Error (see attachment) other collegue are tried to sign to the ECO number 500000026316 but all ", "PP,PI"),
    ("CC32 NA I'm stuck in SAP with an ECO (500000026461). By mistake I completed the 2 IMP codes in the material tab instead of Mat. BOM tab, then I wanted to erase them but it does not want to erase the 2nd one and now it bl", "PP,PI"),
    ("COR2 IDOC type ZLOIPRO2 was not triggered for process order 92169071: No data sent to PA1. -->GR of this serialized product is not possible in SAP ECC. Could you generate this Idoc to populate PA1 system so GR of CIMZIA ", "PP,PI"),
    ("ZPP_CTS_COCKPIT Please provide the Input file in .CSV format Hi , I want to upload a kit list in the ZPP_CTS_COCKPIT transaction. This kit list has to be in csv format. I saved it in csv format however I still get the sa", "PP,PI"),
    ("COR2 IDOC type ZLOIPRO2 was not triggered for process order 92169185, 92169263 and 92169264: No data sent to PA1. -->GR of this serialized product is not possible in SAP ECC. Could you generate these Idocs to populate PA", "PP,PI"),
    ("COR2 IDOC type ZLOIPRO2 were not triggered for process orders 92169386 and 92169174: No data sent to PA1. -->GR of this serialized products is not possible in SAP ECC. Could you generate these Idoc's to populate PA1 syst", "PP,PI"),
    ("Hello, I am unable to find purchase orders in the PE1 SAP system. I have been granted access to PE1 but cannot find purchase orders and related invoice information. See above. I was advised by a colleague that I should b", "PUR"),
    ("We have several events that are fully approved in ORBIT system and the same status we see in event repository system but when we look in SAP table ZMM_EVENT_ACTVTY i see the status as in reconciliation. Can you please ch", "PUR"),
    ("ZMM_REQ_EMAIL the ZMM_REQ_EMAIL is not cleaned automatically There are users in the ZMM_REQ_EMAIL who are having a duplicate ID so maybe their old E ID or T IDs are still valid in the table which is making an issue for t", "PUR"),
    ("PE1 SAP Monitoring Could you investigate and find out the reason why this job failed? Issue description Transactions : SM37 Details : Job Name : ZPE1_MM_GLO_D_UCB_X_DOA_NIIT User : E629879", "PUR"),
    ("Related to Old issue INC000010002568 Error With GR-based invoice verification New Case for testing- PO4300036742 (PR52742) (now 52742-V2) but it failed and I received a error message Hello team, Could you please investig", "PUR"),
    ("BD87 SAP vs ARIBA PO available amount Dear Team, Could you please be so kind to investigate the reason the amount on each line of PO 4300043040 is not correctly transferred to ARIBA? For example PO line 1 in SAP is 1,440", "PUR"),
    ("MM02 Batch already exist Hello. We need to remove the tick batch management for code DIB00716 in Plant CH07. When saving, I get an error message that batch already exist and tick cannot be removed. What should I do to be", "PUR"),
    ("ZMM_ETS_COCKPIT_CHNG - EPPM Cockpit maintenance Load 120307 in SAP cockpit Dear team, We have a strange case in the cockpit. For the 160 hours that the resource ABDELLAH Zarrouk did in Feb., 61 hours got processed into S", "PUR"),
    ("QA11 INTERNAL ERROR : ROUTINE QSS_SET_ZEKKN_IN_IMSEG INTERNAL TABLE LT_MAT_DOC IS INCONSUSTENT When I tried to create a return to vendor document for code 2031888 / 236832 (10 unités) I faced the hereabove mentioned erro", "QM"),
    ("QA33 When I print CoA from SAP, it prints different items ( specifications) compared to previous. Until last weekend it was printing correctly, but this week it is printing differently.", "QM"),
    ("QA33 When I print CoA from SAP, it prints different items ( specifications) compared to previous. Until last weekend it was printing correctly, but this week it is printing differently.", "QM"),
    ("Could you investigate and fix the following issue? Issue description Transactions : ST22 Runtime Error : ITAB_ILLEGAL_SORT_ORDER User : U057227 Terminated program: ZCL_IM_QM_BM_BATCH_DETER======CP Application Component :", "QM"),
    ("ME21N Define QM procurement key (material CIA20158) Message no. QB114 I cannot perform an Intra Co STO for code CIA20158 from BE02 to BE10 I have the following message Define QM procurement key (material CIA20158) The re", "QM"),
    ("Please assign to QM domain System Expert Dear colleagues, The IDoc 0000000078756546 of ZPCC message type is in error with error message 'No operations were found for inspection lot 890000'. Could you please help me in tr", "QM"),
    ("PE1 SAP Monitoring alert. Could you investigate and find out the reason why these jobs got failed? Issue description Transactions : SM37 Details : Date and Time : 04.08.2022 12:50:04 Server : sape1013_PE1_01 Job Name : Z", "QM"),
    ("PE1 SAP Monitoring alert. Could you investigate and find out the reason why these jobs got failed? Issue description Transactions : SM37 Details : Date and Time : 17.08.2022 10:15:54 Server : sape1001r_PE1_00 Job Name : ", "QM"),
    ("Interface problem between SAP and E-Trans. Previously checked with Benjamin Roger (file UDD 339 Danzlink) on 01.02.2022. The value in CHF is not reported in ARTIK file.", "SD"),
    ("PE1 SAP Monitoring alert. Could you investigate and find out the reason why these jobs got failed? Issue description Transactions : SM37 Details : Date and Time : 05.02.2022 Server : sape1013_PE1_01 Job Name :RVKRED77, R", "SD"),
    ("PE1 SAP Monitoring Could you investigate and find out the reason why this job failed? Issue description Transactions : SM37 Details : Job Name : ZSD_CTMS_ADDR_SCREENING User : E629885", "SD"),
    ("PE1 SAP Monitoring Could you investigate and find out the reason why this job failed? Issue description Transactions : SM37 Details : Date and Time : 07.02.2022 10:30:32 Job Name : ZPE1_SD _CHN_D_TIB_O_KEYUAN User : E611", "SD"),
    ("Z3PL_PRC - 3PL interface – process Item 000180: Only 0 EA from material CIA00397 are available DL 83322305 can not be processed. The error that shows the system is :Item 000180: Only 0 EA from material CIA00397 are avail", "SD"),
    ("Z3PL_PRC - 3PL interface – process Item 000180: Only 0 EA from material CIA00397 are available DL 83322305 can not be processed. The error that shows the system is :Item 000180: Only 0 EA from material CIA00397 are avail", "SD"),
    ("I have an issue with: Other Details: When launching smartclient for Easy Import Control, the application screen never comes up. User can see the smartclient.exe in the Task Manager, but it does not launch the login scree", "SD"),
    ("Hello Team. please check the interface between China OMS system and SAP PE1. and we found the following POs have been approved in OMS and normally it should be into SAP, but local team don't found them in SAP. please che", "SD"),
    ("SES Approval Dustin cannot access SES to approve for various reasons (other person in SES, or blocked) - see attached Dustin cannot access SES to approve for various reasons (other person in SES, or blocked) - see attach", "TECH"),
    ("Hello, I need access in the network drive of TIBCO. Please provide me access to the TIBCO folders same as MAINAK (E631043).This is regarding a investigation of pending issue TAS000000797796.", "TECH"),
    ("Hello, I need access in the network drive of TIBCO. Please provide me access to the TIBCO folders same as MAINAK (E631043).This is regarding a investigation of pending issue TAS000000797796.", "TECH"),
    ("198343 - Error: CIG-PLT-00671 Lots of PR's are stuck in approval and failed to generate POs. https://connectsupport.ariba.com/sites#item-view&/198343 Error linked to Cloud connector", "TECH"),
    ("As part of the P1 security note. \"3123396-Request smuggling and request concatenation in SAP NetWeaver, SAP Content Server and SAP Web Dispatcher\", applications/servers connecting to any external network or via HTTP gate", "TECH"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : ST22 Details : Date and Time : 14.02.2022 13:29:18 Server : sape1013_PE1_01 Runtime Error : TSV_TNEW_PAGE_ALLO", "TECH"),
    ("Dear SAP HANA team, When the integration process tries to connect with user CPIC_TIBCO, an error is thrown, user is forced to change password: alter password required for user CPIC_TIBCO\" The jdbc URL is jdbc:sap:saphana", "TECH"),
    ("SMICM Due to the CIG issue on Friday some PR’s are stuck in Approved status. Now for the re-push it we need your help to get ICM Traces so Ariba can re-push it. To improve our analysis, could you please collect the ICM T", "TECH"),
    ("PE1 SAP Monitoring alert. Could you investigate and fix the following issue? Issue description Transactions : ST22 Details : Date and Time : 09.02.2022 07:35:57 Server : sape1013 Runtime Error : TSV_TNEW_PAGE_ALLOC_FAILE", "VIM"),
    ("T - SAP PE1 EAI badges issue D - I have an issue with: EAI Infrastructure Details: EAI - SAP-PE1/Serengenti (ISO149) Impossible to see if the badge went thru. Can you please help?", "VIM"),
    ("UWL User not able to login to UWL to approve invoices, please check the error. User not able to login to UWL to approve invoices, please check the error.", "VIM"),
    ("UWL Please check attached why user is not able to login to UWL to approve invoice and getting error Please check attached why user is not able to login to UWL to approve invoice and getting error", "VIM"),
    ("UWL Users getting error Page cannot be reached when they try to login UWL portal on the pending approval email notification. Looks like issue with link. Please hlep to get this resolved as this is global issue. Users get", "VIM"),
    ("Ariba exception Unable to match PO lines is triggered in VIM Dear team, Could you please investigate if there is a solution to have read automatically in VIM the Service Entry Sheet mentioned by the suppliers with Ariba ", "VIM"),
    ("VIM We are unable to find 2 Credit notes on FBL1N and when we checked we found that 2 Dosuments are created with same document umbr in same fiscal year. Credit notes which are not found on FBL1N DP # 1599347 and 1599348 ", "VIM"),
    ("500 Direct access to sap portal to validate pending invoice (after received mail notification BAtch Operations) gave an error http://sap-ep-pp2.dir.ucb-group.com/irj/portal/uwl Direct access to http://sap-ep-pp2.dir.ucb-", "VIM"),
    ("Hi Jaspreet, As discussed during our weekly call, please assign INC to our team. For reminder, in case of a missing quantity in the BATMAS xml received from the CMO (see attached), in SAP ECC the ZQA_ACTIVITY_UCB message", "WM,IM"),
    ("Dear Colleague i have an issue with the IDOC 0000000074390615 as you can see this one is passed in green but some action aren't proceed with message error 51 then the PGR aren't apply on SAP is it normal this one isn't o", "WM,IM"),
    ("HUPAST Update was canceled System ID.... PE1 Client....... 500 User..... U048108 Transaction.. HUPAST Update key... 6931427509F400D0E00620CD94D946DF Created...... 16.02.2022, 14:27:13 Completed.... 16.02.2022, 14:27:13 E", "WM,IM"),
    ("ME2O Essential transfer parameters are missing in record: 000001 Creation of a delivery is impossible due to error message (please see attached file).", "WM,IM"),
    ("Hello We have I-docs that were received from our CMO but are not being sent to our 3PL External Warehouse Galliker. This issue concerns only IBD from last Friday (send by CMO on 17.02.2022); the ones received today were ", "WM,IM"),
    ("PE1 SAP Monitoring alert. Could you investigate and find out the reason why this job failed? Issue description Transactions : SM37 Details : Date and Time: 28.02.2022 06:14:03 Job Name : RBDMANI2_DHE User : E210082", "WM,IM"),
    ("CORK/LS24 No error message When we make our CORK (batch closure in SAP) for a production of type Y016, the tertiary accessories are consumed in negative with as storage Bin the PRO number. The problem is that due to this", "WM,IM"),
    ("Hello, As you can see on the attachment we do not have any details on the packing list when issuing the packing list from SAP. Could you check as soon as possible what is the issue please ? We need to ship the goods tomo", "WM,IM"),
]


# ---------------------------------------------------------------------------
# Lazy-load sentence-transformer model
# ---------------------------------------------------------------------------
_model = None
_example_embeddings = None
_example_labels: list[str] = []


def _get_model():
    global _model, _example_embeddings, _example_labels
    if _model is not None:
        return _model

    try:
        from sentence_transformers import SentenceTransformer
        import numpy as np
    except ImportError:
        raise ImportError(
            "sentence-transformers not installed.\n"
            "Run:  pip install sentence-transformers"
        )

    print("Loading model (first run only — ~90 MB download)...")
    _model = SentenceTransformer("all-MiniLM-L6-v2")

    texts = [ex[0] for ex in EXAMPLES]
    _example_labels = [f"APPS-SAP-SUPPORT-{ex[1]}" for ex in EXAMPLES]
    _example_embeddings = _model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
    print("Model ready.")
    return _model


# ---------------------------------------------------------------------------
# Step 1: T-code / program scan
# ---------------------------------------------------------------------------

def step1_sap_context(text: str) -> dict:
    found_tcodes: list[str] = []
    found_programs: list[str] = []
    candidates: list[str] = []

    upper = text.upper()

    for tcode, group_suffix in TCODES.items():
        pattern = r'\b' + re.escape(tcode.upper()) + r'\b'
        if re.search(pattern, upper):
            found_tcodes.append(tcode)
            full = f"APPS-SAP-SUPPORT-{group_suffix}"
            if full not in candidates:
                candidates.append(full)

    # Z* custom programs
    for m in re.finditer(r'\b(Z[A-Z0-9_]{3,})\b', upper):
        prog = m.group(1)
        found_programs.append(prog)
        # Try to infer from prefix
        prefix_map = {
            "ZFI": "FI", "ZMM": "PUR", "ZSD": "SD", "ZPP": "PP,PI",
            "ZQM": "QM", "ZPM": "PM", "ZCA": "TECH", "ZCO": "CO",
            "ZWM": "WM,IM", "ZBM": "BM",
        }
        for prefix, suffix in prefix_map.items():
            if prog.startswith(prefix):
                full = f"APPS-SAP-SUPPORT-{suffix}"
                if full not in candidates:
                    candidates.append(full)
                break

    return {
        "transaction_codes": found_tcodes or ["None"],
        "program_names":     list(dict.fromkeys(found_programs)) or ["None"],
        "initial_candidates": candidates or ["None"],
    }


# ---------------------------------------------------------------------------
# Step 2: Keyword detection
# ---------------------------------------------------------------------------

def step2_keywords(text: str) -> dict:
    lower = text.lower()
    functional_kw: list[str] = []
    technical_kw:  list[str] = []
    signals:       list[str] = []
    kw_candidates: list[str] = []

    FUNCTIONAL = {
        "pricing", "posting", "gr", "ir", "goods receipt", "goods issue",
        "release strategy", "account determination", "workflow", "output",
        "vendor", "customer", "material", "batch", "delivery", "billing",
        "payment", "invoice", "purchase order", "sales order", "idoc",
        "approval", "access", "role", "authorization", "synchroni",
        "status", "unflag", "deletion", "migration", "slp",
    }
    TECHNICAL = {
        "dump", "short dump", "st22", "sm37", "performance", "timeout",
        "abap error", "enhancement", "badi", "user exit", "runtime error",
        "stuck queue", "certificate", "kernel", "basis", "middleware",
        "integration", "as2", "ftp", "sync", "job failed",
    }

    for kw in FUNCTIONAL:
        if kw in lower:
            functional_kw.append(kw)
    for kw in TECHNICAL:
        if kw in lower:
            technical_kw.append(kw)

    # Map keywords → groups
    for kw, suffix in KEYWORD_MAP.items():
        if kw.lower() in lower:
            full = f"APPS-SAP-SUPPORT-{suffix}"
            if full not in kw_candidates:
                kw_candidates.append(full)
            signals.append(f"'{kw}' → {full}")

    return {
        "functional_keywords": functional_kw or ["None"],
        "technical_keywords":  technical_kw  or ["None"],
        "signals":             signals[:8],   # top 8
        "kw_candidates":       kw_candidates,
    }


# ---------------------------------------------------------------------------
# Step 3: Semantic similarity
# ---------------------------------------------------------------------------

def step3_semantic(text: str, step1: dict, step2: dict) -> dict:
    import numpy as np

    model = _get_model()
    query_emb = model.encode([text], convert_to_numpy=True, show_progress_bar=False)[0]

    # Cosine similarity
    norms = np.linalg.norm(_example_embeddings, axis=1)
    query_norm = np.linalg.norm(query_emb)
    sims = (_example_embeddings @ query_emb) / (norms * query_norm + 1e-9)

    top_idx = int(np.argmax(sims))
    top_score = float(sims[top_idx])
    top_group = _example_labels[top_idx]
    top_example = EXAMPLES[top_idx][0]

    # Collect all candidate votes
    votes: dict[str, float] = {}

    # ── PRIMARY: TF-IDF classifier (weight 6× top, proportional for rest) ──
    clf_result = classify_fast(text)
    clf_group      = None
    clf_confidence = 0.0
    if clf_result.get("available"):
        clf_group      = clf_result["top_group"]
        clf_confidence = clf_result["confidence"]
        # Top classifier group gets full weight; all others get proportional weight
        for g, prob in clf_result["all_scores"].items():
            votes[g] = votes.get(g, 0) + prob * 6.0

    # ── SECONDARY: T-code lookup (weight 3) ──
    for g in step1["initial_candidates"]:
        if g != "None":
            votes[g] = votes.get(g, 0) + 3.0

    # ── TERTIARY: Keyword signals (weight 1 each) ──
    for g in step2["kw_candidates"]:
        votes[g] = votes.get(g, 0) + 1.0

    # ── QUATERNARY: Semantic similarity (weight = score * 2) ──
    votes[top_group] = votes.get(top_group, 0) + top_score * 2

    # Final winner
    if votes:
        final_group = max(votes, key=lambda g: votes[g])
    else:
        final_group = clf_group or top_group

    # Issue type classification
    lower = text.lower()
    if any(w in lower for w in ["access", "role", "login", "authorization", "permission", "activity '06'", "emergency role"]):
        issue_type = "Authorization"
    elif any(w in lower for w in ["dump", "st22", "sm37", "job fail", "runtime error", "stuck queue", "certificate", "basis"]):
        issue_type = "Technical"
    elif any(w in lower for w in ["sync", "integration", "as2", "ftp", "edi", "idoc", "interface", "slp"]):
        issue_type = "Integration"
    elif any(w in lower for w in ["master data", "material master", "vendor master", "unflag", "lsmw"]):
        issue_type = "Data"
    else:
        issue_type = "Functional"

    # Functional co-owner for technical/integration issues
    functional_owner: Optional[str] = None
    if issue_type in ("Technical", "Integration"):
        # Look for a functional group among the candidates
        tech_groups = {"APPS-SAP-SUPPORT-TECH", "APPS-SAP-SUPPORT-PI",
                       "APPS-SAP-SUPPORT-ABAP", "APPS-SAP-SUPPORT-CA"}
        for g in sorted(votes, key=lambda x: -votes[x]):
            if g not in tech_groups and g != final_group:
                functional_owner = g
                break

    # Sort votes descending
    sorted_votes = sorted(votes.items(), key=lambda x: -x[1])
    top_val    = sorted_votes[0][1] if sorted_votes else 0
    second_val = sorted_votes[1][1] if len(sorted_votes) > 1 else 0

    # Ambiguity: 2nd place within 25% of 1st → suggest both
    ambiguous      = (top_val > 0 and len(sorted_votes) > 1
                      and (top_val - second_val) / top_val <= 0.25)
    secondary_group = sorted_votes[1][0] if ambiguous else None

    return {
        "issue_type":        issue_type,
        "top_semantic_match": top_example,
        "top_semantic_group": top_group,
        "top_similarity":     round(top_score, 3),
        "clf_group":          clf_group,
        "clf_confidence":     round(clf_confidence, 3),
        "vote_scores":        {g: round(s, 2) for g, s in sorted_votes},
        "functional_owner":   functional_owner,
        "suggested_group":    final_group,
        "ambiguous":          ambiguous,
        "secondary_group":    secondary_group,
    }



# ---------------------------------------------------------------------------
# Fast classifier (TF-IDF + Logistic Regression, trained on Excel data)
# ---------------------------------------------------------------------------
_classifier = None

def _get_classifier():
    global _classifier
    if _classifier is not None:
        return _classifier
    clf_path = Path(__file__).parent / "classifier.pkl"
    if not clf_path.exists():
        return None
    try:
        import joblib
        _classifier = joblib.load(str(clf_path))
        return _classifier
    except Exception:
        return None


def classify_fast(text: str) -> dict:
    """
    Fast TF-IDF classifier prediction.
    Returns top group + confidence scores for all groups.
    """
    clf = _get_classifier()
    if clf is None:
        return {"available": False}
    probs  = clf.predict_proba([text])[0]
    classes = clf.classes_
    top_idx  = int(probs.argmax())
    scores   = {classes[i]: round(float(probs[i]), 3) for i in range(len(classes))}
    return {
        "available":    True,
        "top_group":    classes[top_idx],
        "confidence":   round(float(probs[top_idx]), 3),
        "all_scores":   dict(sorted(scores.items(), key=lambda x: -x[1])[:5]),
    }

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def analyse(description: str) -> dict:
    """Run the full 3-step analysis and return a structured result dict."""
    _get_model()   # ensure model is loaded
    s1 = step1_sap_context(description)
    s2 = step2_keywords(description)
    s3 = step3_semantic(description, s1, s2)
    s4 = classify_fast(description)   # fast classifier as bonus signal
    return {"step1": s1, "step2": s2, "step3": s3, "classifier": s4}
