from typing import Literal
import csv
import html
import io
import json
import re
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field
from typing import Annotated

from . import anatomy_context, disease_context, studies, combination, condition_screening, photo_identity, part_species, identity, candidates, chemistry, molecular, molecular_evidence, part_profiles, production, profiling, quality, safety, safety_evidence, store, vision, turmeric_quality
from . import llm_review
from .settings import DATA, ROOT

app = FastAPI(title='BIO-GEN', description='Processes 1–10 research proof of concept', version='0.1.0')
app.include_router(studies.router)
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
(DATA / 'images').mkdir(exist_ok=True)


@app.middleware('http')
async def supported_case_part(request, call_next):
    match = re.fullmatch(r'/api/cases/([a-f0-9]{32})/([^/]+)', request.url.path)
    if match and request.method == 'POST' and match[2] not in {'profile', 'identify', 'image', 'reviews', 'evidence-draft'}:
        try:
            case = store.get(match[1])
        except KeyError:
            case = None
        part = (case or {}).get('profile', {}).get('plant_part')
        if part and part_profiles.normalize_part(part) not in part_profiles.PART_TERMS:
            from fastapi.responses import JSONResponse
            return JSONResponse({'detail': 'This case uses a removed plant part. Select a supported part in Process 1 before continuing.'}, status_code=422)
    return await call_next(request)


@app.exception_handler(KeyError)
async def missing(_, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse({'detail': str(exc)}, status_code=404)


@app.exception_handler(ValueError)
async def invalid(_, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse({'detail': str(exc)}, status_code=409)


class Revision(BaseModel):
    revision: int = Field(ge=0)


PhotoCoordinate = Annotated[float, Field(ge=0, le=1)]


class VisionRequest(Revision):
    plant_part: str | None = Field(default=None, max_length=60)
    threshold: float = Field(default=.25, ge=.1, le=.9)
    method: str = Field(default='auto', pattern='^(auto|background|guided)$')
    box: list[PhotoCoordinate] | None = Field(default=None, min_length=4, max_length=4)


class VisionSelectionRequest(Revision):
    leaf_id: int | None = Field(default=None, ge=1, le=50)
    confirm_region: bool = False


class QualityRequest(Revision):
    outline: list[tuple[PhotoCoordinate, PhotoCoordinate]] | None = Field(default=None, min_length=3, max_length=80)
    observations: dict[str, str] = Field(default_factory=dict)


class ProductionWhatIf(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    low_supply: float = Field(ge=0, le=100)
    nominal_supply: float = Field(ge=0, le=100)
    high_supply: float = Field(ge=0, le=100)
    reaction_capacity: float = Field(ge=0, le=100)


class BatchPlanningInputs(BaseModel):
    biomass_g: float = Field(gt=0, le=1_000_000, allow_inf_nan=False)
    concentration_mg_g: float = Field(gt=0, le=1000, allow_inf_nan=False)
    recovery_low: float = Field(ge=0, le=1, allow_inf_nan=False)
    recovery_nominal: float = Field(gt=0, le=1, allow_inf_nan=False)
    recovery_high: float = Field(ge=0, le=1, allow_inf_nan=False)
    processing_capacity_mg: float | None = Field(default=None, gt=0, le=1_000_000_000, allow_inf_nan=False)
    concentration_basis: str = Field(default='assumed', pattern='^(assumed|literature|measured)$')
    reference_url: str = Field(default='',max_length=1000)


class ProductionRequest(Revision):
    compound: str = Field(default='eugenol', max_length=60)
    what_if: ProductionWhatIf | None = None
    automatic: bool = False
    planning: BatchPlanningInputs | None = None


class MolecularRequest(Revision):
    compound_index: int = Field(ge=0)
    human_only: bool = True


TargetID = Annotated[str, Field(pattern=r'^CHEMBL\d+$', max_length=24)]


class MolecularEvidenceRequest(Revision):
    target_id: TargetID


class SafetyShortlistRequest(Revision):
    target_ids: list[TargetID] = Field(max_length=10)


class ADMETRequest(Revision):
    compound_smiles: str = Field(min_length=1, max_length=20000)


class ADMETEvidenceRequest(ADMETRequest):
    endpoint: str = Field(min_length=1, max_length=80)


class ADMETEvidenceReview(ADMETEvidenceRequest):
    reviewer: str = Field(min_length=2, max_length=120)
    outcome: str = Field(pattern=r'^(measured|conflicting|insufficient)$')
    notes: str = Field(min_length=5, max_length=2000)
    citation_url: str = Field(default='', max_length=1000)


class CandidateComparisonRequest(Revision):
    target_id: TargetID
    evidence_objective: bool = False


class CandidateSelectionRequest(ADMETRequest):
    comparison_revision: int = Field(ge=0)
    reason: str = Field(default='', max_length=2000)


class RenameCase(Revision):
    title: str = Field(min_length=1, max_length=180)


class Identify(Revision):
    photo_first: bool = False
    plant_part: str | None = Field(default=None, max_length=60)
    whole_image: bool = False
    species_hint: str = Field(default='',max_length=160)


class Profile(Revision):
    scientific_name: str = Field(min_length=3, max_length=160)
    plant_part: str = Field(min_length=2, max_length=60)
    target_disease: str = Field(min_length=2, max_length=250)
    collection_notes: str = Field(default='', max_length=4000)
    identity_basis: str = Field(default='', max_length=500)
    researcher: str = Field(min_length=2, max_length=160)
    source_url: str = Field(default='', max_length=2000)


class Filters(Revision):
    refresh_external: bool = False
    apply_property_filters: bool = False
    include_part_unverified: bool = True
    max_mw: float = Field(default=750, ge=50, le=3000)
    max_logp: float = Field(default=7, ge=-10, le=20)
    min_qed: float = Field(default=0, ge=0, le=1)


class Review(Revision):
    reviewer: str = Field(min_length=2, max_length=160)
    role: str = Field(min_length=2, max_length=100)
    outcome: str = Field(pattern='^(evidence_supported|explicit_assumption|unresolved)$')
    note: str = Field(min_length=10, max_length=5000)
    source_url: str = Field(default='', max_length=2000)


@app.get('/', response_class=HTMLResponse)
def index():
    return (ROOT / 'static/index.html').read_text(encoding='utf-8')


@app.get('/api/status')
def status():
    import importlib.metadata as md
    return {'application': 'BIO-GEN', 'plant_parts':list(part_profiles.PART_TERMS), 'photo_identity':photo_identity.status(), 'condition_screening':condition_screening.status(), 'vision': vision.status(), 'model': profiling.model_status(), 'species_models':part_species.status(), 'plants': len(profiling.knowledge().plants),
            'components': {x: md.version(x) for x in ['plantcv', 'rdkit', 'fastapi']},
            'scope': 'Processes 1–10', 'case_count': store.case_count(), 'llm_review': llm_review.provider_status(),
            'compound_database': __import__('biogen.plant_compounds', fromlist=['status']).status()}


@app.get('/api/plants')
def plants(q: str = ''):
    return profiling.plants(q[:500])


@app.get('/api/plant-options')
def plant_options():
    from .plant_catalog import options
    return options()


@app.get('/api/plant-part-references')
def plant_part_references(scientific_name: str = '', plant_part: str = 'leaves', target_disease: str = ''):
    from .plant_catalog import profile_identity
    identity = profile_identity(scientific_name[:160])
    if part_profiles.normalize_part(plant_part) not in part_profiles.PART_TERMS:
        raise HTTPException(422, 'Choose a supported plant part.')
    return part_profiles.references(identity['scientific_name'], plant_part[:60], target_disease[:250])


@app.get('/api/cases')
def cases():
    return store.case_summaries()


@app.post('/api/cases')
def create_case(title: str = Form('New research case')):
    return store.create({'title': title[:180]})


@app.get('/api/cases/{case_id}')
def get_case(case_id: str):
    case = store.get(case_id)
    for row in (case.get('combination') or {}).get('diseases', []):
        anatomy_context.enrich(row)
    return case


@app.patch('/api/cases/{case_id}')
def rename_case(case_id: str, body: RenameCase):
    title = body.title.strip()
    if not title:
        raise HTTPException(422, 'Enter a case title.')
    case = store.get(case_id)
    profile = dict(case['profile'], title=title)
    return store.update(case_id, body.revision, {'profile': profile}, 'Case renamed')


@app.delete('/api/cases/{case_id}')
def delete_case(case_id: str, revision: int):
    filenames = store.delete(case_id, revision)
    cleanup_pending = False
    for filename in filenames:
        if not re.fullmatch(r'[a-f0-9]{32}(?:-overlay)?\.(?:jpg|png)', filename):
            continue
        try:
            (DATA / 'images' / filename).unlink(missing_ok=True)
        except OSError:
            cleanup_pending = True
    return {'deleted': case_id, 'image_cleanup_pending': cleanup_pending}


@app.get('/api/cases/{case_id}/history')
def history(case_id: str):
    store.get(case_id)
    return store.history(case_id)


@app.post('/api/cases/{case_id}/image')
async def upload(case_id: str, revision: int = Form(...), file: UploadFile = File(...)):
    store.get(case_id)
    content = await file.read(12 * 1024 * 1024 + 1)
    if len(content) > 12 * 1024 * 1024:
        raise HTTPException(413, 'Maximum image size is 12 MB.')
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.width * image.height > 25_000_000:
                raise HTTPException(413, 'Image exceeds 25 megapixels.')
            image = ImageOps.exif_transpose(image).convert('RGB')
            image.load()
            name = uuid.uuid4().hex + '.jpg'
            image.save(DATA / 'images' / name, quality=92)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, 'Please upload a readable JPG, PNG, or WebP image.')
    old = store.get(case_id)
    profile = dict(old['profile'], image=name)
    # Identity confirmation refers to the specimen/image: replacing it requires reconfirmation.
    profile.pop('confirmed', None)
    return store.update(case_id, revision, {'profile': profile, 'stage': 'C0', 'prediction': None, 'identity_review': None, 'vision': None,
                        'quality': None, 'discovery': None, 'production': None, 'production_runs': {}, 'production_branches': [], 'production_searches': {}, 'molecular_prediction': None, 'safety_shortlist': {}, 'admet_runs': {}, 'formulation_input': None, 'candidate_comparison': None, 'candidate_selection': None}, 'Specimen image uploaded; downstream results reset')


@app.get('/api/images/{filename}')
def image(filename: str):
    if not re.fullmatch(r'[a-f0-9]{32}(?:-overlay)?\.(?:jpg|png)', filename):
        raise HTTPException(404)
    path = DATA / 'images' / filename
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


def image_region_reset(case):
    return dict(quality=None, discovery=None, production=None,
                production_runs={}, production_branches=[], production_searches={},
                molecular_prediction=None, safety_shortlist={}, admet_runs={}, formulation_input=None,
                candidate_comparison=None, candidate_selection=None,
                stage='C1' if case['profile'].get('confirmed') else 'C0')


@app.get('/api/vision/evaluation')
def vision_evaluation():
    from .settings import MODELS
    results={}
    for name in ['plant-organs','organ-check','turmeric-quality','identity-review','photo-identity','condition-screening']:
        path=MODELS/name/'evaluation.json'
        if path.is_file():
            results[name]=json.loads(path.read_text(encoding='utf-8'))
    results['part-species']={part:part_species.metadata(part) for part in part_profiles.PART_TERMS if part_species.ready(part)}
    return results


@app.get('/api/species-models')
def species_models():
    return part_species.status()


@app.post('/api/cases/{case_id}/vision')
def detect_leaves(case_id: str, body: VisionRequest):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'This case changed. Reload before detecting leaves.')
    part = part_profiles.normalize_part(body.plant_part or case['profile'].get('plant_part') or 'leaves')
    if part not in part_profiles.PART_TERMS:
        raise HTTPException(422, 'Choose a supported plant part.')
    if not case['profile'].get('confirmed'):
        raise HTTPException(422, 'Save the plant profile in Process 1 before detecting specimen regions in Process 2.')
    if part != part_profiles.normalize_part(case['profile'].get('plant_part') or 'leaves'):
        raise HTTPException(422, 'Change the plant part in Process 1 before running Process 2.')
    if not case['profile'].get('image'):
        raise HTTPException(422, 'Upload a specimen photo first.')
    if body.method == 'guided' and not body.box:
        raise HTTPException(422, 'Select a specimen area first.')
    try:
        result = vision.detect(DATA / 'images' / case['profile']['image'], DATA / 'images', body.threshold, part, method=body.method, box=body.box)
    except (OSError, RuntimeError, ImportError) as exc:
        raise HTTPException(503, 'The specimen detector could not run. Check the model files and dependencies; you can outline the specimen in Process 2.') from exc
    changes = image_region_reset(case) if vision.selected(case) else {}
    try:
        return store.update(case_id, body.revision, {**changes, 'vision': result},
                            f'Specimen detection saved: {len(result["leaves"])} regions')
    except Exception:
        for name in vision.artifact_files(result):
            (DATA / 'images' / name).unlink(missing_ok=True)
        raise


@app.post('/api/cases/{case_id}/vision-selection')
def select_leaf(case_id: str, body: VisionSelectionRequest):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'This case changed. Reload before choosing a leaf.')
    if not case['profile'].get('confirmed'):
        raise HTTPException(422, 'Save the plant profile in Process 1 before selecting specimen regions.')
    result = case.get('vision')
    if not result or result.get('image') != case['profile'].get('image') or result.get('plant_part', 'leaves') != part_profiles.normalize_part(case['profile'].get('plant_part') or 'leaves'):
        raise HTTPException(422, 'Detect regions in the current specimen photo first.')
    if body.leaf_id is not None and not any(row['id'] == body.leaf_id for row in result['leaves']):
        raise HTTPException(422, 'Choose one of the detected specimen regions.')
    if body.confirm_region and body.leaf_id is None:
        raise HTTPException(422, 'Select a visible specimen region before confirming it.')
    confirmed_id = body.leaf_id if body.confirm_region else (result.get('confirmed_id') if result.get('selected_id') == body.leaf_id else None)
    if result.get('selected_id') == body.leaf_id and result.get('confirmed_id') == confirmed_id:
        return case
    return store.update(case_id, body.revision,
                        {**image_region_reset(case), 'vision': dict(result, selected_id=body.leaf_id, confirmed_id=confirmed_id, region_reviewed_at=store.now() if body.confirm_region else None)},
                        'Target specimen region selected for image analysis' if body.leaf_id else 'Whole-photo analysis selected')


