"""Local, provenance-pinned GenYOLO-Leaf instance segmentation."""

from functools import lru_cache
import hashlib
from importlib.metadata import version
import json
import os
from threading import Lock
import time
import uuid

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .settings import DATA, MODELS
from .part_profiles import normalize_part, PART_TERMS
from . import supervised_organs, organ_check, specimen_foreground

DIRECTORY = MODELS / 'yolo'
CHECKPOINT = DIRECTORY / 'genyolo_leaf_yolov11n.pt'
SOURCE = 'https://github.com/aaslihanyildirim/GenYOLO-Leaf'
MODEL_LOCK = Lock()
PART_CHECKPOINT = DIRECTORY / 'yoloe-26s-seg.pt'
PART_EMBEDDINGS = DIRECTORY / 'plant-parts.npz'
PART_PROMPTS = {'root': 0, 'bark': 1, 'seed': 2, 'flower': 3, 'fruit': 4}


@lru_cache(maxsize=1)
def part_model():
    os.environ.setdefault('YOLO_CONFIG_DIR', str(DATA / 'yolo-config'))
    import torch
    from ultralytics import YOLOE
    provenance = json.loads((DIRECTORY / 'parts-provenance.json').read_text(encoding='utf-8'))
    for file in (PART_CHECKPOINT, PART_EMBEDDINGS):
        if hashlib.sha256(file.read_bytes()).hexdigest() != provenance['sha256'][file.name]:
            raise RuntimeError('The plant-part model assets do not match their recorded checksums.')
    torch.set_num_threads(4)
    predictor = YOLOE(str(PART_CHECKPOINT))
    predictor.load_prompt_embeddings(PART_EMBEDDINGS)
    if list(predictor.names.values()) != provenance['prompts']:
        raise RuntimeError('The plant-part prompts do not match their provenance.')
    return predictor



def status():
    return dict(ready=CHECKPOINT.is_file(), model='GenYOLO-Leaf · YOLO11n-seg', source=SOURCE,
                scope='Leaf and experimental open-vocabulary plant-part segmentation',
                parts_ready=PART_CHECKPOINT.is_file() and PART_EMBEDDINGS.is_file(),
                supported_parts=list(PART_TERMS), supervised_ready=supervised_organs.ready(),
                supervised_parts=list(supervised_organs.PART_IDS),
                nonleaf_confirmation_required=True, organ_check_ready=organ_check.ready(), dataset_coverage=dataset_coverage(), species_classifier='Existing 40-label ResNet18')


@lru_cache(maxsize=1)
def model():
    os.environ.setdefault('YOLO_CONFIG_DIR', str(DATA / 'yolo-config'))
    import torch
    from ultralytics import YOLO

    provenance = json.loads((DIRECTORY / 'provenance.json').read_text(encoding='utf-8'))
    if hashlib.sha256(CHECKPOINT.read_bytes()).hexdigest() != provenance['sha256']:
        raise RuntimeError('The leaf segmentation checkpoint does not match its provenance checksum.')
    torch.set_num_threads(4)
    predictor = YOLO(str(CHECKPOINT), task='segment')
    if list(predictor.names.values()) != ['Leaf']:
        raise RuntimeError('The installed checkpoint does not have the expected leaf label.')
    return predictor


def artifact_files(result):
    if not result:
        return set()
    names = {result.get('overlay')}
    for row in result.get('leaves', []):
        names.update((row.get('mask'), row.get('crop')))
    return names - {None}


def selected(case):
    result = case.get('vision') or {}
    if (result.get('image') != case['profile'].get('image') or
            result.get('plant_part', 'leaves') != normalize_part(case['profile'].get('plant_part') or 'leaves')):
        return None
    if (result.get('requires_confirmation') or result.get('plant_part', 'leaves') != 'leaves') and result.get('confirmed_id') != result.get('selected_id'):
        return None
    return next((row for row in result.get('leaves', []) if row['id'] == result.get('selected_id')), None)


