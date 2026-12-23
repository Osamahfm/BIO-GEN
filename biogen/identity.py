"""Independent Process 1 YOLO localisation, visual cross-check and cited review."""
import hashlib
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image, ImageOps
from . import profiling, vision, identity_evidence, part_species


def leaf_views(path):
    """Transient crops only: do not read or mutate Process 2 region state."""
    views=[]
    with Image.open(path) as source:
        original=ImageOps.exif_transpose(source).convert('RGB')
    with TemporaryDirectory(prefix='biogen-identity-') as folder:
        detection=vision.detect(path,Path(folder),threshold=.35,plant_part='leaves')
        if detection.get('segmentation_method')!='model':
            return [],dict(status='no_leaf_detection',model=detection['model'],regions=0)
        for region in detection['leaves']:
            if not .5 <= region['image_percent'] <= 85 or region['touches_frame']:
                continue
            # Classify actual pixels with a little context, rather than the mask's
            # synthetic pale background, which differs from species training images.
            x1,y1,x2,y2=region['box']
            dx,dy=(x2-x1)*.15,(y2-y1)*.15
            bounds=(round(max(0,x1-dx)*original.width),round(max(0,y1-dy)*original.height),
                    round(min(1,x2+dx)*original.width),round(min(1,y2+dy)*original.height))
            crop=Path(folder)/f'identity-context-{region["id"]}.png'
            original.crop(bounds).save(crop)
            if not profiling.has_green_tissue(crop):continue
            result=profiling.identify(crop)
            views.append(dict(region_id=region['id'],detector_score=region['score'],
                image_percent=region['image_percent'],crop_scope='YOLO bounding region with original context',predictions=result['predictions']))
            if len(views)>=3:break
        return views,dict(status='detected' if views else 'no_reviewable_leaf',
            model=detection['model'],regions=len(detection['leaves']))


def identify(path):
    result=profiling.identify(path)
    views=[]
    try:
        views,detection=leaf_views(path)
    except (OSError,RuntimeError,ImportError,ValueError) as error:
        detection=dict(status='unavailable',message='Leaf localisation could not run; whole-photo suggestions remain unverified.')
    predictions=result['predictions']
    top=predictions[0]
    votes=[v['predictions'][0]['label'] for v in views if v['predictions']]
    agreement=bool(votes) and all(v==top['label'] for v in votes)
    reasons=[]
    if not views:reasons.append('No suitable YOLO leaf crop was available for a second view.')
    elif not agreement:reasons.append('The whole photo and detected leaf crops disagree on the leading species label.')
    if top.get('requires_scientific_confirmation'):reasons.append('The leading class label is taxonomically ambiguous.')
    margin=top['score']-(predictions[1]['score'] if len(predictions)>1 else 0)
    if top['score'] < .70 or margin < .20:reasons.append('The model score or separation between candidates is below the prototype review threshold.')
    secondary=None
    if part_species.ready('leaves'):
        try:
            secondary=part_species.identify(path,'leaves')
            # Only compare overlapping scientific labels; the five-species head
            # must never rule out species outside its own training coverage.
            covered=secondary['part_model']['labels']
            if top['scientific_name'] in covered and secondary['predictions'][0]['scientific_name']!=top['scientific_name']:
                reasons.append('The independent medicinal-leaf species head disagrees with the broad leaf model.')
        except (OSError,RuntimeError,ImportError,ValueError):
            reasons.append('The additional medicinal-leaf species check is unavailable.')
    evidence=identity_evidence.review(predictions,'leaves')
    # Withhold a primary suggestion when evidence is weak; preserve candidate scores for review.
    return dict(result,plant_part='leaves',image_scope='Whole photograph',selected_leaf_id=None,detector_score=None,
        input_image_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),pipeline_version='yolo-cited-review-v1',
        identification_method='YOLO leaf localisation + ResNet18 species cross-check + cited retrieval',
        identity_status='review_required' if reasons else 'consistent_suggestion',
        primary_suggestion=None if reasons else top['scientific_name'],review_reasons=reasons,
        secondary_species_check=secondary,crop_views=views,view_agreement=agreement,localisation=detection,evidence_review=evidence,
        decision_policy=dict(score_threshold=.70,margin_threshold=.20,scope='Prototype heuristics, not calibrated accuracy guarantees.'),
        verification_status='researcher_confirmation_required')


def reference_review(species,part):
    rows=[dict(scientific_name=species,display_name=species,score=None)] if species.strip() else []
    return dict(plant_part=part,identity_status='unsupported_image_model',
        message='No trained species classifier is installed for this plant part. Retrieved names are supplied by the researcher, not inferred from the photo.',
        evidence_review=identity_evidence.review(rows,part),species_hint=species)