@app.post('/api/cases/{case_id}/identify')
def identify(case_id: str, body: Identify):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'This case changed. Reload before requesting a prediction.')
    selected_part = body.plant_part if body.plant_part is not None else case['profile'].get('plant_part', '')
    if (body.photo_first or not selected_part.strip()) and photo_identity.ready():
        if not case['profile'].get('image'):
            raise HTTPException(422, 'Upload a specimen photo first.')
        try:
            result=photo_identity.identify(DATA/'images'/case['profile']['image'])
        except (OSError,RuntimeError,ImportError) as exc:
            raise HTTPException(503, 'Photo identification could not run. Check the installed model files; no species was confirmed.') from exc
        return store.update(case_id,body.revision,{'prediction':result,'identity_review':None},'Photo-first plant species suggestions and supported parts recorded')
    if not selected_part.strip():
        return dict(case, identity_guidance={
            'mode': 'select_part',
            'message': 'Choose the plant part shown in the image before requesting a suggestion.',
        })
    if part_profiles.normalize_part(selected_part) not in part_profiles.PART_TERMS:
        raise HTTPException(422, 'Choose a supported plant part.')
    if part_profiles.normalize_part(selected_part) != 'leaves':
        part=part_profiles.normalize_part(selected_part)
        if part_species.ready(part):
            if not case['profile'].get('image'):
                raise HTTPException(422,'Upload a specimen photograph before requesting species suggestions.')
            result=part_species.identify(DATA/'images'/case['profile']['image'],part,body.species_hint.strip())
            saved=store.update(case_id,body.revision,{'prediction':result,'identity_review':None},f'{part} species-model prediction and cited evidence recorded')
            return dict(saved,identity_guidance=dict(mode='part_species_model',plant_part=part,message='Review the part-specific species suggestions and confirm the specimen independently.'))
        review=identity.reference_review(body.species_hint.strip() or case['profile'].get('scientific_name',''),part)
        saved=store.update(case_id,body.revision,{'prediction':None,'identity_review':review},'Part-specific identity references retrieved; image species model unavailable')
        return dict(saved,identity_guidance=dict(mode='reference_review',plant_part=part,message=review['message']))
    if not case['profile'].get('image'):
        raise HTTPException(422, 'Upload a leaf image first.')
    path = DATA / 'images' / case['profile']['image']
    if not profiling.has_green_tissue(path):
        if case.get('prediction'):
            case = store.update(case_id, body.revision, {'prediction': None}, 'Leaf suggestions withheld after image screening')
        return dict(case, identity_guidance={
            'mode': 'reference_review',
            'plant_part': 'leaves',
            'message': 'Too little green tissue for a leaf suggestion. Check the plant part and confirm the identity using a reference.',
        })
    # Fresh, transient identity crops are independent of saved Process 2 masks.
    result = identity.identify(path)
    return store.update(case_id, body.revision, {'prediction': result,'identity_review':None}, 'YOLO-assisted species and cited identity evidence review recorded')


