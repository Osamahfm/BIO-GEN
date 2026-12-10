# BIO-GEN

**A local, evidence-aware research prototype for medicinal plant analysis**

[![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Components: third-party notices](https://img.shields.io/badge/components-third--party%20notices-blue)](THIRD_PARTY_NOTICES.md)
[![Status: Research prototype](https://img.shields.io/badge/status-research%20prototype-orange)](docs/MILESTONE.md)

BIO-GEN connects the first three processes of the proposed platform:

```text
C0  Create case  →  C1  Confirm plant profile  →  C2  Assess image quality  →  C3  Retrieve and triage compounds
```

The application runs entirely on a local Windows workstation. It combines a trained plant-image classifier, reproducible visual-quality measurements, botanical/chemical evidence sources, molecular descriptors, persistent case revisions, and exportable reports.

> [!IMPORTANT]
> BIO-GEN is a research and educational proof of concept, not a medical diagnostic, therapeutic, or regulatory decision system. Predictions and database records do not establish the composition, purity, safety, efficacy, or clinical suitability of a specimen.

<p align="center">
  <img src="docs/BIO-GEN-preview.png" alt="BIO-GEN application preview" width="900">
</p>

## Contents

- [Key capabilities](#key-capabilities)
- [Implemented workflow](#implemented-workflow)
- [Quick start](#quick-start)
- [Using the application](#using-the-application)
- [Model performance](#model-performance)
- [Compound evidence](#compound-evidence)
- [Architecture](#architecture)
- [Project structure](#project-structure)
- [Testing and reproduction](#testing-and-reproduction)
- [Scientific scope and limitations](#scientific-scope-and-limitations)
- [Documentation and provenance](#documentation-and-provenance)

## Key capabilities

- **Persistent research cases** with immutable SQLite snapshots and stale-edit protection
- **40-label image identification** using a trained ResNet18 classification head
- **Human-confirmed plant profiles** that separate species, plant part, and target-disease context
- **Visual-quality analysis** through PlantCV, OpenCV segmentation, colour observations, and sharpness checks
- **Full LOTUS species retrieval** with canonical SMILES deduplication and retained literature references
- **COCONUT fallback lookup** for species absent from the installed LOTUS release
- **Molecular property analysis** using the original IMPPAT2 script plus RDKit descriptors and QED
- **Explicit evidence status** for species-level records, part-supported records, and unanalysed structures
- **Review tracking** for evidence-supported, assumed, and unresolved findings
- **Print, CSV, and JSON exports** including the complete local case history
- **Offline-first operation** after setup and reference indexing

## Implemented workflow

| Stage | Purpose | Implemented behaviour |
|---|---|---|
| **C0** | Case setup | Create or reopen a case, upload an image, and preserve revision history |
| **C1** | Plant profile | Suggest an image label, then require researcher confirmation of species, part, and disease context |
| **C2** | Visual analysis | Generate a segmentation overlay and prototype quality indicators |
| **C3** | Compound discovery | Retrieve documented compounds, analyse structures, apply optional property filters, and record evidence |

### Demonstration walkthrough

1. Choose **Explore a sourced Tulsi example** to create an attributed demonstration case.
2. Optionally run **Suggest plant identity**. Treat the result as a suggestion rather than botanical confirmation.
3. Confirm the plant profile, plant part, identity basis, and target-disease context in **Process 1**.
4. Run **Analyse specimen** in **Process 2** and inspect the recorded visual indicators and overlay.
5. Run **Retrieve all documented compounds** in **Process 3**.
6. Inspect structure, reference, species/part, coverage, and molecular-property evidence.
7. Add a review and export a printable report, compound CSV, or complete JSON history.
8. Reload a saved case from the sidebar; every accepted revision remains available.

An example case created during interface verification is included for demonstration. Any automated verification note is labelled as verification, not expert approval.

## Quick start

### Prerequisites

- Windows with PowerShell
- Python 3.12
- Internet access for first-time setup and optional external-source refresh
- Approximately 3 GB free disk space for dependencies and local compound data

### Fresh clone

```powershell
git clone https://github.com/Osamahfm/BIO-GEN.git
cd BIO-GEN
.\setup.ps1 -Python python
.\.venv\Scripts\python.exe scripts\download_lotus.py
.\.venv\Scripts\python.exe scripts\index_lotus.py
.\start.ps1
```

The application is available at **http://127.0.0.1:8765**.

You can also double-click **Start BIO-GEN.cmd**. The launcher starts or reuses the local FastAPI server, opens the browser, and stores the server process in `server.pid`. Use **Stop BIO-GEN.cmd** or `.\stop.ps1` to stop it.

### Dependencies and local data

The setup script creates `.venv` and installs `requirements.txt`. For a reproducible environment, exact installed versions are recorded in `requirements-lock.txt`.

The repository includes:

- the trained checkpoint: `models/plant_model.pt`
- model evaluation and split records
- third-party source snapshots and licenses under `vendor/`
- public reference data and LOTUS metadata under `data/reference/`

The setup and reference scripts retrieve pinned or public sources as needed. No account, hosted model, cloud database, API key, or credential is required for the included workflow.

## Using the application

### Plant identity

The 40 image-model labels and the 30 profile records are exposed through a shared 57-option catalog. Training labels and reference-only choices are explicitly distinguished.

Broad or ambiguous labels may be saved as label-only profiles for image-quality testing. Compound discovery remains blocked until the researcher confirms an exact scientific species.

### Visual quality

Process 2 combines saturation thresholding, segmentation, object-size checks, colour observations, and image sharpness measurements. Prototype thresholds determine whether a case is held or flagged. Poor masks or complex backgrounds may require manual interpretation.

### Compound retrieval

Process 3 searches the complete installed LOTUS release for an exact confirmed species. Property filters are **off by default** and change selection/display, not the underlying retrieved evidence.

For missing LOTUS species, a COCONUT fallback can perform exact-species verification. Incomplete provider pages, missing plant-part support, cache failures, and zero-result searches are reported separately.

See [compound retrieval documentation](docs/COMPOUND_RETRIEVAL.md) for matching, coverage, and provenance rules.

## Model performance

The classifier uses a frozen ImageNet ResNet18 backbone and a trained classification head.

| Dataset image count | Train | Validation | Test |
|---:|---:|---:|---:|
| 5,945 | 4,152 | 891 | 902 |

Perceptual-hash groups were kept together across splits. The checkpoint reached:

- **84.59% test accuracy**
- **0.8454 macro F1**
- Validation loss was used for checkpoint selection

The complete report is available in [models/identification.json](models/identification.json), with split details in [models/split-manifest.json](models/split-manifest.json) and methodology in [docs/MODEL.md](docs/MODEL.md).

These are internal prototype results. They do not establish field performance, independent specimen-level generalization, clinical validity, or plant-disease diagnosis. Unsupported species can receive confident incorrect labels.

## Compound evidence

The installed LOTUS 2026-04-13 snapshot contains:

- 674,454 occurrence records
- 227,298 structure entries
- 37,469 organism-name labels

LOTUS records are not assumed to prove compound presence in a particular specimen or plant part. Plant-part support is:

- **verified** only when independently supported by the curated evidence catalog
- **unverified** for species-only LOTUS records
- **complete** as source coverage only, never as chemical completeness

Verified examples in the current snapshot include 106 unique structures for _Ocimum tenuiflorum_, 449 for _Azadirachta indica_, 195 for _Mentha spicata_, and 770 for _Mangifera indica_. Counts describe database coverage, not measured specimen composition.

## Architecture

```text
Browser / responsive UI
        │
        ▼
FastAPI API + static application
        │
        ├── Profiling        ── Ayur-Ai knowledge base / ResNet18
        ├── Quality           ── PlantCV / OpenCV / PIL
        ├── Chemistry         ── LOTUS / COCONUT / RDKit / IMPPAT2
        └── Store / Reports   ── SQLite / CSV / JSON / HTML
```

### Main components

- `biogen/app.py` - HTTP routes, uploads, exports, and process transitions
- `biogen/store.py` - SQLite persistence and immutable case history
- `biogen/profiling.py` - plant catalog and image prediction
- `biogen/quality.py` - visual-quality measurements and segmentation
- `biogen/chemistry.py` - retrieval orchestration and molecular triage
- `biogen/plant_compounds.py` - LOTUS indexing and lookup
- `static/` - responsive browser interface
- `scripts/` - setup, dataset preparation, model training, indexing, and verification

## Project structure

```text
biogen/                 Application backend and process adapters
static/                 Browser interface and demonstration assets
models/                 Trained checkpoint and evaluation records
data/reference/         Curated associations and downloaded source metadata
data/cases/             Local SQLite cases and uploaded images
scripts/                Training, indexing, import, and verification utilities
tests/                  Component and workflow tests
docs/                   Reports, provenance, verification, and screenshots
vendor/                 Pinned third-party source snapshots
```

Runtime data under `data/cases/`, `.venv/`, caches, logs, and large downloaded/indexed reference files is excluded from version control.

## Testing and reproduction

Run the test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

Prepare a reference catalog:

```powershell
.\.venv\Scripts\python.exe scripts\prepare_reference.py
```

Retrain the image classifier:

```powershell
.\.venv\Scripts\python.exe scripts\train_identification.py --threads 4 --epochs 150
```

Download and index LOTUS:

```powershell
.\.venv\Scripts\python.exe scripts\download_lotus.py
.\.venv\Scripts\python.exe scripts\index_lotus.py
```

To add independently sourced plant-part records, complete `data/reference/import-template.csv` and run:

```powershell
.\.venv\Scripts\python.exe scripts\import_compounds.py your-records.csv
```

Do not infer that a missing plant or part has no compounds. Do not merge leaf evidence into a root case or laboratory evidence into an untested specimen.

## Scientific scope and limitations

- The image model labels dataset images; it is **not** a plant-disease classifier.
- Target disease is stored as human-research context, not as a predicted therapeutic use.
- Visual flags use prototype thresholds and do not establish specimen health or field suitability.
- LOTUS retrieval establishes source coverage, not phytochemical purity or presence in the uploaded specimen.
- Molecular filtering is physicochemical triage, not binding prediction, safety assessment, or multi-objective optimization.
- IMPPAT2 and RDKit results do not establish drug-likeness, clinical efficacy, or patient safety.
- The offline Ayur-Ai TF-IDF knowledge retrieval is not a complete evidence-grounded LLM or RAG system.
- Review text is preserved as supplied; credentials are not authenticated and reviews do not silently clear technical failures.
- Processes 4–10 of the proposed BIO-GEN platform are not implemented in this milestone.

## Documentation and provenance

- [Milestone acceptance](docs/MILESTONE.md)
- [Model documentation](docs/MODEL.md)
- [Compound retrieval](docs/COMPOUND_RETRIEVAL.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

Third-party acknowledgements include Ayur-Ai, IMPPAT2, PlantCV, LOTUS, COCONUT, RDKit, PubChem, the Indian Medicinal Leaves dataset, and the Python research stack. Component licenses and database terms differ; review [third-party notices](THIRD_PARTY_NOTICES.md) before redistribution or scientific use.
