# SAP Incident Group Router

> Automatically suggests the correct `APPS-SAP-SUPPORT-*` assignment group
> for any SAP support ticket description.
> Runs **100% locally** — no Ollama, no LLM server, no internet after first setup.

---

## Table of Contents

1. [What It Does](#what-it-does)
2. [How It Works — Architecture](#how-it-works--architecture)
3. [The 3-Step Analysis Process](#the-3-step-analysis-process)
4. [Model Details & Sizes](#model-details--sizes)
5. [Supported Groups](#supported-groups)
6. [Usage](#usage)
7. [Installation & Setup](#installation--setup)
8. [Running on Another Machine](#running-on-another-machine)
9. [Accuracy & Performance](#accuracy--performance)
10. [Development History](#development-history)
11. [File Reference](#file-reference)

---

## What It Does

Given a plain-text SAP incident description (with or without T-codes, urgency,
error messages), the router:

- Identifies the correct SAP support group to assign the ticket to
- Explains its reasoning across 3 structured steps
- Flags ambiguous tickets where two groups may both be relevant
- Suggests a functional co-owner when the issue is Technical or Integration

**Example input:**
```
Urgency: 2-High. SAP Transaction: VA01.
Description: I need authorization for VA01 transaction in AE2.
```

**Example output:**
```
STEP 1 - SAP CONTEXT:
  Transaction Codes Found : VA01
  Initial Candidates      : APPS-SAP-SUPPORT-SD

STEP 2 - KEYWORD DETECTION:
  Functional Keywords : authorization
  Issue Signals: 'authorization' → APPS-SAP-SUPPORT-AUTHORIZATION

STEP 3 - SEMANTIC ANALYSIS:
  Classifier Says     : APPS-SAP-SUPPORT-AUTHORIZATION  (confidence: 39%)
  Blended Vote Scores : AUTHORIZATION: 4.78  SD: 3.85

>>> PRIMARY GROUP  :  APPS-SAP-SUPPORT-AUTHORIZATION
>>> SECONDARY GROUP:  APPS-SAP-SUPPORT-SD
  ** Signals are mixed — both groups may need to collaborate.
```

---

## How It Works — Architecture

```
  Your ticket description
          │
          ▼
  ┌───────────────────────────────────────────────────────┐
  │                  router.py                            │
  │                                                       │
  │  STEP 1 ── T-code / Program scan (rule-based)        │
  │             Exact match against 50+ known T-codes     │
  │             weight: 3×                                │
  │                                                       │
  │  STEP 2 ── Keyword detection (rule-based)            │
  │             100+ domain keywords mapped to groups     │
  │             weight: 1× per keyword                    │
  │                                                       │
  │  STEP 3 ── Blended vote                              │
  │    ├── TF-IDF Classifier  (classifier.pkl)           │
  │    │    Trained on 7,242 labelled real incidents      │
  │    │    weight: 6×  ← PRIMARY signal                 │
  │    │                                                  │
  │    └── Sentence-BERT  (all-MiniLM-L6-v2, 22.7M)     │
  │         Semantic similarity vs 230+ example bank      │
  │         weight: 2×  ← FALLBACK signal                │
  │                                                       │
  │  Weighted vote → Final Group                         │
  │  If top-2 within 25% → Both groups shown             │
  └───────────────────────────────────────────────────────┘
          │
          ▼
    Suggested Group(s) + Reasoning
```

---

## The 3-Step Analysis Process

### Step 1 — SAP Context
Scans the text for known SAP transaction codes and Z* custom program names.
Each T-code is mapped directly to its owning group.

| T-code | Maps to |
|--------|---------|
| VA01, VF01, VL01N | SD |
| ME21N, ME23N | PUR |
| F110, FEBAN | FI |
| MM01, MM17, XK03 | MDM |
| IW32, IE03 | PM |
| SM37, ST22 | TECH |
| VL31N, LT10 | WM,IM |
| /OPT/VIM | VIM |
| … 50+ total | … |

### Step 2 — Keyword Detection
Scans for 100+ functional and technical keywords. Each keyword votes for
a candidate group.

- **Functional:** `authorization`, `goods receipt`, `purchase order`,
  `billing`, `inspection lot`, `replenishment`, `access sequence`, etc.
- **Technical:** `dump`, `SM37`, `ST22`, `stuck queue`, `certificate`,
  `runtime error`, `job failed`, etc.

### Step 3 — Semantic Analysis
Two sub-signals combined:

**A) TF-IDF Classifier (primary — 6× weight)**
- Trained on 7,242 labelled incidents from `SAP_Reporting_INC SLM Preview.xlsx`
- Converts text to 30,000 TF-IDF bigram features
- Logistic Regression with 21 output classes (one per group)
- Returns probability distribution across all groups
- 74.1% standalone CV accuracy / **84% blended accuracy**

**B) Sentence-BERT (fallback — 2× weight)**
- Model: `all-MiniLM-L6-v2` (22.7M parameters, 87 MB)
- Encodes the description into a 384-dimension vector
- Computes cosine similarity against 230+ labelled example sentences
- Handles novel/unusual ticket descriptions not seen in training data

**Ambiguity Detection**
If the top-2 vote scores are within 25% of each other, the tool flags the
ticket as ambiguous and suggests both groups, with a note that human review
is recommended.

---

## Model Details & Sizes

| Component | Type | Parameters | Size on Disk |
|-----------|------|-----------|--------------|
| `classifier.pkl` | TF-IDF + Logistic Regression | 630,000 | 6.1 MB |
| `all-MiniLM-L6-v2` | 6-layer Transformer (MiniLM) | 22,713,216 | 87.3 MB |
| **Total** | | **~23.3M** | **~93 MB** |

### Inference Speed
| Mode | Time per ticket |
|------|----------------|
| Classifier only | < 1 ms |
| Full blended (classifier + semantic) | ~47 ms (CPU) |

---

## Supported Groups

| Group | Handles |
|-------|---------|
| `APPS-SAP-SUPPORT-AUTHORIZATION` | Access requests, role grants, login issues, T-code permissions, emergency roles |
| `APPS-SAP-SUPPORT-TECH` | Basis, IDoc edits, SM37/ST22 monitoring, certificates, printing, middleware config |
| `APPS-SAP-SUPPORT-FI` | Finance, GL accounts, F110/FEBAN payments, tax codes, reconciliation |
| `APPS-SAP-SUPPORT-WM,IM` | Warehouse management, GR/GI, inventory, HU/SU issues, transfer orders |
| `APPS-SAP-SUPPORT-VIM` | Vendor Invoice Management, OCR, DP exceptions, invoice approval workflow |
| `APPS-SAP-SUPPORT-ARIBA` | Guided Buying, catalog syndication, Ariba SLP, CIG integration |
| `APPS-SAP-SUPPORT-EDI` | EDI translation failures, AS2/FTP connectivity, pay run failures |
| `APPS-SAP-SUPPORT-PUR` | Purchase orders, SRM, procurement workflow, ZMM_REQ_EMAIL |
| `APPS-SAP-SUPPORT-SD` | Sales orders, deliveries, billing, 3PL outbound, pricing, output |
| `APPS-SAP-SUPPORT-PP,PI` | Production orders, XFP/MES (Optimu) integration, process orders |
| `APPS-SAP-SUPPORT-PM` | Plant maintenance, equipment master, work orders (IW32/IE03) |
| `APPS-SAP-SUPPORT-QM` | Quality management, inspection lots, QM IDOCs, batch inspection |
| `APPS-SAP-SUPPORT-MDM` | Material/vendor master (MM01/MM17/XK03), AMPL, MPN, LSMW |
| `APPS-SAP-SUPPORT-CMO` | Contract manufacturing, CMO IDOCs, Aesica/Recipharm/Monheim |
| `APPS-SAP-SUPPORT-BM` | Batch management, batch creation, batch classification |
| `APPS-SAP-SUPPORT-CO` | Controlling, WBS, cost centers, EPPM cockpit, budget |
| `APPS-SAP-SUPPORT-PI` | SAP PI/PO middleware, stuck queues, integration engine |
| `APPS-SAP-SUPPORT-ABAP` | Custom ABAP programs, Fiori app bugs, BADIs, user exits, CTS |
| `APPS-SAP-SUPPORT-CA` | Cross-application, IDDB sync, basis-level user data |
| `APPS-SAP-SUPPORT-PP` | Production planning (non-XFP), MRP, storage location in PR |
| `APPS-SAP-SUPPORT-PL` | OMP integration, procurement keys, planning |

---

## Usage

### Interactive mode — type descriptions one by one
```bash
py sap_router/suggest_group.py
```

### Single description
```bash
py sap_router/suggest_group.py "User cannot access ME23N — NO AUTHORIZATION"
```

### Batch mode — one description per line in a .txt file
```bash
py sap_router/suggest_group.py --batch tickets.txt
# Output: tickets_suggestions.json
```

### Python API — use in your own scripts
```python
import sys
sys.path.insert(0, "sap_router")
import router

result = router.analyse("Vendor SLP sync changed NON-PO vendor to PO vendor")

print(result["step3"]["suggested_group"])    # APPS-SAP-SUPPORT-ARIBA
print(result["step3"]["issue_type"])         # Integration
print(result["step3"]["clf_confidence"])     # 0.64
print(result["step3"]["functional_owner"])   # APPS-SAP-SUPPORT-MDM
print(result["step3"]["ambiguous"])          # False
print(result["classifier"]["all_scores"])    # top-5 group probabilities
```

---

## Installation & Setup

### Requirements
- Python 3.10 or higher
- 2 GB RAM
- ~350 MB disk (packages + model cache)
- No GPU needed

### Install dependencies
```bash
pip install -r sap_router/requirements.txt
```

Dependencies installed:
| Package | Version | Purpose |
|---------|---------|---------|
| `sentence-transformers` | >= 3.0.0 | Semantic similarity model |
| `torch` | >= 2.0.0 | Required by sentence-transformers |
| `scikit-learn` | latest | Runs classifier.pkl |
| `joblib` | latest | Loads classifier.pkl |
| `numpy` | >= 1.24.0 | Vector maths |
| `pypdf` | >= 4.0.0 | PDF→text utility |
| `openpyxl` | latest | Excel→JSON utility |

### First run
On first run, `all-MiniLM-L6-v2` (~87 MB) is downloaded once and cached in
`~/.cache/huggingface/hub/`. All subsequent runs are fully offline.

---

## Running on Another Machine

### Minimum files to copy
```
sap_router/
├── suggest_group.py
├── router.py
├── classifier.pkl        ← 6.1 MB trained model
└── requirements.txt
```

### For fully offline (zero internet) setup
Also copy the HuggingFace model cache:
```
C:\Users\<you>\.cache\huggingface\hub\models--sentence-transformers--all-MiniLM-L6-v2\
```
Place it at the same path on the new machine. The router will never download
anything.

### Steps
```bash
# 1. Install Python 3.10+
# 2. Install dependencies
pip install -r sap_router/requirements.txt
# 3. Run
py sap_router/suggest_group.py "Your ticket here"
```

---

## Accuracy & Performance

### Before vs After Excel training data

| Metric | Before (semantic only) | After (blended) | Gain |
|--------|----------------------|-----------------|------|
| Top-1 Accuracy | 35.0% | **84.0%** | +49pp |
| Top-2 Accuracy | 36.4% | **90.6%** | +54pp |
| Macro F1 | 28.0% | **86.5%** | +58pp |

Evaluated on 500 randomly sampled records from
`SAP_Reporting_INC SLM Preview.xlsx` (ground truth labels).

### Per-group F1 (after blending)

| Group | F1 |
|-------|----|
| EDI, PI, BM, ABAP | 100% |
| PM | 94% |
| VIM, QM | 91% |
| ARIBA, PUR | 90% |
| SD, AUTHORIZATION | 88% |
| WM,IM | 86% |
| CMO | 82% |
| MDM, PP,PI | 76% |
| FI | 72% |
| TECH | 69% |

### Main remaining confusion
SD/FI/WM tickets written as monitoring alerts (SM37/ST22 format) are
sometimes routed to TECH because the alert language is generic regardless
of the owning functional team.

---

## Development History

### Phase 1 — PDF Extraction
- Extracted text from `Inci Monitoring_.pdf` (1,893 pages) using `pypdf`
- Output: `Inci Monitoring_.txt` (3.2 MB, ~1,893 pages of incident text)
- Tool: `pdf_to_text.py`

### Phase 2 — TXT to JSON Conversion
- Parsed the extracted text into structured JSON records
- Auto-detected 3 record formats: `standard` (Urgency:/Description:),
  `edi` (Company:/Site:), `freetext` (unstructured prose)
- Output: 6,717 incident records in `Inci Monitoring_.json`
- Tool: `txt_to_json.py`

### Phase 3 — Ollama / Qwen 2.5 7B (First Router Version)
- Downloaded Qwen 2.5 7B (4.7 GB) via Ollama
- Built a few-shot prompted router using the LLM
- Used 37 hand-crafted examples covering all 21 groups
- Accuracy: ~35% (limited by small example bank and no training data)
- Later replaced entirely by the trained classifier

### Phase 4 — Self-Contained Router (No Ollama)
- Replaced Qwen with `all-MiniLM-L6-v2` (22.7M params, 87 MB)
- Built keyword map (100+ signals) and T-code lookup (50+ codes)
- Implemented 3-step analysis: SAP Context → Keywords → Semantic
- Created `sap_router/` directory as a self-contained package
- Accuracy: ~35% (semantic similarity only, small example bank)

### Phase 5 — 3-Step Reasoning with Structured Output
- Added strict step-by-step output format (STEP 1 / STEP 2 / STEP 3)
- Added issue type classification (Functional / Technical / Authorization /
  Integration / Data / User Error)
- Added functional co-owner suggestion for Technical/Integration issues
- Added ambiguity detection — suggests 2 groups when scores within 25%

### Phase 6 — Domain-Specific Fixes (Feedback Loop)
Iterative improvements based on misrouted real tickets:

| Ticket | Was Routed To | Fixed To | Fix Applied |
|--------|--------------|----------|-------------|
| L3804 HU storage location error | TECH | WM,IM | Added HU/bin-type keywords + 5 WM examples |
| VIM decimal issue Korea entity 3410 | WM,IM | VIM | Added decimal/BCC keywords + 4 VIM examples |
| VL31N/VL32N 3PL replenishment output | SD | WM,IM | Remapped VL31N→WM, kept VL32N→SD |
| `3pl` keyword ambiguity | SD only | SD/WM context-aware | Split: `3pl replenishment`→WM, `3pl outbound`→SD |
| Optimu IDoc failures | CA | PP,PI | Added Optimu/inbound-IDoc keywords + 4 PP,PI examples |
| XK03 Ariba SLP vendor status change | PUR | ARIBA | Added SLP/vendor-sync keywords |
| `to ` false positive | WM,IM | (removed) | Removed ambiguous short keyword |

### Phase 7 — Excel Data Integration
- Converted `SAP_Reporting_INC SLM Preview.xlsx` (7,250 rows) to JSON
- Merged into `Inci Monitoring_.json` → **13,967 total records**
- All 7,242 Excel records have ground-truth `assigned_group` labels
- Tool: `xlsx_to_json.py`

### Phase 8 — Router Enrichment from Excel
- Extracted 8 diverse examples per group from labelled Excel data
- Added **160 new examples** to the semantic example bank in `router.py`
- Covered all 21 groups including low-frequency ones (PL, PP, CA, ABAP)

### Phase 9 — Accuracy Measurement
- Ran the router against 500 randomly sampled labelled records
- **Before enrichment:** Top-1: 35%, Macro F1: 28%
- Identified top misclassifications: SD/FI/WM → TECH (monitoring alerts)
- Tool: `measure_accuracy.py`

### Phase 10 — TF-IDF Classifier Training
- Trained TF-IDF (30K bigram features) + Logistic Regression on 7,242 records
- 5-fold cross-validation accuracy: **74.1% ± 2.4%**
- Saved as `sap_router/classifier.pkl` (6.1 MB, 630K parameters)
- Tool: `train_classifier.py`

### Phase 11 — Blended Router (Current Version)
- Wired classifier as **primary signal (6× weight)**
- Demoted semantic similarity to **fallback (2× weight)**
- T-code lookup remains at **3× weight**
- Keywords remain at **1× weight each**
- Result: Top-1 accuracy jumped from **35% → 84% (+49pp)**
- Top-2 accuracy: **90.6%**
- Macro F1: **86.5%**

---

## File Reference

| File | Purpose | Required to Run |
|------|---------|----------------|
| `sap_router/suggest_group.py` | Main CLI entry point | Yes |
| `sap_router/router.py` | Core 3-step routing engine | Yes |
| `sap_router/classifier.pkl` | Trained TF-IDF model (6.1 MB) | Yes |
| `sap_router/requirements.txt` | Python dependencies | Yes (for install) |
| `sap_router/pdf_to_text.py` | PDF → TXT conversion utility | No |
| `sap_router/txt_to_json.py` | TXT → JSON conversion utility | No |
| `sap_router/README.md` | This file | No |
| `Inci Monitoring_.json` | 13,967 merged incident records | Only for retraining |
| `SAP_Reporting_INC SLM Preview.xlsx` | Original labelled Excel data | Only for retraining |
| `Inci Monitoring_.pdf` | Original source PDF | Only for re-extraction |

---

## Quick Reference — Routing Logic Summary

```
T-code present?
  Yes → strong candidate (3× vote)
  No  → skip to keywords

Keywords matched?
  Yes → each keyword adds 1× vote to its group
  No  → skip to classifier

Classifier (always runs):
  → probability over all 21 groups × 6× weight

Semantic similarity (always runs):
  → top matching example × 2× weight

Final vote:
  Winner > 25% ahead → single group suggested
  Winner ≤ 25% ahead → BOTH groups suggested with collaboration note

Issue type = Technical or Integration?
  → Also suggest functional co-owner group
```

---

*Built with IBM Bob — SAP Incident Router v2.0*