@app.post('/api/cases/{case_id}/profile')
def confirm(case_id: str, body: Profile):
    case = store.get(case_id)
    data = body.model_dump(exclude={'revision'}, exclude_unset=True)
    data = {k: v.strip() for k, v in data.items()}
    if not all(data[x] for x in ['scientific_name', 'plant_part', 'target_disease', 'researcher']):
        raise HTTPException(422, 'Complete the species, plant part, target disease, and researcher fields.')
    from .plant_catalog import profile_identity
    data.update(profile_identity(data['scientific_name']))
    data['plant_part'] = part_profiles.normalize_part(data['plant_part'])
    if data['plant_part'] not in part_profiles.PART_TERMS:
        raise HTTPException(422, 'Choose a supported plant part.')
    if (case.get('prediction') or {}).get('photo_first') and data['plant_part'] not in photo_identity.supported_parts(data['scientific_name']):
        raise HTTPException(422, 'This species and plant part are not supported together. Choose a part offered for the identified species.')
    refs = part_profiles.references(data['scientific_name'], data['plant_part'], data['target_disease'])
    profile = dict(case['profile'], **data, confirmed=True, confirmed_at=store.now(),
                   part_references={key: refs[key] for key in ('images', 'studies')})
    changes = {'profile': profile, 'stage': 'C1', 'quality': None, 'discovery': None, 'production': None, 'production_runs': {}, 'production_branches': [], 'production_searches': {}, 'molecular_prediction': None, 'safety_shortlist': {}, 'admet_runs': {}, 'formulation_input': None, 'candidate_comparison': None, 'candidate_selection': None}
    if case.get('prediction') and not case['prediction'].get('photo_first') and case['prediction'].get('plant_part') != data['plant_part']:
        changes['prediction'] = None
    reviewed=case.get('identity_review') or {}
    if reviewed and (reviewed.get('plant_part') != data['plant_part'] or part_profiles.species_key(reviewed.get('species_hint','')) != part_profiles.species_key(data['scientific_name'])):
        changes['identity_review'] = None
    detection = case.get('vision')
    if detection and detection.get('plant_part', 'leaves') != data['plant_part']:
        changes['vision'] = None
    return store.update(case_id, body.revision, changes,
                        ('Plant profile saved; exact species unconfirmed' if not data['species_confirmed'] else 'Plant identity and disease context confirmed; downstream results reset'))


@app.post('/api/cases/{case_id}/quality')
def assess(case_id: str, body: QualityRequest):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'This case changed. Reload before measuring quality.')
    if not case['profile'].get('confirmed') or not case['profile'].get('image'):
        raise HTTPException(422, 'Confirm Process 1 and upload an image before running Process 2.')
    overlay = uuid.uuid4().hex + '-overlay.png'
    part = case['profile'].get('plant_part', 'leaves')
    part = part_profiles.normalize_part(part)
    checks = part_profiles.PART_CHECKS.get(part)
    if checks is None:
        raise HTTPException(422, 'Choose a supported plant part in Process 1.')
    if any(key not in checks or value not in ('clear', 'concern', 'not_assessed') for key, value in body.observations.items()):
        raise HTTPException(422, 'Use the review checks and options for the selected plant part.')
    detection = case.get('vision')
    generated = None
    detection_error = False
    if not body.outline:
        if not detection or detection.get('image') != case['profile']['image'] or detection.get('plant_part', 'leaves') != part:
            try:
                detection = vision.detect(DATA / 'images' / case['profile']['image'], DATA / 'images', plant_part=part)
                generated = detection
            except (OSError, RuntimeError, ImportError):
                detection = None
                detection_error = True
        if part == 'leaves' and detection and not detection.get('requires_confirmation') and detection.get('selected_id') is None and detection['leaves']:
            detection = dict(detection, selected_id=detection['leaves'][0]['id'], selection_method='largest_detected_leaf' if part == 'leaves' else 'largest_detected_specimen')
    leaf = vision.selected({**case, 'vision': detection}) if detection and not body.outline else None
    metadata = dict(id=leaf['id'], detector_score=leaf['score'], count=len(detection['leaves']),
                    selection_method=detection.get('selection_method', 'researcher_selected'),
                    crop=leaf['crop'], touches_frame=leaf['touches_frame'], model=detection['model'], organ_check=leaf.get('organ_check'), confirmed=part == 'leaves' or detection.get('confirmed_id') == leaf['id']) if leaf else None
    try:
        result = quality.analyse(DATA / 'images' / case['profile']['image'], DATA / 'images' / overlay,
                                 part, body.outline, DATA / 'images' / leaf['mask'] if leaf else None, metadata)
        result['vision_note'] = ('YOLO is unavailable; these results use the existing image checks.' if detection_error
                                 else 'No specimen region passed the detection threshold; draw an outline to measure the target area.'
                                 if detection and not detection['leaves'] and not body.outline else None)
        if detection and (part != 'leaves' or detection.get('requires_confirmation')) and detection['leaves'] and leaf is None and not body.outline:
            result['vision_note'] = 'Candidate regions are unverified. Confirm a mask that follows the visible specimen, or draw an outline. Unverified masks are not used for measurements.'
        try:
            result['visual_pattern'] = turmeric_quality.predict(DATA / 'images' / case['profile']['image'], case['profile'].get('scientific_name',''), part)
        except (OSError, RuntimeError, ImportError):
            result['visual_pattern'] = None
            result['pattern_note'] = 'The turmeric visual-pattern model is unavailable. Image measurements remain available.'
        if detection and detection.get('unavailable'):
            result['vision_note'] = 'No dataset-trained detector is available for this part. Draw an outline to measure the specimen region.'
        if part == 'leaves' and detection and detection.get('requires_confirmation') and not leaf and not body.outline:
            for key in ('foreground_percent', 'green_percent', 'yellow_brown_percent', 'dark_tissue_percent'):
                result['metrics'][key] = None
            result['overlay'] = None
            result['status'] = 'review_required'
            result['flags'].append(dict(code='unconfirmed_foreground', critical=True, message='Confirm the proposed specimen mask before interpreting tissue measurements.'))
        try:
            result['condition_screening']=condition_screening.screen(DATA/'images'/case['profile']['image'],case['profile'].get('scientific_name',''),part,result['flags'])
        except (OSError,RuntimeError,ImportError,ValueError):
            result['condition_screening']=dict(status='unknown',species=case['profile'].get('scientific_name',''),part=part,label=None,score=None,predictions=[],fully_healthy_confirmed=False,message='Condition screening could not run. Disease status remains unknown.')
        screening=result['condition_screening']
        if screening['status'] in {'unknown','disease_suspected'}:
            result['flags'].append(dict(code='condition_unknown' if screening['status']=='unknown' else 'condition_suspected',critical=False,message=screening['message']))
        result['review_checks'] = checks
        previous = case.get('quality') or {}
        saved_observations = previous.get('observations', {}) if previous.get('plant_part') == part else {}
        result['observations'] = {key: body.observations.get(key, saved_observations.get(key, 'not_assessed')) for key in checks}
        for key, value in result['observations'].items():
            if value == 'concern':
                result['flags'].append(dict(code='researcher_concern', critical=False, message='Researcher review: ' + key))
        pending = sum(value == 'not_assessed' for value in result['observations'].values())
        if pending:
            result['flags'].append(dict(code='review_pending', critical=False, message=f'{pending} specimen-condition checks still need researcher review.'))
        result['status'] = 'review_required' if result['flags'] else 'visual_checks_passed'
        return store.update(case_id, body.revision, {
            **image_region_reset(case), 'prediction': case.get('prediction'), 'vision': detection, 'quality': result, 'stage': 'C2'},
            'Specimen photo quality analysis completed')
    except Exception as exc:
        for name in vision.artifact_files(generated) | {overlay}:
            (DATA / 'images' / name).unlink(missing_ok=True)
        if isinstance(exc, ValueError) and not str(exc).startswith('This case changed'):
            raise HTTPException(422, str(exc)) from exc
        raise



@app.post('/api/cases/{case_id}/discovery')
def discover(case_id: str, body: Filters):
    case = store.get(case_id)
    if not case.get('quality') or not case['profile'].get('confirmed'):
        raise HTTPException(422, 'Complete Processes 1 and 2 before candidate discovery.')
    if case['profile'].get('species_confirmed') is False or not case['profile'].get('scientific_name'):
        raise HTTPException(422, 'This case is saved with a training label only. Image-quality testing is available; confirm an exact scientific species in Process 1 before compound discovery.')
    if not quality.current_for_part(case['quality'], case['profile'].get('plant_part')):
        raise HTTPException(422, 'Rerun Process 2 with the checks for this plant part before continuing.')
    result = chemistry.discover(case['profile']['scientific_name'], case['profile']['plant_part'],
                                **body.model_dump(exclude={'revision'}))
    result['recommendations_held'] = any(f['critical'] for f in case['quality']['flags'])
    return store.update(case_id, body.revision, {'discovery': result, 'production': None, 'production_runs': {}, 'production_branches': [], 'production_searches': {}, 'molecular_prediction': None, 'safety_shortlist': {}, 'admet_runs': {}, 'formulation_input': None, 'candidate_comparison': None, 'candidate_selection': None, 'stage': 'C3'}, 'Phytochemical evidence retrieved and molecular descriptors calculated')


