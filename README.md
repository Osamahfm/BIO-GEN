# BIO-GEN

An implemented research proof of concept connecting all ten processes of the BIO-GEN overview:

**C0 initial case → C1 plant and disease profile → C2 visual quality results → C3 documented compounds and molecular triage → C4 modeled production scenarios → C5 molecular target hypotheses → C6 ADMET and combination screening → C7 batch simulation → C8 nonclinical sensitivity → C9 synthetic trials → C10 readiness and monitoring. Milestone outputs retain evidence, uncertainty and case history.**

The [original Processes 1–3 guide](README.processes-1-3.md) documents the earlier prototype.

## Set up or update on Windows x64

Install Git for Windows and Python 3.12 x64 with the Python launcher. A current
Windows installation with tar.exe is required to extract the herbarium archive.
Use a short writable path such as C:\src and allow several GB of free space
for Python, downloaded archives, extracted images and the compound index.

- **First checkout** — clone the repository and double-click **Start BIO-GEN.cmd**.
- **Subsequent updates** — close the server with **Stop BIO-GEN.cmd**, then double-click
  **Update BIO-GEN.cmd**. It runs a fast-forward-only pull followed by setup and startup.
  Local conflicts stop the update without resetting your work.
- **Already pulled with Git or VS Code?** Open **Start BIO-GEN.cmd**. Plain Git pulls
  transfer tracked files only. Dependencies and missing assets are restored at launch.
- **Check the installation** — double-click **Verify BIO-GEN.cmd** to recheck
  source hashes, rebuild derived data as needed and run the complete pytest suite.
  Verification uses an isolated case directory. It leaves saved research cases alone.

For the command line, run the following from a new checkout.

```powershell
git clone --branch main https://github.com/Osamahfm/BIO-GEN.git
cd BIO-GEN
.\setup.ps1 -Verify -RunTests
.\start.ps1
```

Setup creates a project-local virtual environment and installs the tested package lock.
Use `setup.ps1 -Python <path-to-python.exe>` to select an interpreter when creating it.
If an existing environment uses an incompatible Python version, move that environment
aside before trying again. Your cases are stored separately in `data/cases/`.

The first run downloads about 2.5 GB of public assets in addition to Python wheels.
Keep the console open. It retrieves the segmentation checkpoint, raw turmeric images,
PANGAEA herbarium scans, three BarkNet subsets, a pinned PlantOrgans sample and LOTUS.
It builds the local compound index, extracts annotations and regenerates the two
partition manifests without replacing the trained classifiers. Other required models
are versioned in Git or supplied by installed packages. This prepares the runtime
and tests, not every historical dataset used to train the original models.

If a transfer fails, rerun Start. Verified local files are reused. Interrupted large
transfers can resume if the source supports byte ranges. A local mirror with matching
repository-relative asset paths can be selected with `BIOGEN_ASSET_CACHE`. Mirror
files undergo the same digest checks. Keep the first run online for package downloads
and any missing assets. Online evidence searches still depend on external services.

See [compound retrieval](docs/COMPOUND_RETRIEVAL.md) and
[third-party notices](THIRD_PARTY_NOTICES.md) for provenance and licensing.

## Open the application

Double-click **Start BIO-GEN.cmd**, or run `./start.ps1` from this folder.

Visit **http://127.0.0.1:8765**. Run setup once on each computer before starting the server. The launcher starts a hidden local server and opens your browser, or reuses the existing BIO-GEN server. Use **Stop BIO-GEN.cmd** to stop it; saved cases remain on disk.

The ten-process workflow runs locally without an account or API key. Setup installs the ADMET-AI pretrained weights with its Python package. Dataset downloads and evidence refresh need internet access. Optional AI evidence reviews also need internet access and an API key.

### Optional AI evidence review

Open a case with a saved result and choose **Draft evidence review** under
**Evidence & Uncertainty**. BIO-GEN uses the case revision's saved results and
selected evidence records to draft findings, uncertainties and questions for
expert review. Expand **Inspect cited evidence** to check the records referenced
by the draft. Use **Record a review** to enter your own assessment.

