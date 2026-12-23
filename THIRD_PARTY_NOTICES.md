# Attribution and reuse

## COBRApy

- Repository and license: https://github.com/opencobra/cobrapy (LGPL-2.0-or-later).
- BIO-GEN uses the unmodified PyPI package `cobra==0.30.0` and its GLPK solver for flux balance analysis and gene knockout simulation.
- Cite: Ebrahim et al., *COBRApy: COnstraints-Based Reconstruction and Analysis for Python*, 2013. https://doi.org/10.1186/1752-0509-7-74
- The reduced Tulsi pathway and hypothetical capacities are BIO-GEN model assumptions. The experimental evidence is linked separately in the interface and exported reports.

## Ayur-Ai

- Repository: https://github.com/Jitheswar/Ayur-Ai
- Snapshot: `7f2ef089ea4d7a3da6b5cd7e29bb3d478ddab1f8`
- Copyright (c) 2026 Jitheswar; MIT.
- Full notice preserved at `vendor/ayur-ai/LICENSE`.
- BIO-GEN imports the original knowledge base, TF-IDF retriever, inference transforms, model architecture and checkpoint utilities. The original knowledge text is educational and is not independently validated medical evidence. It is not used to generate treatment recommendations.
- Upstream source is retained unmodified. BIO-GEN's interface, adapters, persistence and training orchestration are separately implemented in this project.

## IMPPAT2 analysis code

- Repository: https://github.com/asamallab/IMPPAT2
- Snapshot: `edb740833b7330b1d8a8f5ffd5a1674e5e175b9b`
- MIT; full notice preserved at `vendor/imppat2/LICENSE.md`.
- Original `CODES/MolecularProperties.py` is invoked without modification. BIO-GEN adds validation, per-case structure deduplication, interactive filters, reports and additional RDKit QED annotations.
- Cite: Vivek-Ananth et al., *IMPPAT 2.0: an enhanced and expanded phytochemical atlas of Indian medicinal plants*, ACS Omega 8(9):8827–8845, 2023. https://doi.org/10.1021/acsomega.3c00156
- The IMPPAT database is **not bundled**. The MIT code license does not grant unrestricted rights to database contents. The current website lists separate database terms at https://cb.imsc.res.in/imppat/download .

## PlantCV

- Repository: https://github.com/danforthcenter/plantcv
- Installed version: 4.11.3; MPL-2.0. Installed as an unmodified dependency in `.venv`.
- Source and license: https://github.com/danforthcenter/plantcv/blob/main/LICENSE
- Used directly for binary saturation thresholding, small-object removal and colour observations. BIO-GEN adds image-quality checks, a green-anchored OpenCV GrabCut mask and case records.
- Relevant publications: https://plantcv.danforthcenter.org/#plantcv-publications

## Training images and example image

- Dataset original credit: B R, Pushpa; Rani, Shobha (2023), *Indian Medicinal Leaves Image Datasets*, Mendeley Data V3. https://doi.org/10.17632/748f8jkphb.3
- Downloaded mirror: https://www.kaggle.com/datasets/warcoder/indian-medicinal-plant-image-dataset
- The mirror declares CC BY 4.0: https://creativecommons.org/licenses/by/4.0/
- The downloaded archive contains 5,945 images in 40 labelled folders. This measured content differs from the mirror's 80-variety description. Do not report 80 trained classes.
- `static/demo-tulsi.jpg` is the unmodified archive image `Medicinal plant dataset/Tulasi/261.jpg`. Its dataset label is not an independently verified botanical identification.
- The model uses torchvision's public ImageNet ResNet18 backbone weights, with a BIO-GEN-trained classification head. This does not grant rights beyond the underlying component/data terms.

## Molecular references

- Structure source: NCBI PubChem PUG REST; raw response in `data/reference/pubchem-response.json` and per-compound structure links retained in the catalog.
- Eugenol CID 3314; rosmarinic acid CID 5281792; ursolic acid CID 64945; apigenin CID 5280443; linalool CID 6549.
- Tulsi eugenol/rosmarinic-acid evidence: https://pubmed.ncbi.nlm.nih.gov/42064634/ . Other starter associations are explicitly review-reported: https://pmc.ncbi.nlm.nih.gov/articles/PMC11521583/ .
- Records are independently curated demonstration facts and links, not an IMPPAT export. No full article text is bundled. Revisit primary methods and species/part matching before scientific use.