@app.get('/api/cases/{case_id}/production')
def production_options(case_id: str):
    models = production.catalog(store.get(case_id))
    default=next((row for row in models.values() if row['available']),next(iter(models.values())))
    return dict(default, models=models)


@app.post('/api/cases/{case_id}/production')
def simulate_production(case_id: str, body: ProductionRequest):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'This case changed in another window. Reload before saving.')
    configuration = production.catalog(case).get(body.compound)
    if configuration is None:
        raise HTTPException(422, 'Choose a supported compound.')
    if not configuration['available']:
        raise HTTPException(422, configuration['reason'])
    if configuration.get('kind')=='material_balance':
        if body.planning is None:
            raise HTTPException(422,'Enter dry biomass, compound concentration, and recovery bounds for this production plan.')
        if body.what_if is not None:
            raise HTTPException(422,'Use batch planning inputs for this model.')
        try:
            configuration=production.planning_configuration(case,configuration,body.planning.model_dump())
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
    elif body.planning is not None:
        raise HTTPException(422,'Use the curated pathway inputs for this compound.')
    branch = body.what_if
    if body.automatic and not branch and body.planning is None:
        raise HTTPException(422, 'Supply bounds and reaction capacity are required for automatic search.')
    if branch and (not branch.name.strip() or not branch.low_supply <= branch.nominal_supply <= branch.high_supply):
        raise HTTPException(422, 'Enter a scenario name and use low supply ≤ nominal supply ≤ high supply.')
    try:
        if body.planning is not None and body.automatic:
            result=production.automatic_search(case,configuration,configuration['assumptions'])
        elif branch:
            assumptions = {
                'precursor_capacity': branch.nominal_supply,
                'precursor_sensitivity_range': [branch.low_supply, branch.high_supply],
                'reaction_capacity': branch.reaction_capacity,
            }
            if body.automatic:
                result = production.automatic_search(case, configuration, assumptions)
            else:
                reference, comparison = production.what_if(case, configuration, branch.name.strip(), assumptions)
        else:
            result = production.simulate(case, configuration)
    except (ImportError, RuntimeError) as exc:
        raise HTTPException(503, 'The production solver could not complete the simulation.') from exc
    if body.automatic:
        searches = {**case.get('production_searches', {}), body.compound: result}
        return store.update(case_id, body.revision, {'production_searches': searches, 'stage': 'C6' if case.get('admet_runs') else ('C5' if case.get('molecular_prediction') else 'C4')},
                            f'Automatic production search saved for {configuration["name"]}')
    if branch:
        variants = case.get('production_branches', [])
        runs = {**production.saved_runs(case)}
        runs.setdefault(body.compound, reference)
        return store.update(case_id, body.revision, {
            'production': runs[body.compound], 'production_runs': runs, 'stage': 'C6' if case.get('admet_runs') else ('C5' if case.get('molecular_prediction') else 'C4'),
            'production_branches': [*variants, comparison],
        }, f'Production what-if saved for {configuration["name"]}: {branch.name.strip()}')
    runs = {**production.saved_runs(case), body.compound: result}
    return store.update(case_id, body.revision, {'production': result, 'production_runs': runs, 'stage': 'C6' if case.get('admet_runs') else ('C5' if case.get('molecular_prediction') else 'C4')},
                        f'{configuration["name"]} production scenarios simulated and saved')


@app.post('/api/cases/{case_id}/molecular')
def predict_molecular(case_id: str, body: MolecularRequest):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'This case changed in another window. Reload before saving.')
    if case['stage'] not in {'C4', 'C5', 'C6', 'C7', 'C8', 'C9', 'C10'}:
        raise HTTPException(422, 'Complete a Process 4 production run before starting Process 5.')
    compounds = (case.get('discovery') or {}).get('compounds', [])
    if body.compound_index >= len(compounds) or not compounds[body.compound_index].get('smiles'):
        raise HTTPException(422, 'Choose a compound with a structure from Process 3.')
    try:
        result = molecular.predict(case, compounds[body.compound_index], body.human_only)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, RuntimeError, ImportError) as exc:
        raise HTTPException(503, 'The local ChEMBL target model could not run. Check the model files and ONNX Runtime.') from exc
    previous = case.get('molecular_prediction') or {}
    if previous.get('compound', {}).get('smiles') == result['compound']['smiles']:
        result['evidence'] = previous.get('evidence', {})
    return store.update(case_id, body.revision, {'molecular_prediction': result, 'stage': 'C6' if case.get('admet_runs') else 'C5'},
                        f'Molecular target predictions saved for {result["compound"]["name"]}')


def molecular_case(case_id, revision):
    case = store.get(case_id)
    if case['revision'] != revision:
        raise HTTPException(409, 'This case changed in another window. Reload before saving.')
    result = case.get('molecular_prediction')
    if not result:
        raise HTTPException(422, 'Save a Process 5 prediction first.')
    return case, result


@app.post('/api/cases/{case_id}/molecular-evidence')
def molecular_evidence_lookup(case_id: str, body: MolecularEvidenceRequest):
    case, result = molecular_case(case_id, body.revision)
    target = next((row for row in result['targets'] if row['id'] == body.target_id), None)
    if not target:
        raise HTTPException(422, 'Choose a target from the saved prediction.')
    evidence = dict(molecular_evidence.lookup(result, target), retrieved_at=store.now())
    current_evidence = {**result.get('evidence', {}), target['id']: evidence}
    return store.update(case_id, case['revision'], {'molecular_prediction': dict(result, evidence=current_evidence)},
                        f'Evidence lookup recorded for {target["name"]}')


@app.post('/api/cases/{case_id}/safety-shortlist')
def safety_shortlist(case_id: str, body: SafetyShortlistRequest):
    case, result = molecular_case(case_id, body.revision)
    selected = set(body.target_ids)
    targets = {row['id']: row for row in result['targets']}
    if selected - targets.keys():
        raise HTTPException(422, 'Select only targets from the saved prediction.')
    key = result['compound']['smiles']
    shortlist = {**case.get('safety_shortlist', {})}
    if selected:
        evidence = result.get('evidence', {})
        rows = [dict(row, evidence=evidence.get(target_id)) for target_id, row in targets.items() if target_id in selected]
        gaps = ['Safety and organ risks require separate assessment.']
        if any(not row.get('evidence') or row['evidence']['activity']['status'] != 'found' for row in rows):
            gaps.append('At least one target still lacks retrieved exact-compound activity evidence.')
        if any(not row.get('evidence') or row['evidence']['disease']['status'] != 'found' for row in rows):
            gaps.append('At least one target still lacks retrieved evidence for the case indication.')
        shortlist[key] = dict(compound=result['compound'], properties=result['properties'], targets=rows,
                              indication=result['indication'], model_commit=result['model_commit'],
                              unresolved_questions=gaps, input_revision=case['revision'])
    else:
        shortlist.pop(key, None)
    runs = {**case.get('admet_runs', {})}
    previous_entry = case.get('safety_shortlist', {}).get(key) or {}
    revised_entry = shortlist.get(key) or {}
    # The revision records when the shortlist was saved; identical content
    # does not change the compound or evidence used by a completed screen.
    handoff = case.get('formulation_input')
    if ({k: v for k, v in revised_entry.items() if k != 'input_revision'} !=
        {k: v for k, v in previous_entry.items() if k != 'input_revision'}):
        runs.pop(key, None)
        if handoff and handoff['compound']['smiles'] == key:
            handoff = None
    elif previous_entry:
        shortlist[key] = previous_entry
    return store.update(case_id, case['revision'], {'safety_shortlist': shortlist, 'admet_runs': runs, 'formulation_input': handoff,
                                                     'stage': 'C6' if runs else 'C5'},
                        f'Process 6 shortlist updated for {result["compound"]["name"]}')


def save_admet_runs(case, candidates):
    try:
        predictions = safety.assess_many(case, candidates)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, RuntimeError, ImportError) as exc:
        raise HTTPException(503, 'ADMET-AI could not run. Check the installed pretrained model.') from exc
    runs = dict(case.get('admet_runs', {}))
    for key, result in predictions.items():
        result['endpoint_evidence'] = runs.get(key, {}).get('endpoint_evidence', {})
    runs.update(predictions)
    handoff = case.get('formulation_input')
    if handoff and handoff['compound']['smiles'] in predictions:
        handoff = safety.formulation_handoff(runs[handoff['compound']['smiles']])
    return store.update(case['id'], case['revision'], {'admet_runs': runs, 'stage': 'C6',
                        'formulation_input': handoff}, f'ADMET predictions saved for {len(predictions)} compound(s)')