Double-click **Start BIO-GEN with Groq.cmd** or **Start BIO-GEN with OpenAI.cmd**
and enter the corresponding key at the masked prompt. The launcher restarts
BIO-GEN if needed and confirms that the selected provider is enabled for that
session. Get a Groq key in the [Groq console](https://console.groq.com/keys).

If you already set `GROQ_API_KEY` or `OPENAI_API_KEY` in a PowerShell
window, launch **Start BIO-GEN.cmd** from that window. When both keys are set,
the default is OpenAI. Set `BIOGEN_LLM_PROVIDER` to `groq` or `openai` to
choose explicitly. A Codex Cloud vault entry is separate from the local server.

Groq defaults to `openai/gpt-oss-20b` and supports a
`BIOGEN_GROQ_MODEL` override. OpenAI defaults to `gpt-6.1-terra` and supports
a `BIOGEN_OPENAI_MODEL` override. The selected model must support strict
Structured Outputs.

Generating a draft submits selected saved results and public reference metadata
to the chosen provider. Images, researcher names, case titles and free-text
notes stay in BIO-GEN. Drafting does not create case revisions or change saved
reports. OpenAI requests use `store: false`. See [Groq data handling](https://console.groq.com/docs/your-data) and
[OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data).

## Try the demonstration

1. Choose **Explore a sourced Tulsi example** on the welcome screen. It creates a case with an attributed dataset photograph and an explicitly labelled dataset-based identity.
2. In **Process 1**, optionally run **Suggest plant identity**. Review model suggestions; the researcher confirms the actual identity, plant part and target human disease. The target disease is context, not a therapeutic prediction.
3. In **Process 2**, choose **Analyse specimen**. Inspect the foreground overlay and the recorded visual indicators.
4. In **Process 3**, choose **Retrieve all documented compounds**. The complete installed LOTUS release is queried for your species. Inspect every retrieved structure, its references and plant-part evidence. Property filters are optional and off by default; pagination only affects the display.
5. Continue to **Process 4**, then choose **Run production scenarios**. For Tulsi leaves, the model links the eugenol structure and its leaf evidence from C3 to the EGS1 pathway. Run the automatic combination search to compare precursor-supply and reaction-capacity assumptions for the supported compounds. Inspect the tested combinations and selected output.
6. In **Process 5**, select a compound from the saved discovery results, predict molecular targets, select a target, and save the compound to the Process 6 shortlist. Repeat for compounds you want to compare.
7. In **Process 6**, run a selected compound or **Run all shortlisted compounds**. Compare endpoint values, inspect follow-up flags, retrieve endpoint evidence, and record a cited research review. Save the combination screen with at least two shortlisted predictions to continue to Process 7.
8. In **Process 7**, choose a condition or enter manual shares. Save and run through **Process 10** for a scenario with default assumptions, or save only Step 7 to customize each study.
9. Export the printable report, compound CSV, or complete JSON history. Reopen cases from the sidebar to inspect the saved revisions.

Use the sourced example button to create a local demonstration case after cloning.

## What is implemented

- A custom responsive BIO-GEN interface with case creation and reopening.
- Immutable case snapshots in SQLite; atomic transitions reject stale edits.
- Original Ayur-Ai knowledge-base retrieval and checkpoint inference.
- An actual trained 40-label ResNet18 identification model. The architecture and checkpoint utilities come from Ayur-Ai; BIO-GEN trains its classification head on public images.
- PlantCV/OpenCV specimen-image analysis with segmentation review, suitability flags, and a manual leaf-outline correction option.
- Direct execution of the original IMPPAT2 `MolecularProperties.py` script on real chemical structures.
- Structure validation, canonical SMILES deduplication, molecular images, property filters, and QED annotations.
- Full LOTUS species lookup, taxon-aware matching, retained references, explicitly unverified plant parts, and separately supported part-specific records.
- COBRApy with GLPK for Process 4. The objective is to maximize the eugenol output reaction at steady state. This initial model covers Tulsi leaves and uses arbitrary flux units with assumed capacities. Additional species, parts and compounds need evidence-linked pathway models.
- Process 5 target prediction with the bundled ChEMBL 36 ONNX model and RDKit molecular fingerprints. The target metadata and model license are included in `models/chembl36/`.
- Process 6 local ADMET-AI 2.0.0 inference across 41 endpoints, batch comparison, out-of-range checks, research follow-up flags, ChEMBL assay evidence, Europe PMC literature leads, and saved researcher reviews.
- Saved formulation intake carrying Process 6 estimates, citations and remaining questions. This is the interface for Process 7.
- Evidence links, review records, unresolved flags, and recommendation holds for critical image-quality failures.
- Printable reports, CSV downloads and JSON exports including all saved revisions.
- Invalidating downstream analyses when the image or confirmed profile changes.

## Measured model performance

On the downloaded dataset: **5,945 images, 40 dataset labels**. Perceptual-hash groups were kept together before splitting: 4,152 training / 891 validation / 902 test images. The frozen-backbone classification head reached **84.59% accuracy and 0.8454 macro F1 on the internal test split**. Selection used validation loss, not the test set.

These are internal prototype results. They do not establish field performance or independent specimen-level generalization. Collection/site leakage may remain despite perceptual-hash grouping. Scores are uncalibrated; unsupported species can receive confident incorrect labels. The knowledge base has 30 profiles, whereas the image model has 40 dataset labels. They are separate resources, and not every image label has an authenticated botanical mapping.

Details: [model report](models/identification.json), [split manifest](models/split-manifest.json), and [model documentation](docs/MODEL.md).

## Scientific scope and limits

- The image model classifies dataset plant labels. It is **not a trained plant-disease classifier**.
- Visual colour and segmentation are measured, with prototype suitability checks. Fully discoloured tissue or complex backgrounds may invalidate the mask.
- No chemical purity, phytochemical concentration, compound presence in this specimen, clinical efficacy, or patient safety is established.
- The installed LOTUS release provides broad species-level coverage. Its 37,469 organism labels include non-plant organisms. Plant part is unverified unless separately supported by the curated references. Missing records remain explicit evidence gaps; database coverage is not chemical completeness.
- Process 3 performs physicochemical filtering. Process 4 performs a bounded automatic scenario search. Process 5 ranks model-based target hypotheses. NSGA-II and MOBO remain future optimization components.
- Reviews are recorded as supplied. Reviewer credentials are not authenticated. A review note does not silently clear measured image failures.
- Ayur-Ai provides offline TF-IDF retrieval for plant context. The optional AI review drafts from saved case evidence and cites the supplied records.
- Processes 7–10 use illustrative scenarios. The application cannot establish clinical safety, efficacy or regulatory compliance.

## Project layout

- `biogen/`: original BIO-GEN backend, process adapters, persistence and reports.
- `static/`: original BIO-GEN interface and attributed example photograph.
- `vendor/ayur-ai/`: upstream source and MIT license.
- `vendor/imppat2/`: upstream source and MIT license.
- `.venv/`: per-computer Python environment created by setup and excluded from Git.
- `models/`: trained checkpoint, evaluation, training history and split records.
- `data/reference/`: independently curated associations and PubChem structure responses.
- `data/cases/`: saved cases and uploaded/analysed images; excluded from version control.
- `scripts/`: training, reference preparation, catalog import and browser verification.
- `tests/`: real component and case-transition checks.
- `docs/`: provenance, verification results and interface screenshots.

## Reproduce and extend

Python 3.12 was used. For a clean environment run `setup.ps1 -Python <path-to-python>`. The exact installed versions are in `requirements-lock.txt`; CPU PyTorch can be installed from `https://download.pytorch.org/whl/cpu`.

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe scripts\prepare_reference.py
.\.venv\Scripts\python.exe scripts\train_identification.py --threads 4 --epochs 150
```

To add other plants, fill `data/reference/import-template.csv` with independently sourced plant-part associations and verified SMILES, then run:

```powershell
.\.venv\Scripts\python.exe scripts\import_compounds.py your-records.csv
```

Do not treat an unknown plant as having no phytochemicals. Do not merge a plant's root associations into a leaf case. Add evidence instead.

See [third-party notices](THIRD_PARTY_NOTICES.md), [model provenance](docs/MODEL.md), and [milestone acceptance](docs/MILESTONE.md).

## Expanded compound retrieval

Process 3 uses LOTUS 2026-04-13 (674,454 occurrence records / 227,298 structure entries), with no five-compound cap. Verified examples: Tulsi 106, Neem 449, spearmint 195 valid unique structures; mango 770 valid plus one unanalysed source record retained. These are source-coverage counts, not measured specimen composition. See [compound retrieval documentation](docs/COMPOUND_RETRIEVAL.md).

If a species is absent from LOTUS, Process 3 can use a COCONUT fallback with exact-species verification and a local cache. The initial lookup requires internet. A source with overlapping or incomplete pages is labelled incomplete, even when verified compounds can be displayed. Use Refresh external source to retry; do not interpret the retrieved count as chemical completeness.

## Plant dropdown coverage

The dropdown now uses a shared catalog containing all 40 model labels and the original 30 reference profiles (57 merged choices). Common names are shown in brackets. Training labels and reference-only choices are explicitly distinguished. The same catalog names image predictions. Broad/ambiguous class labels can be saved as label-only profiles and used for image-quality testing. Exact species remains unconfirmed, so compound discovery is held until a researcher supplies a species. They are not silently assigned to a different plant. Suggested mappings do not independently authenticate the training photos.

## Working together

The shared branch is `main`. Create a personal feature branch for your changes and open a pull request to `main`.

```powershell
git switch main
git pull --ff-only origin main
git switch -c feature/your-change
```

After editing, run the relevant tests, commit your changes, and push your feature branch. Each computer has its own local cases. Share exported JSON reports when the team needs to inspect a research case.

The bundled ChEMBL ONNX model and plant identification checkpoint are included. LOTUS is downloaded and indexed using the setup commands above. No API key is needed for the included workflow.


## YOLO leaf regions in Processes 1 and 2

The bundled GenYOLO-Leaf YOLO11n-seg checkpoint is under `models/yolo/`. Install the pinned Ultralytics dependency using the normal setup command. No API key or model download is needed for this checkpoint after cloning the model files.

In Process 1, select leaves, choose **Locate specimen**, and choose a numbered leaf. **Review plant identity** compares the original photograph and its isolated crop using the existing 40-label species model. A disagreement is shown explicitly. You can select the whole photo for comparison. Detection scores and species scores describe separate tasks.

Process 2 uses the selected instance mask for color measurements. If no leaf is selected, it selects the largest detected leaf. The page shows the detected count, selected region, and green, yellow/brown and dark pixel proportions. Inspect the overlay and use the existing outline tool to correct the measured region.

Roots and other non-leaf parts use researcher-confirmed identity, experimental YOLOE region localization, neutral region visibility checks, and part-specific condition review. Leaf detection counts depend on the threshold and visibility. Performance on the BIO-GEN specimen distribution requires a separately annotated evaluation set.


### Plant-part workflow
Processes 1 and 2 accept leaves, root, bark, seed, flower, and fruit. Leaves retain GenYOLO-Leaf and the existing 40-label leaf species classifier. Other parts use experimental YOLOE-26s-seg localization with saved text embeddings (`models/yolo/plant-parts.npz`); inference needs no encoder download or network access. Model/embedding checksums and prompts are recorded in `models/yolo/parts-provenance.json`. No part-specific detection accuracy has been established. Species for non-leaf specimens must be researcher-confirmed with references.

Process 2 supports drawn outlines for every part, neutral region coverage and exposure checks, and part-specific researcher condition observations. Natural brown or yellow non-leaf tissue is not labeled as unhealthy. Neither the visual detector nor these measurements establish potency, purity, microbial safety, or botanical identity. Changing part/image/selected region invalidates affected downstream results; observations and masks are recorded in case history and JSON exports.


### Labeled data and reliability revision
`data/reference/plant-part-datasets.json` records annotation types, licensing, local import manifests, scope and missing coverage. Dataset files stay in ignored `data/training/plant-parts-v1/`. `GET /api/vision/evaluation` returns the actual recorded evaluations. Software tests are not model-accuracy measurements.

For fruits and stems, a supervised UPerNet-Swin model replaces forced single-text-prompt segmentation. It predicts background and competing organs together. Its 20-image audit is from the upstream validation split, so it does not establish independent field accuracy. Flowers have no positive masks in that particular audit, and are explicitly unmeasured there. Leaves retain the existing dedicated detector.

All non-leaf model regions require an explicit researcher confirmation before Process 2 uses their masks. Historical non-leaf measurements without confirmation require a rerun. A low-confidence text match is a candidate region, never a confirmed root. Manual outlines remain available for every part. The advisory organ classifier is trained on source-group-separated organ crops and abstains when evidence, confidence or feature familiarity is insufficient. It does not identify species.

The turmeric visual-pattern model is restricted to researcher-confirmed `Curcuma longa` leaves. It uses raw labeled images, near-duplicate-grouped train/validation/test splits, validation temperature scaling and part-consistency checks. Its single-source results do not establish disease diagnosis, chemical purity, potency, microbial safety or accuracy for other species.

Reproduction (run from the project root):
- `python scripts/fetch_plant_part_assets.py --models` restores the large supervised checkpoint omitted from git.
- `python scripts/fetch_plant_part_assets.py --datasets` downloads the licensed raw archives (about 2 GB); split manifests and image hashes are retained locally.
- `python scripts/extract_plant_part_data.py` safely extracts manual annotations and bark archives.
- `python scripts/train_turmeric_quality.py` trains the turmeric head and records its grouped evaluation.
- `python scripts/train_organ_check.py` trains the advisory organ head from the extracted annotations and records source-disjoint results.
- `python scripts/evaluate_organs.py` reruns the fixed mask audit if its local sample manifest is installed.



### Process 4 coverage across species and plant parts
Process 4 exposes every valid compound structure retrieved in Process 3. Existing Tulsi-leaf curated pathways remain available where their part evidence matches. Other candidates use explicit **batch material-balance planning**, not an invented genetic pathway. This includes any recorded species and plant part with a valid retrieved compound; absence of chemical evidence is still visible.

A batch plan requires dry biomass (g), concentration (mg/g), low/nominal/high recovery, and optionally processing capacity (mg/batch). It computes `biomass × concentration × recovery`, bounded by declared processing capacity. The automated search crosses recovery-derived supply levels with processing-capacity scenarios, displays every tested combination, and saves the assumptions and concentration citation. A blank processing-capacity input explicitly uses nominal recovered mass as an assumed reference bound. No concentration is guessed from the species or image.

The outputs are conditional **mg per batch scenario estimates**. They do not establish measured yield, genetic effects, compound presence in the selected part, purity or dosing. C4 passes the exact compound structure to Processes 5–6; physical availability remains unverified. The comparison engine does not silently create material-balance plans without batch inputs. Changing the upstream profile or discovery clears affected plans.

### Evidence-assisted species review

Process 1 now runs its own transient YOLO leaf localisation and compares up to three crops, including original background context, with the whole-photo ResNet18 result. These crops do not read or change Process 2 masks. Weak scores, ambiguous scientific-name mappings, missing crops, or disagreement withhold a primary suggestion. Raw model scores remain visible and uncalibrated.

Identity retrieval uses an exact-species-filtered TF-IDF index over 38 locally cached GBIF species-name records and the existing curated part-specific reference-image links. A fixed-template synthesis cites retrieved fields; no generative LLM is used. Taxonomic matches do not authenticate training images or specimens. Disease and medicinal-use text never influence image ranking. Non-leaf parts support researcher-supplied name retrieval, not automatic species recognition.

The exploratory 40-image source-matched audit matched 34 dataset labels with the baseline model; only 2 images met the strict suggestion rule, and 38 were withheld. This is not a claim of improved general accuracy. Dataset labels are not independently authenticated botanical species. Results, input hashes and limits are retained in `models/identity-review/evaluation.json`, also returned by `/api/vision/evaluation`. Reproduce with `python scripts/evaluate_identity_review.py`. An independent field dataset, unknown-species evaluation and trained non-leaf species models are still needed.


### Species models trained by photographed plant part

The new models classify **species**, not organ categories, visual condition or chemical quality. They use frozen ResNet18 image features with a separately fitted species head for each supported part. Dataset names, actual training/validation/test counts, supported scientific names, head/backbone checksums and held-out metrics are stored in `models/part-species/<part>/evaluation.json`. The original grouped source records are retained in `splits.json`; `scripts/train_part_species.py` reproduces head fitting from these manifests. JSON manifests contain local source-image paths that must be remapped when reproducing on another computer.

Source data and curation decisions are documented in `data/reference/species-training-sources.json`. Bark images split by physical tree ID. Other source sets use connected perceptual-hash groups before splitting; those groups reduce near-duplicate leakage but cannot establish independent physical plants. Only raw author photographs are used; augmented copies do not count as new data. Hyperparameter and temperature selection use validation, with a separate held-out test. Small per-species supports, source-specific backgrounds and unknown species limit interpretation.

Process 1 routes non-leaf photos to their own trained head and shows its limited species list. Unfamiliar photos, weak class evidence and names outside that list remain review cases. The five-species medicinal leaf head is an additional bounded check alongside the existing broader leaf suggestions; it cannot reject species outside its five-name training list. Process 2 remains responsible for specimen localization and visible-condition review; species predictions do not authenticate plant material or determine chemical composition.



Active plant-part options are limited to leaves, root, bark, seed, flower and fruit. Removed options are rejected by the API and cannot start new processing runs. Existing cases and historical model/dataset provenance are retained; update an old case in Process 1 before continuing it.


## Combination workflow

Save targets for two or more distinct structures from the same case in Process 5.
Retrieve exact activity evidence there before shortlisting to include it in the counts.
Run ADMET for those structures in Process 6, select ingredients and save the screen.
Optional expansion sends public compound and target identifiers to external databases and returns
up to 100 direct Open Targets associations per mapped human target. Location fields may
be empty. Counts describe coverage of individual ingredients, including potentially
weak activity records. They cannot establish a direction of effect or mixture benefit.

Process 7 stores a hypothetical form, optional disease association, researcher site
and abstract mass balance. Each retained amount equals input × share × (1 − loss)
using fractional shares and uniform fractional loss. No dosage or compatibility
is inferred. Saving another screen resets the current batch. Changes to saved
ADMET inputs invalidate the screen and batch. Previous snapshots remain in history.


## From a saved blend to the final report

Open the C7 case and choose **Continue to nonclinical simulation**. Each run records
the input revision and assumptions. Changing an earlier stage archives dependent
outputs in case history. Export JSON to inspect previous scenarios.

- **C8** uses the C7 ingredient shares to weight hypothetical signal inputs in
  arbitrary units. Two independent normal group means give a contrast standard
  deviation of SD × sqrt(2 / replicates). A common set of 5,000 draws compares three
  additive shifts. The intervals are central simulated ranges. No pharmacokinetic
  translation or inference of synergy is performed.
- **C9** compares 75%, 100% and 125% enrollment with upward rounding. Each phase
  uses 5,000 independent virtual cohorts per design and random independent dropout.
  Phase I counts event records. Phases II and III compare binary response rates in
  two arms. Frequencies exclude empty-arm draws. Human assumptions are entered
  separately from C8. The exact Pareto comparison minimizes enrollment, cost,
  sequential recruitment time and the central Phase III range width under budget.
  This small finite comparison does not implement evolutionary NSGA-II search.
- **C10** combines the selected design, C6 ingredient flags, review records,
  evidence gaps and optional synthetic monitoring counts. The alert rule is
  inclusive. Zero observations mean missing data. A new review reopens C10.
  Hold status is retained regardless of the counts. Open the report for print
  or download the case history. This is a research checklist with no jurisdictional
  certification or patient surveillance.

Run the connected scenario tests with `.venv/Scripts/python.exe -m pytest tests/test_studies.py`.

## Anatomy and share sensitivity

C6 online searches retain the relevant Open Targets disease ancestor labels.
For older data, data/reference/anatomy-ancestors.json contains a partial public
ontology snapshot keyed by disease ID. Source and retrieval date are recorded
in the file. Explicit locations and referenced sites take precedence over
indirect locations, exact matches to anatomical ontology categories and broad
system labels. A broad category does not establish organ exposure.

C7 offers a read-only preview. C10 and the report use saved shares. Among
conditions linked to all ingredients with complete numeric scores, each
ingredient contributes its best recorded target association. The research
index is the geometric mean weighted by normalized mass shares, compared with
equal weighting. Zero remains zero. Missing scores do not count as zeros.
Ties use the minimum score, name and ID. Rankings include unmapped conditions.
The index describes sensitivity to a modeling choice and cannot estimate
therapeutic efficacy, potency, organ delivery or synergy.

## Step 7 • disease-specific NSGA-II search

Select a fully scored condition under All ingredients. The preview runs
pymoo NSGA-II (seed 42, 60 generations, population at least 64) with
one whole percent reserved per ingredient and largest-remainder rounding.
It maximizes the existing association index while minimizing the largest
share. The displayed trade-offs are nondominated among evaluated splits.
The balanced scenario minimizes the maximum of the normalized losses
relative to both objective extremes. Ties favor a smaller largest share.
Two-ingredient searches are checked against all 99 allocations. Searches
with more ingredients are approximate. If links or numeric scores are
missing or there is no informative contrast, the search abstains.
No dose, synergy, mixture safety, exposure or clinical response is modeled.
Selecting a condition in Step 7 applies its available NSGA-II shares to a draft.
Manual edits override the split. Reset draft restores the saved formulation or initial defaults.
Save C7 only to customize Steps 8-10. Save & run through Step 10 commits four revisions
together or rolls back all four on failure. This simulation assumes zero ingredient signals,
30% response in both arms, the Base design and no monitoring records. Previous results
remain in case history. The report identifies the selected condition and formulation.