## Other dependencies

RDKit, OpenCV, PyTorch, torchvision, scikit-learn, FastAPI and their dependencies retain their own licenses and notices. Exact installed versions are recorded in `requirements-lock.txt`. Redistributing a packaged environment requires retaining the relevant dependency notices.

The BIO-GEN project must acknowledge reused components in its proposal and demonstration. Renaming an upstream model or interface does not make that upstream work the team's original contribution.

## LOTUS full occurrence release

The LOTUS Initiative, frozen export 2026-04-13, Zenodo record 19360665: https://doi.org/10.5281/zenodo.19360665 . Cite Rutz et al., The LOTUS initiative for open knowledge management in natural products research, eLife 2022: https://doi.org/10.7554/eLife.70780 . This downloaded release declares CC BY 4.0 in its Zenodo metadata. Full release metadata, file checksums, organism associations and source references are preserved under data/reference/lotus/. Species-level records do not establish plant-part or specimen-level presence.

## COCONUT lookup fallback

Public organism search and exact-taxonomic annotations from COCONUT: https://coconut.naturalproducts.net/ . Each cached result retains its compound URL, source timestamp and JSON-LD license annotation. Compound-level database citations are not automatically treated as evidence of that compound in a particular plant part. Consult the original linked database record and contributing collection terms before scientific use or redistribution.

## ChEMBL multitask target prediction (Process 5)

Process 5 runs the upstream ChEMBL 36 ONNX model locally using RDKit and CPU ONNX Runtime.
Source: https://github.com/chembl/chembl_multitask_model/tree/872a38a6457364dd2478168a991fb1a7be0c811f
The upstream MIT notice, artifact hashes, and target metadata provenance are in models/chembl36/.
ChEMBL supplies the underlying bioactivity data and target metadata under CC BY-SA 3.0.
See https://www.ebi.ac.uk/chembl/ and https://creativecommons.org/licenses/by-sa/3.0/.
BIO-GEN adds case selection, result persistence and presentation. Model outputs are
target-activity hypotheses requiring experimental and disease-specific evidence.

## ADMET-AI (Process 6)

BIO-GEN runs ADMET-AI 2.0.0 and its pretrained Chemprop ensembles locally.
Source: https://github.com/swansonk14/admet_ai/tree/v_2.0.0 (MIT).
Method: https://doi.org/10.1093/bioinformatics/btae416.
ADMET dataset definitions and attribution links come from the installed package.
BIO-GEN adds shortlist selection, versioned results, range checks, and endpoint summaries.


## GenYOLO-Leaf and Ultralytics (Processes 1–2)

The published YOLO11n-seg checkpoint from GenYOLO-Leaf runs locally to locate and segment leaf instances.
Source and pretrained release: https://github.com/aaslihanyildirim/GenYOLO-Leaf
Paper: https://doi.org/10.1007/s00371-025-04351-4
Repository BSD-3-Clause notice, checkpoint URL and SHA-256 are in models/yolo/.
Ultralytics is pinned in requirements.txt and is distributed under AGPL-3.0. See https://github.com/ultralytics/ultralytics/blob/main/LICENSE.
BIO-GEN adds region selection, case revisions, source-linked crops, and selected-mask visual checks.
The separate ResNet18 model supplies species suggestions. The leaf checkpoint has no root, bark, seed, flower, fruit, rhizome, disease, or species classification head.