@app.post('/api/cases/{case_id}/admet')
def predict_admet(case_id: str, body: ADMETRequest):
    case, _ = molecular_case(case_id, body.revision)
    candidate = case.get('safety_shortlist', {}).get(body.compound_smiles)
    if candidate is None:
        raise HTTPException(422, 'Choose a compound saved to the Process 6 shortlist.')
    return save_admet_runs(case, [candidate])


@app.post('/api/cases/{case_id}/admet-batch')
def predict_admet_batch(case_id: str, body: Revision):
    case, _ = molecular_case(case_id, body.revision)
    shortlist = case.get('safety_shortlist', {})
    if not shortlist:
        raise HTTPException(422, 'Save one or more compounds to the Process 6 shortlist.')
    return save_admet_runs(case, shortlist.values())


def admet_run(case_id, body):
    case, _ = molecular_case(case_id, body.revision)
    run = case.get('admet_runs', {}).get(body.compound_smiles)
    if not run:
        raise HTTPException(422, 'Run ADMET prediction for this compound first.')
    return case, run


def edit_endpoint_evidence(case, run, endpoint, update, action):
    evidence = dict(run.get('endpoint_evidence', {}))
    evidence[endpoint] = {**evidence.get(endpoint, {}), **update}
    key = run['compound']['smiles']
    updated = {**run, 'endpoint_evidence': evidence}
    runs = {**case['admet_runs'], key: updated}
    handoff = case.get('formulation_input')
    if handoff and handoff['compound']['smiles'] == key:
        handoff = safety.formulation_handoff(updated)
    return store.update(case['id'], case['revision'], {'admet_runs': runs, 'formulation_input': handoff}, action)


def evidence_endpoint(case_id, body):
    case, run = admet_run(case_id, body)
    modeled_endpoint = any(row['id'] == body.endpoint for row in run['endpoints'])
    organ_topic = body.endpoint in safety_evidence.ORGAN_SEARCH_TERMS
    if body.endpoint not in safety_evidence.SEARCH_TERMS or not (modeled_endpoint or organ_topic):
        raise HTTPException(422, 'Choose a supported Process 6 evidence endpoint.')
    return case, run


@app.post('/api/cases/{case_id}/admet-evidence')
def find_admet_evidence(case_id: str, body: ADMETEvidenceRequest):
    case, run = evidence_endpoint(case_id, body)
    lookup = safety_evidence.lookup(run['compound'], body.endpoint)
    lookup['retrieved_at'] = store.now()
    return edit_endpoint_evidence(case, run, body.endpoint, {'lookup': lookup},
                                  f'Process 6 evidence lookup saved for {run["compound"]["name"]} / {body.endpoint}')


@app.post('/api/cases/{case_id}/admet-evidence-review')
def review_admet_evidence(case_id: str, body: ADMETEvidenceReview):
    case, run = evidence_endpoint(case_id, body)
    https_url = body.citation_url.strip()
    if ((body.outcome != 'insufficient' or https_url)
            and not re.fullmatch(r'https://[^/\s?#]+(?:[^\s]*)', https_url)):
        raise HTTPException(422, 'Enter an HTTPS citation link for the measured or conflicting evidence.')
    if len(body.reviewer.strip()) < 2 or len(body.notes.strip()) < 5:
        raise HTTPException(422, 'Enter your name and review notes.')
    entry = dict(reviewer=body.reviewer.strip(), outcome=body.outcome, notes=body.notes.strip(),
                 citation_url=https_url, at=store.now())
    return edit_endpoint_evidence(case, run, body.endpoint, {'review': entry},
                                  f'Process 6 evidence review saved for {run["compound"]["name"]} / {body.endpoint}')


@app.post('/api/cases/{case_id}/formulation-input')
def save_formulation_input(case_id: str, body: ADMETRequest):
    case, run = admet_run(case_id, body)
    handoff = safety.formulation_handoff(run)
    return store.update(case_id, body.revision, {'formulation_input': handoff},
                        f'Process 7 input saved for {run["compound"]["name"]}')


@app.get('/api/cases/{case_id}/candidate-comparison')
def candidate_comparison_status(case_id: str):
    return candidates.status(store.get(case_id))


@app.post('/api/cases/{case_id}/candidate-comparison')
def compare_candidates(case_id: str, body: CandidateComparisonRequest):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'This case changed. Reload before comparing candidates.')
    try:
        result, changes = candidates.build(case, body.target_id, body.evidence_objective)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, RuntimeError, ImportError) as exc:
        raise HTTPException(503, 'The connected comparison could not run. Check the model installations.') from exc
    return store.update(case_id, body.revision, {**changes, 'candidate_comparison': result,
                        'candidate_selection': None, 'stage': 'C6'},
                        f'Connected comparison saved for {len(result["candidates"])} candidates')


@app.post('/api/cases/{case_id}/candidate-selection')
def select_candidate(case_id: str, body: CandidateSelectionRequest):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'This case changed. Reload before selecting a candidate.')
    state = candidates.status(case)
    result = state['comparison']
    if not state['current'] or result['input_revision'] != body.comparison_revision:
        raise HTTPException(409, 'Source results changed. Run the connected comparison again before selecting.')
    chosen = next((row for row in result['candidates'] if row['compound']['smiles'] == body.compound_smiles), None)
    if not chosen or chosen['missing']:
        raise HTTPException(422, 'Choose a compared candidate with complete objective values.')
    selection = dict(compound=chosen['compound'], target=result['target'], objectives=chosen['objectives'],
                     frontier=chosen['frontier'], source_signature=result['source_signature'],
                     comparison_revision=result['input_revision'], reason=body.reason.strip(),
                     production=chosen['production'], flags=chosen['flags'], evidence=chosen['evidence'])
    # The comparison choice and its formulation inputs are committed together.
    handoff = safety.formulation_handoff(case['admet_runs'][body.compound_smiles])
    handoff['production_context'] = chosen['production']
    handoff['candidate_selection'] = selection
    return store.update(case_id, body.revision, {'candidate_selection': selection, 'formulation_input': handoff},
                        f'Candidate selected for formulation study: {chosen["compound"]["name"]}')


@app.post('/api/cases/{case_id}/evidence-draft')
def evidence_draft(case_id: str, body: Revision):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'The case changed. Reopen it before drafting a review.')
    result = llm_review.generate(case)
    if store.get(case_id)['revision'] != body.revision:
        raise HTTPException(409, 'The case changed during drafting. Reopen it before trying again.')
    return result


@app.post('/api/cases/{case_id}/reviews')
def review(case_id: str, body: Review):
    case = store.get(case_id)
    if body.outcome == 'evidence_supported' and not body.source_url.startswith(('https://', 'http://')):
        raise HTTPException(422, 'Evidence-supported reviews require a source URL.')
    entry = dict(body.model_dump(exclude={'revision'}), at=store.now(), stage=case['stage'])
    # A note is not a validated resolution of a technical image-quality failure.
    return store.update(case_id, body.revision, {'reviews': case['reviews'] + [entry]}, 'Review recorded; measured flags retained')


@app.get('/api/cases/{case_id}/export.json')
def export_json(case_id: str):
    case = store.get(case_id)
    return Response(json.dumps({'case': case, 'history': store.history(case_id)}, indent=2, ensure_ascii=False),
                    media_type='application/json', headers={'Content-Disposition': f'attachment; filename="BIO-GEN-{case_id[:8]}.json"'})


@app.get('/api/cases/{case_id}/compounds.csv')
def export_csv(case_id: str):
    case = store.get(case_id)
    out = io.StringIO(newline='')
    fields = ['name', 'scientific_name', 'plant_part', 'smiles', 'source_url', 'structure_source',
              'mw', 'logp', 'tpsa', 'qed', 'selected', 'evidence_status', 'recommendations_held', 'part_status', 'references', 'analysis_status', 'reason', 'property_filters_applied', 'retrieval_complete']
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    discovery = case.get('discovery') or {}
    for r in discovery.get('compounds', []) + discovery.get('invalid', []):
        flat = dict(r, **r.get('descriptors', {}), retrieval_complete=discovery.get('coverage', {}).get('retrieval_complete_for_query', False), analysis_status='calculated' if r.get('descriptors') else 'unanalysed', property_filters_applied=discovery.get('filters', {}).get('applied', True), references=json.dumps(r.get('references', []), ensure_ascii=False), evidence_status='literature_reported_not_measured_in_specimen',
                    recommendations_held=case['discovery']['recommendations_held'])
        writer.writerow({k: ('\'' + str(flat.get(k, '')) if str(flat.get(k, '')).startswith(('=', '+', '-', '@')) else flat.get(k, '')) for k in fields})
    return Response(out.getvalue(), media_type='text/csv', headers={'Content-Disposition': f'attachment; filename="BIO-GEN-{case_id[:8]}-compounds.csv"'})