def detect(path, folder, threshold=.25, plant_part='leaves', method='auto', box=None):
    if method not in {'auto', 'background', 'guided'}:
        raise ValueError('Choose automatic detection or background separation.')
    part = normalize_part(plant_part)
    if part not in PART_TERMS:
        raise ValueError('Choose a supported plant part.')
    is_leaf = part == 'leaves'
    region_label = 'Leaf' if is_leaf else 'Unverified region'
    unavailable = False
    use_supervised = not is_leaf and part in supervised_organs.PART_IDS and supervised_organs.ready()
    info = status() if is_leaf else dict(ready=True, model='YOLOE-26s-seg · experimental',
        source='https://docs.ultralytics.com/models/yoloe/', scope='Zero-shot plant-part localization')
    if use_supervised:
        info = dict(ready=True, model='UPerNet-Swin · supervised plant organs', source='https://huggingface.co/farmaieu/upernet-swin-small-finetuned-plantorgans', scope='Dataset-trained organ segmentation; mask review required')
    with Image.open(path) as source:
        original = ImageOps.exif_transpose(source).convert('RGB')
    image = original.copy()
    image.thumbnail((1200, 1200))
    pixels = np.asarray(image)
    started = time.perf_counter()
    if unavailable or method in {'background', 'guided'}:
        objects=[]
        info=dict(ready=False, model='No trained specimen detector',source='https://github.com/Osamahfm/BIO-GEN',scope='Researcher-drawn specimen regions only')
    elif use_supervised:
        objects=supervised_organs.regions(image,part,threshold)
    else:
        with MODEL_LOCK:
            predictor = model() if is_leaf else part_model()
            if not is_leaf:
                # Configure only the requested part, avoiding competition with unrelated prompt classes.
                import torch
                with np.load(PART_EMBEDDINGS, allow_pickle=False) as prompts:
                    index = PART_PROMPTS[part]
                    embedding = torch.from_numpy(prompts['embeddings'][:, index:index+1].copy())
                    predictor.set_classes([str(prompts['names'][index])], embedding)
            result = predictor.predict(pixels[:, :, ::-1], imgsz=640, conf=threshold, device='cpu',
                                     classes=None,
                                     max_det=50, verbose=False, save=False)[0]
        elapsed = round((time.perf_counter() - started) * 1000)
        contours = [] if result.masks is None else result.masks.xy
        scores = result.boxes.conf.cpu().tolist()
        objects = []
        for contour, score in zip(contours, scores, strict=True):
            polygon = np.rint(contour).astype(np.int32)
            polygon[:, 0] = np.clip(polygon[:, 0], 0, image.width - 1)
            polygon[:, 1] = np.clip(polygon[:, 1], 0, image.height - 1)
            mask = np.zeros((image.height, image.width), dtype=np.uint8)
            cv2.fillPoly(mask, [polygon], 255)
            area = int(np.count_nonzero(mask))
            if area < 64:
                continue
            x, y, w, h = cv2.boundingRect(polygon)
            objects.append((area, mask, score, (x, y, x + w, y + h)))
    fallback = False
    background_note = None
    if not objects:
        objects, background_note = specimen_foreground.guided(image, box) if method == 'guided' else specimen_foreground.propose(image)
        fallback = bool(objects)
        if fallback:
            region_label = 'Unverified foreground'
            info = dict(ready=True, model=('Guided specimen separation · OpenCV' if method == 'guided' else 'Plain-background separation · OpenCV'),
                source='https://docs.opencv.org/4.x/', scope='Colour-based foreground proposal; no organ identity inferred')
            unavailable = False
    elapsed = round((time.perf_counter() - started) * 1000)
    objects.sort(key=lambda row: -row[0])
    overlay = pixels.copy()
    leaves = []
    created = []
    try:
        for index, (area, mask, score, box) in enumerate(objects, 1):
            mask_file = uuid.uuid4().hex + '-overlay.png'
            crop_file = uuid.uuid4().hex + '.jpg'
            Image.fromarray(mask).save(folder / mask_file)
            created.append(folder / mask_file)
            isolated = pixels.copy()
            isolated[mask == 0] = [245, 247, 240]
            Image.fromarray(isolated).crop(box).save(folder / crop_file, quality=94)
            created.append(folder / crop_file)
            colour = np.array(([44, 142, 105], [85, 145, 190], [172, 128, 57], [133, 102, 180])[index % 4])
            overlay[mask > 0] = (pixels[mask > 0] * .65 + colour * .35).astype('uint8')
            leaves.append(dict(label=region_label, id=index, score=round(score, 5), score_kind='not_applicable' if fallback else 'model_score', box=[round(v / scale, 6)
                               for v, scale in zip(box, [image.width, image.height] * 2)],
                               mask=mask_file, crop=crop_file, pixel_area=area,
                               image_percent=round(area / mask.size * 100, 2),
                               touches_frame=bool(box[0] <= 3 or box[1] <= 3 or box[2] >= image.width - 3 or box[3] >= image.height - 3)))
        preview = Image.fromarray(overlay)
        drawing = ImageDraw.Draw(preview)
        font = ImageFont.load_default(size=max(12, image.width // 38))
        for leaf in leaves:
            box = [round(value * scale) for value, scale in zip(leaf['box'], [image.width, image.height] * 2)]
            drawing.rectangle(box, outline='#174d3b', width=2)
            label = f"{region_label} {leaf['id']}" if fallback else f"{region_label} {leaf['id']} · {leaf['score']:.0%}"
            label_box = drawing.textbbox((box[0] + 4, box[1] + 3), label, font=font)
            drawing.rectangle((box[0], box[1], label_box[2] + 4, label_box[3] + 3), fill='#174d3b')
            drawing.text((box[0] + 4, box[1] + 3), label, font=font, fill='white')
        if not is_leaf and organ_check.ready():
            crops=[]
            for row in leaves:
                with Image.open(folder / row['crop']) as crop:
                    crops.append(crop.convert('RGB'))
            checks=organ_check.check_images(crops, part)
            for row,check in zip(leaves, checks, strict=True):
                row['organ_check']=check
        overlay_file = uuid.uuid4().hex + '-overlay.png'
        preview.save(folder / overlay_file)
        created.append(folder / overlay_file)
        return dict(**info, plant_part=part, experimental=not is_leaf and not use_supervised, requires_confirmation=not is_leaf or fallback, requested_method=method, selection_box=box, segmentation_method=('guided' if method == 'guided' else 'background') if fallback else 'model', background_note=background_note, unavailable=unavailable, confirmed_id=None, image=path.name, threshold=threshold, leaves=leaves,
                    overlay=overlay_file, selected_id=None, elapsed_ms=elapsed,
                    analysed_size=[image.width, image.height], original_size=list(original.size),
                    runtime_version=version('transformers') if use_supervised else version('ultralytics'),
                    limitations=['Detection scores concern region localization; they are not species or specimen-quality probabilities.',
                                 'Missed, overlapping and partly hidden specimens can affect the mask. Inspect the overlay.',
                                 'Background separation detects contrast, not a botanical organ. Shadows and unrelated objects may be included.',
                                 ('Dedicated leaf model; species suggestions use the separate leaf classifier.' if is_leaf else
                                  'Experimental text-prompt localization; no part-specific accuracy has been measured. Verify the region or outline it in Process 2.')])
    except Exception:
        for file in created:
            file.unlink(missing_ok=True)
        raise


def dataset_coverage():
    from .settings import ROOT
    path=ROOT/'data/reference/plant-part-datasets.json'
    if not path.is_file():return {}
    data=json.loads(path.read_text(encoding='utf-8'))
    for part,row in data.get('parts',{}).items():
        for source in row.get('datasets',[]):
            source['available_locally']=(ROOT/source['local_manifest']).is_file() if source.get('local_manifest') else False
    return {part: row for part,row in data.get('parts',{}).items() if part in PART_TERMS}