## YOLOE plant-part localization
YOLOE-26s-seg is supplied by Ultralytics under AGPL-3.0 (https://github.com/ultralytics/ultralytics/blob/main/LICENSE). Official weights: https://github.com/ultralytics/assets/releases/download/v8.4.0/yoloe-26s-seg.pt . See `models/yolo/parts-provenance.json` for hashes and prompts. BIO-GEN supplies fixed text embeddings for experimental localization; these are not a newly trained botanical model. MobileCLIP2-B (https://github.com/apple/ml-mobileclip) was used once to encode the prompts. The encoder is not required for application inference. The one-time tokenizer dependency was ultralytics/CLIP commit `7ffa84b3bfa40c42ecc1c77147a855e69cb2dd40` (MIT).


## Labeled plant-part data and supervised organ model
- Manual herbarium annotations: Younis, Schmidt and Dressler (2020), https://doi.org/10.1594/PANGAEA.920895 , CC BY 4.0. Only the human-reviewed `Annotations` subset is used; predicted `Detections` are not treated as ground truth.
- PlantOrgans: https://huggingface.co/datasets/farmaieu/plantorgans , CDLA-Permissive-2.0. A fixed validation-mask audit subset is recorded locally with original hashes.
- UPerNet-Swin model: https://huggingface.co/farmaieu/upernet-swin-small-finetuned-plantorgans , revision `24ae109046ac3f7317a0296cef8ad811959f184e`, model card MIT. Local preprocessing and checkpoint hashes are in `models/plant-organs/provenance.json`.
- BarkNet 1.0: https://zenodo.org/records/11508014 , MIT per release metadata; PID, ERB and PEG subsets only. Physical tree IDs are used as grouping identifiers.
- Turmeric: Siam et al. (2025), https://doi.org/10.17632/g46dvrcvwn.2 , CC BY 4.0. Raw 1,063-image mirror: https://huggingface.co/datasets/Project-AgML/turmeric_disease_classification . Augmented images are excluded from the train/test splitting process.
- Chinese-Herbs-98 includes resin classes but requires author access for the full noncommercial dataset. It is catalogued as a gap, not imported or used for training.
- Transformers: Apache-2.0, https://github.com/huggingface/transformers .


## Per-part species classification datasets
- TPC-268: https://github.com/tiny-smart/TPC-268 and https://huggingface.co/datasets/jinyu-xu/TPC-268 . The author LICENSE states CC BY-NC 4.0; the mirror card states CC BY-NC-SA 4.0. Preserve both notices; this use is for noncommercial graduation research. Only source/taxonomy-consistent plant images are selected.
- BarkNet 1.0: https://zenodo.org/records/11508014 . The species head uses PID/Pinus rigida and PEG/Populus grandidentata with disjoint physical tree IDs. See the earlier BarkNet notice and source metadata.
- Curcuma rhizome photographs: https://doi.org/10.6084/m9.figshare.19561213.v1 ; linked method https://doi.org/10.7717/peerj-cs.1168 . The retrieved dataset metadata does not specify a licence; source photographs remain local and are not redistributed with the project.
- Raw medicinal leaves: https://doi.org/10.17632/fj93rrfv2y.2 ; mirror https://huggingface.co/datasets/Project-AgML/medicinal_leaf_species_classification . CC BY 4.0. Only raw originals are used; the ambiguous mint category is excluded. Five exact author-labelled species remain.
These datasets train bounded species heads on frozen ResNet18 features, independently of the organ-localization and specimen-condition models. Per-head source attribution and split records accompany the trained artifacts. Latex remains untrained. Resin includes one supported resin species and an explicitly out-of-scope gum comparison, not general resin-species coverage.

## 3D anatomy
BodyParts3D, (c) The Database Center for Life Science licensed under [CC Attribution-Share Alike 2.1 Japan](https://creativecommons.org/licenses/by-sa/2.1/jp/).
See [source IDs and modifications](static/atlas/LICENSE.txt) for the adapted meshes, distributed under the same license.
Three.js r160 and OrbitControls (local import adjusted), [MIT](static/three-license.txt).

## Restored validation fixtures

- `tests/fixtures/leaf-231.jpg` is an unchanged copy of Curry Leaf (10).jpg,
  Md Mafiul Hasan Matin Mafi, Md. Sefatullah, Md Shariar Kabir and Haifa Binte Habib,
  [Medicinal Plant Identification Dataset, version 2](https://doi.org/10.17632/fj93rrfv2y.2),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The original photo
  hash is recorded in `models/photo-identity/splits.json`.
- [PlantOrgans](https://huggingface.co/datasets/farmaieu/plantorgans) by farmaieu,
  [CDLA-Permissive-2.0](https://cdla.dev/permissive-2-0/). Setup retrieves the
  20 validation pairs listed in `data/reference/plantorgans-validation.json` and
  resizes them locally to 512 by 512. This reconstructed subset is for regression
  checks. The exact historical evaluation sample list was unavailable.