@app.get('/api/cases/{case_id}/report', response_class=HTMLResponse)
def report(case_id: str):
    c = store.get(case_id)
    e = lambda value: html.escape(str(value if value is not None else 'Not supplied'))
    def source(url):
        return f'<a href="{e(url)}">{e(url)}</a>' if str(url).startswith(('https://', 'http://')) else 'No reference supplied'
    p, q, d = dict(c['profile']), c.get('quality'), c.get('discovery')
    if p.get('species_confirmed') is False: p['scientific_name'] = 'Unconfirmed — training label only'
    facts = ''.join(f'<tr><th>{e(label)}</th><td>{e(p.get(key))}</td></tr>' for label, key in [
        ('Scientific name', 'scientific_name'), ('Plant label', 'plant_label'), ('Identity resolution', 'identity_resolution'), ('Plant part', 'plant_part'), ('Target human disease / indication', 'target_disease'),
        ('Researcher', 'researcher'), ('Identity basis', 'identity_basis'), ('Collection notes', 'collection_notes')] if key != 'identity_basis' or p.get(key))
    parts = []
    if c.get('batch'):
        parts.append(studies.formulation_report(c['batch']))
        if c.get('combination') and c.get('readiness'):
            parts.append(studies.decision_summary(c))
    if c.get('combination'):
        parts.append(disease_context.ranking_report(c))
        parts.append('<p><a href="#disease-evidence">Review ingredient paths, sources and missing evidence ↓</a></p>')
    parts.append(f'<h2>01 · Plant & disease profiling</h2><table>{facts}</table>')
    if p.get('source_url'):
        parts.append(f'<p>Identity reference: {source(p["source_url"])}</p>')
    identity_result=c.get('prediction') or c.get('identity_review') or {}
    if evidence_review:=identity_result.get('evidence_review'):
        parts.append('<h3>Evidence-assisted identity review</h3><p>'+e(identity_result.get('identity_status'))+'</p>')
        parts.extend('<p>'+e(reason)+'</p>' for reason in identity_result.get('review_reasons',[]))
        for candidate in evidence_review['candidates']:
            parts.append('<p><strong>'+e(candidate['scientific_name'])+'</strong> · '+e(candidate['summary'])+'</p>')
            parts.extend('<p>'+e(doc['title'])+' · '+source(doc['url'])+'</p>' for doc in candidate['evidence'])
            parts.extend('<p>'+e(gap)+'</p>' for gap in candidate['gaps'])
        parts.append('<p>'+e(evidence_review['ranking_policy'])+'</p>')
    refs = p.get('part_references') or {}
    for heading, records in [('Image references', refs.get('images', [])),
                             ('Part-specific research', refs.get('studies', []))]:
        if records:
            parts.append(f'<h3>{heading}</h3>')
            for ref in records:
                context = ' · '.join(ref[key] for key in ('kind', 'indication', 'note') if ref.get(key))
                parts.append(f'<p><strong>{e(ref["label"])}</strong> {e(context)}<br>{source(ref["url"])}</p>')
    if detection := c.get('vision'):
        parts.append(f'<h3>YOLO leaf regions / specimen regions</h3><p>{e(len(detection["leaves"]))} detected regions · '
                     f'Threshold {e(detection["threshold"])} · selected region {e(detection.get("selected_id"))} · '
                     f'{source(detection["source"])}</p>')
    if q and not quality.current_for_part(q, p.get('plant_part')):
        parts.append('<h2>02 · Visual quality</h2><p>Rerun Process 2 to assess this plant part.</p>')
        q, d = None, None
    if q:
        parts.append('<h2>02 · Plant health & visual quality</h2><p>' + e(q['method']) + '</p>')
        hidden_metrics = {'plantcv_observation_fields', 'sharpness_variance'}
        if any(flag['code'] in {'segmentation', 'framing'} for flag in q['flags']):
            hidden_metrics.add('yellow_brown_percent')
        parts.append('<table>' + ''.join(f'<tr><th>{e(k.replace("_", " "))}</th><td>{e(v)}</td></tr>' for k,v in q['metrics'].items() if k not in hidden_metrics) + '</table>')
        parts.extend('<p class="notice"><strong>' + ('Retake photo' if f['critical'] else 'Review photo') + '</strong> · ' + e(f['message']) + '</p>' for f in q['flags'])
        parts.append('<ul>' + ''.join('<li>'+e(x)+'</li>' for x in q['limitations']) + '</ul>')
    if q and q.get('visual_pattern'):
        pattern=q['visual_pattern']
        parts.append('<h3>Bounded visual-pattern model</h3><p>' + e(pattern.get('label') or pattern['status']) + ' · ' + e(pattern['scope']) + '</p><p>' + source(pattern['source']) + '</p><p>Model hash: ' + e(pattern['model_sha256']) + '</p>')
    if q and q.get('observations'):
        parts.append('<h3>Researcher specimen review</h3><ul>' + ''.join('<li>' + e(key) + ': ' + e(value.replace('_', ' ')) + '</li>' for key, value in q['observations'].items()) + '</ul>')
    if d:
        parts.append('<h2>03 · Phytochemicals & candidate triage</h2>')
        if d.get('coverage'):
            parts.append('<p>Database: '+e(d['coverage']['database'].get('release'))+' · '+e(len(d['compounds']))+' valid unique structures · '+e(d.get('part_supported_structures',0))+' with selected-part support. All retrieved records are retained; database coverage does not establish chemical completeness.</p>')
        if d.get('coverage', {}).get('fallback'):
            external=d['coverage']['fallback']
            parts.append('<p class="notice">Additional source: COCONUT. Source coverage: '+('complete for the provider query' if external.get('complete') else 'incomplete; available verified results only')+'. Retrieved '+e(external.get('retrieved_at'))+'.</p>')
        if d['recommendations_held']:
            parts.append('<p class="notice">Recommendations held: critical image-quality issues remain.</p>')
        parts.append('<p>'+('Optional property filters applied. ' if d['filters'].get('applied',True) else 'Property filters disabled; all retrieved structures shown. ')+'Settings: MW ≤ ' + e(d['filters'].get('max_mw')) + '; LogP ≤ ' + e(d['filters'].get('max_logp')) + '; QED ≥ ' + e(d['filters'].get('min_qed')) + '.</p>')
        parts.append('<table><tr><th>Compound</th><th>MW</th><th>LogP</th><th>TPSA</th><th>QED</th><th>Meets filters</th></tr>')
        for r in d['compounds']:
            m=r['descriptors']
            parts.append('<tr>'+''.join('<td>'+e(v)+'</td>' for v in [r['name'],m['mw'],m['logp'],m['tpsa'],m['qed'],'Yes' if r['selected'] else 'No'])+'</tr>')
        parts.append('</table>')
        for r in d['compounds']:
            parts.append('<h3>'+e(r['name'])+'</h3><p>'+e(r.get('evidence_note'))+'</p><p>Association: '+source(r.get('source_url'))+'<br>Structure: '+source(r.get('structure_source'))+'</p>')
        parts.extend('<p class="notice">'+e(x)+'</p>' for x in d['evidence_gaps'])
        for record in d.get('invalid', []):
            parts.append('<p>Unanalysed source record: '+e(record.get('name'))+' · '+e(record.get('reason'))+' · '+source(record.get('source_url'))+'</p>')
    if simulations := production.saved_runs(c):
        parts.append('<h2>04 · Genetic & production simulation</h2>')
    for simulation in simulations.values():
        parts.append(f'<h3>{e(simulation["target"]["name"])}</h3>')
        parts.append(f'<p>{e(simulation["model_id"])} · input revision {e(simulation["input_revision"])} · '
                     f'{e(simulation["method"])} with {e(simulation["engine"])} {e(simulation["engine_version"])}. '
                     f'Objective: {e(simulation["objective"])}. Values in {e(simulation["unit"])}.</p>')
        if simulation.get('evidence_note'):
            parts.append(f'<p><strong>{e(simulation["enzyme"])}</strong> · '
                         f'{e(simulation["pathway_description"])} {e(simulation["evidence_note"])}</p>')
        if simulation.get('downstream_handoff'):
            parts.append('<p><strong>Downstream handoff.</strong> The linked structure supports molecular prediction. '
                         'The simulated supply scenarios support exploratory comparisons. '
                         'Availability, physical yield, batch quantities and dosing require measured evidence.</p>')
        parts.append('<table><tr><th>Scenario</th><th>Nominal flux</th><th>Low supply</th><th>High supply</th></tr>')
        for row in simulation['scenarios']:
            parts.append('<tr>' + ''.join(f'<td>{e(row[key])}</td>' for key in
                         ('name', 'flux', 'low_supply_flux', 'high_supply_flux')) + '</tr>')
        parts.append('</table>')
        parts.extend(f'<p>{e(text)}</p>' for text in simulation['limitations'])
        parts.extend(f'<p>{e(ref["label"])} · {source(ref["url"])}</p>' for ref in simulation['sources'])
    parts.append('<h2>Review records</h2>')
    for r in c['reviews']:
        parts.append('<p><b>'+e(r['reviewer'])+' · '+e(r['role'])+'</b> · '+e(r['outcome'])+'<br>'+e(r['note'])+'<br>'+source(r.get('source_url'))+'</p>')
    if branches := c.get('production_branches'):
        parts.append('<h3>Digital twin what-if scenarios</h3>')
        for branch in branches:
            result = branch['result']
            baseline = branch['reference_assumptions']
            variant = result['assumptions']
            parts.append(f'<h4>{e(result["name"])}: {e(branch["name"])}</h4>'
                         f'<p>Parent revision {e(branch["parent_revision"])}. Default to what-if nominal supply '
                         f'{e(baseline["precursor_capacity"])} to {e(variant["precursor_capacity"])}. '
                         f'Reaction capacity {e(baseline["reaction_capacity"])} to {e(variant["reaction_capacity"])}. '
                         'Values are in arbitrary flux units.</p><ul>')
            for row in branch['nominal_comparison']:
                parts.append(f'<li>{e(row["scenario"])}: {e(row["default_flux"])} to {e(row["branch_flux"])} '
                             f'(change {e(row["delta"])}).</li>')
            parts.append('</ul>')
    if searches := c.get('production_searches'):
        parts.append('<h3>Automatic production searches</h3>')
        for search in searches.values():
            best = search['best']
            parts.append(f'<p><strong>{e(search["compound"])}</strong> · {e(len(search["candidates"]))} combinations. '
                         f'Highest modeled output: {e(best["flux"])} {e(search["unit"])} '
                         f'with {e(best["scenario"])} at supply {e(best["supply"])} '
                         f'and capacity {e(best["reaction_capacity"])}. Availability remains unverified.</p>')
            if stable := search.get('best_worst_case'):
                parts.append(f'<p>Best worst-case intervention: {e(stable["scenario"])} '
                             f'with a minimum modeled output of {e(stable["worst"])}. '
                             f'{e(search["measure_next"])} Numerical inputs are illustrative assumptions.</p>')
            if inputs := search.get('planning_inputs'):
                parts.append('<h4>Declared batch planning inputs</h4><table>' + ''.join('<tr><th>' + e(key.replace('_',' ')) + '</th><td>' + e(value) + '</td></tr>' for key,value in inputs.items()) + '</table>')
            if grid := search.get('precursor_grid'):
                parts.append(f'<p>{e(len(grid["rows"]))} independent tests crossed the supply levels of '
                             f'{e(" and ".join(grid["names"]))}. Full results are in the case export.</p>')
    if prediction := c.get('molecular_prediction'):
        parts.append('<h2>05 · Molecular &amp; therapeutic prediction</h2>')
        parts.append(f'<p><strong>{e(prediction["compound"]["name"])}</strong> · {e(prediction["model"])} · '
                     f'Input revision {e(prediction["input_revision"])} · {source(prediction["model_source"])}</p>')
        parts.append(f'<p>Research indication: {e(prediction["indication"])}.</p><ol>')
        for target in prediction['targets']:
            parts.append(f'<li>{e(target["name"])} · {e(target["organism"] or "Organism unlabelled")} · '
                         f'Model score {e(target["score"])} · {source(target["source_url"])}')
            if evidence := prediction.get('evidence', {}).get(target['id']):
                activity = evidence['activity']
                disease = evidence['disease']
                parts.append('<p>Exact-compound assay lookup: ' + e(activity['status'].replace('_', ' ')) +
                             '. Target–disease lookup: ' + e(disease['status'].replace('_', ' ')) + ' ' +
                             source(disease.get('source_url')) + '.</p>')
                for row in activity.get('rows', []):
                    assay = row.get('assay_chembl_id')
                    if assay:
                        parts.append('<p>' + e(' '.join(str(row[field] or '') for field in
                                                       ('standard_type', 'standard_relation', 'standard_value', 'standard_units'))) +
                                     ' · ' + source(f'https://www.ebi.ac.uk/chembl/explore/assay/{assay}') + '</p>')
                if reference := evidence['similarity'].get('nearest'):
                    parts.append(f'<p>Closest sampled assay ligand: {e(reference["molecule_id"])}. '
                                 f'Tanimoto similarity {e(reference["similarity"])}. Training membership is unverified.</p>')
            parts.append('</li>')
        parts.append('</ol>')
        parts.extend(f'<p>{e(note)}</p>' for note in prediction['limitations'])
    if shortlist := c.get('safety_shortlist'):
        parts.append('<h3>Process 6 shortlist</h3>')
        for item in shortlist.values():
            parts.append(f'<p><strong>{e(item["compound"]["name"])}</strong> · '
                         f'{e(", ".join(row["name"] for row in item["targets"]))}. '
                         f'{e(" ".join(item["unresolved_questions"]))}</p>')
    if admet_runs := c.get('admet_runs'):
        parts.append('<h2>06 · ADMET &amp; Organ-Risk Prediction</h2>')
        for run in admet_runs.values():
            parts.append(f'<h3>{e(run["compound"]["name"])}</h3><p>ADMET-AI {e(run["model_version"])} '
                         f'· Case input revision {e(run["input_revision"])} · {source(run["model_source"])}</p>')
            parts.append('<ul>')
            for signal in run['signals']:
                endpoint = signal['endpoint']
                reading = (f'Model score {endpoint["value"]}' if endpoint and endpoint['value'] is not None
                           else 'No valid direct endpoint' if not endpoint else 'Endpoint output unavailable')
                parts.append(f'<li>{e(signal["name"])} · {e(reading)}. {e(signal["explanation"])}</li>')
            parts.append('</ul>')
            unavailable = sum(row['status'] != 'modeled' for row in run['endpoints'])
            parts.append(f'<p>{e(len(run["endpoints"]))} model endpoints in the case export. '
                         f'{e(unavailable)} unavailable or outside the endpoint range.</p>')
            parts.extend(f'<p>{e(note)}</p>' for note in run['limitations'])
            parts.extend(f'<p><strong>{e(flag["title"])}</strong> · {e(flag["action"])}</p>'
                         for flag in safety.follow_up(run))
            for endpoint, item in run.get('endpoint_evidence', {}).items():
                if review := item.get('review'):
                    parts.append(f'<p>{e(endpoint)} · {e(review["outcome"])} · {e(review["reviewer"])} · '
                                 f'{e(review["notes"])} · {source(review["citation_url"])}</p>')
    if comparison := c.get('candidate_comparison'):
        fresh = candidates.status(c)['current']
        parts.append('<h2>Connected candidate comparison · Processes 4–6</h2>')
        parts.append(f'<p>{e(comparison["algorithm"])} · {e(comparison["target"]["name"])} · '
                     + ('Current source results' if fresh else 'Source results changed. Recomparison required.') + '</p>')
        for row in comparison['candidates']:
            label = 'Incomplete objectives' if row['missing'] else ('Pareto candidate' if row['frontier'] else 'Dominated on selected objectives')
            parts.append(f'<p><strong>{e(row["compound"]["name"])}</strong> · {e(label)} · '
                         + e(', '.join(f'{goal["label"]}: {row["objectives"].get(goal["key"])}' for goal in comparison['objectives'])) + '</p>')
        parts.extend(f'<p>{e(note)}</p>' for note in comparison['assumptions'])
        if fresh and (selection := c.get('candidate_selection')):
            parts.append(f'<p>Selected candidate: {e(selection["compound"]["name"])} · {e(selection["reason"])}</p>')
    if combo := c.get('combination'):
        parts.append('<h2>06 · Combination evidence</h2>')
        parts.append('<p>' + e(' + '.join(c['admet_runs'][k]['compound']['name'] for k in combo['keys'])) + '</p>')
        for key, stat in combo['stats'].items():
            parts.append(f'<p>{e(key)} · {stat["flagged"]} flagged / {stat["available"]} available</p>')
        parts.append('<section id="disease-evidence">'+disease_context.report(c)+'</section>')
        parts.append('<p>Individual signals only. Mixture safety, synergy and efficacy unknown.</p>')
    if batch := c.get('batch'):
        parts.append(f'<h2>07 · {e(batch["form"])} scenario</h2><p>{e(batch["indication"] or "Exploratory")} · '
                     f'Researcher site: {e(batch["site"] or "Unassigned")} · {batch["units"]} abstract units, '
                     f'{batch["loss"]}% uniform loss, {batch["retained"]} retained</p>')
        for item in batch['ingredients']:
            parts.append(f'<p>{e(item["name"])} · {item["share"]}% · {item["retained"]} retained</p>')
    if handoff := c.get('formulation_input'):
        parts.append(f'<h2>Formulation intake · single compound</h2><p>{e(handoff["compound"]["name"])} · '
                     f'Process 6 input revision {e(handoff["input_revision"])}</p>')
        for row in handoff['estimates']:
            value = f'{row["value"]} {row["units"] or ""}'.strip() if row['status'] == 'modeled' else 'Unavailable'
            parts.append(f'<p>{e(row["name"])} · {e(value)} · {source(row["dataset_url"])}</p>')
    parts.extend(studies.report(c))
    if not c['reviews']:
        parts.append('<p>No review has been recorded. No expert validation is implied.</p>')
    parts.append('<h2>Case history</h2><ol>'+''.join('<li>'+e(ev['action'])+' · '+e(ev['at'])+'</li>' for ev in c['events'])+'</ol>')
    parts.insert(0, f'<p><a href="/api/cases/{c["id"]}/export.json">Download full case and history (JSON)</a> · <a href="/api/cases/{c["id"]}/compounds.csv">Download compound results (CSV)</a></p>')
    return '<!doctype html><html><head><meta charset="utf-8"><title>BIO-GEN research report</title><style>.decision{padding:10px 22px;background:#edf6f1;border-left:5px solid #1b735a;border-radius:8px}.decision h2{margin-top:10px}body{font:14px system-ui;max-width:950px;margin:45px auto;padding:0 20px;color:#143f36;line-height:1.6}h1{font:38px Georgia}h2{margin-top:35px;border-bottom:1px solid #dde7da;padding-bottom:10px}h3{margin-bottom:5px}table{border-collapse:collapse;width:100%}td,th{padding:10px;border-bottom:1px solid #e4eadf;text-align:left}th{color:#587351;background:#f5f8f1}a{color:#347252;overflow-wrap:anywhere;font-size:12px}.notice{padding:13px;background:#fcf6e8}button{padding:10px}@media print{button{display:none}body{margin:15px;max-width:none}tr{break-inside:avoid}h2{break-after:avoid}}</style></head><body><button onclick="print()">Print / save as PDF</button><h1>BIO-GEN research case</h1><p>'+e(p.get('title'))+' · '+e(c['stage'])+' · revision '+e(c['revision'])+'<br>Case '+e(c['id'])+'</p><p class="notice">Processes 1–10 research proof of concept. Literature-reported compounds are not confirmed in this specimen. Visual measurements do not establish disease, purity, efficacy, or safety.</p>'+''.join(parts)+'</body></html>'


from .compound3d import conformer


@app.get('/api/cases/{case_id}/structure/{index}')
def structure_3d(case_id: str, index: int, revision: int):
    case = store.get(case_id)
    rows = (case.get('discovery') or {}).get('compounds', [])
    if revision != case['revision'] or not 0 <= index < len(rows):
        raise HTTPException(409, 'Reload this case to view the current compound.')
    block = conformer(rows[index].get('smiles') or '')
    if not block:
        raise HTTPException(422, 'No 3D model available for this structure. Use the 2D diagram.')
    return {'mol': block}


class CombinationRequest(Revision):
    keys: list[str]
    search: bool = False


@app.post('/api/cases/{case_id}/combination')
def save_combination(case_id: str, body: CombinationRequest):
    case, _ = molecular_case(case_id, body.revision)
    try:
        result = combination.summarize(case, body.keys, molecular_evidence.associated_diseases if body.search else None,
                                       molecular_evidence.checked_activity if body.search else None)
        if body.search and result['unavailable'] and not result['diseases']:
            raise ValueError('No usable associations returned after lookup failures. Previous case preserved. Retry later.')
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return store.update(case_id, body.revision, dict(combination=result, batch=None, stage='C6'),
                        'Combination screened · ' + str(len(body.keys)) + ' compounds')


class TabletExperiment(Revision):
    mode: Literal['release', 'tradeoff'] = 'tradeoff'


def tablet_result(mode):
    import subprocess
    from .tablet import experiment
    try:
        return experiment(mode)
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        raise HTTPException(503, 'Tablet simulation failed. Check the project dependencies and retry.') from exc


@app.post('/api/cases/{case_id}/tablet-experiment')
def preview_tablet(case_id: str, body: TabletExperiment):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'Reopen this case to use the latest revision.')
    if not case.get('combination'):
        raise HTTPException(422, 'Save a Process 6 combination first.')
    return tablet_result(body.mode)


class BatchRequest(Revision):
    tablet_mode: Literal['release', 'tradeoff'] | None = None
    tablet_index: int | None = Field(default=None, ge=0, strict=True)
    optimized: bool = False
    weights: list[float]
    units: int
    loss: float
    form: str
    disease_id: str = ''
    site: str = Field(default='', max_length=120)


@app.post('/api/cases/{case_id}/batch')
def save_batch(case_id: str, body: BatchRequest):
    case, _ = molecular_case(case_id, body.revision)
    try:
        result = combination.simulate(case, body.weights, body.loss, body.units, body.form, body.disease_id, body.site)
        if body.tablet_mode is not None or body.tablet_index is not None:
            if body.form != 'Tablet' or body.tablet_mode is None or body.tablet_index is None:
                raise ValueError('Choose a tablet experiment and an evaluated row.')
            experiment = tablet_result(body.tablet_mode)
            if body.tablet_index >= len(experiment['rows']):
                raise ValueError('Unknown tablet experiment row.')
            result['tablet'] = dict(experiment, selected=body.tablet_index)
        result['revision'] = body.revision + 1
        if body.disease_id:
            disease = next(d for d in case['combination']['diseases'] if d['id'] == body.disease_id)
            result['anatomy'] = anatomy_context.resolve(disease)
        if body.optimized:
            from .blend_search import optimize
            search = optimize(case, body.disease_id, body.weights)
            if search['balanced']['weights'] != body.weights:
                raise ValueError('The selected split changed. Reapply the balanced shares or save manual shares.')
            result['optimization'] = dict(method='NSGA-II', seed=search['seed'],
                                          generations=search['generations'], population=search['population'],
                                          index=search['balanced']['score'], verification=search['verification'],
                                          targets=search['targets'], scores=search['scores'],
                                          harmonic=search['balanced'].get('harmonic'), version=2)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return store.update(case_id, body.revision, dict(batch=result, stage='C7'), 'C7 batch scenario saved')


class RankingRequest(Revision):
    weights: list[float] | None = None


@app.post('/api/cases/{case_id}/ranking-preview')
def ranking_preview(case_id: str, body: RankingRequest):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'Case changed. Reopen it before comparing shares.')
    if not case.get('combination'):
        raise HTTPException(422, 'Save a C6 combination before comparing shares.')
    try:
        return disease_context.preview(case, body.weights)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

class BlendSearchRequest(Revision):
    disease_id: str = Field(min_length=1,max_length=160)
    weights: list[float] = Field(min_length=2,max_length=100)


@app.post('/api/cases/{case_id}/blend-search')
def search_blend(case_id: str, body: BlendSearchRequest):
    from .blend_search import optimize
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'Case changed. Reopen it before optimizing.')
    try:
        return optimize(case, body.disease_id, body.weights)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class AssociationSearchRequest(RankingRequest):
    disease_ids: list[str] = Field(min_length=1, max_length=5)


@app.post('/api/cases/{case_id}/association-search')
def compare_associations(case_id: str, body: AssociationSearchRequest):
    from .blend_search import compare
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'Case changed. Reopen the case for updated scores.')
    try:
        return compare(case, body.disease_ids, body.weights)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post('/api/cases/{case_id}/batch-through-report')
def run_batch_through_report(case_id: str, body: BatchRequest):
    # Use the same validated transitions as the individual process forms.
    with store.atomic_run():
        batch = save_batch(case_id, body)
        control = 30.8 if body.disease_id == studies.FIBROMYALGIA else 30
        study = studies.nonclinical(case_id, studies.Study(
            revision=batch['revision'], seed=42, signals=[0.] * len(batch['batch']['ingredients']),
            noise=5, interaction=2, replicates=20))
        trial = studies.trial(case_id, studies.Trial(
            revision=study['revision'], seed=42, event=5, dropout=10, control=control, response=control,
            threshold=5, n1=20, n2=60, n3=200, monthly=40, cost=100, budget=70000, design='Base'))
        return studies.readiness(case_id, studies.Audit(
            revision=trial['revision'], observed=0, events=0, trigger=5, note=''))
