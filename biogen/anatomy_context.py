"""Resolve body context without assigning a site of drug action."""
import json
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

# Match entire ontology labels only. Unrecognised categories stay unassigned.
ORGANS = """brain|spinal cord|mouth|skin|head|face|ear|eye|kidney|liver|bladder|urinary bladder|lung|heart|breast|pancreas|stomach|prostate|thyroid gland|pituitary gland|placenta|uterus|cervix|ovary|bone|muscle|musculature|skeletal muscle|muscle tissue|retina|optic nerve|cornea|nasal cavity|bile duct|aorta|aortic valve|cardiac ventricle|basal ganglia|vertebral column|skull|colon|small intestine|intestine|esophagus|trachea|tooth|spleen|gallbladder|adrenal gland|testis|vagina|tongue|throat|larynx|joint|lymph node|blood vessel|bone marrow|thymus|appendix|duodenum|rectum|urethra|ureter|hippocampus|cerebellum|thalamus""".split('|')
SYSTEMS = """central nervous system|peripheral nervous system|nervous system|cardiovascular system|digestive system|gastrointestinal tract|respiratory system|respiratory tract|lower respiratory tract|upper respiratory tract|upper digestive tract|urinary system|musculoskeletal system|skeletal system|endocrine system|immune system|reproductive system|male reproductive system|female reproductive system|genital system|vasculature|integument|biliary tract|abdominal organs""".split('|')


def terms(labels):
    return {pattern.format(label): label.capitalize() for label in labels
            for pattern in ('{} disorder', '{} disease', 'abnormality of the {}')}


SPECIFIC = {**terms(ORGANS), 'myocardial disorder':'Heart muscle', 'colonic disorder':'Colon',
            'ovarian disorder':'Ovary', 'uterine disorder':'Uterus', 'retinal disorder':'Retina',
            'bronchial disorder':'Bronchi', 'cerebellar disorder':'Cerebellum',
            'thalamic disorder':'Thalamus', 'aortic disorder':'Aorta', 'renal disorder':'Kidney',
            'urinary bladder disorder':'Bladder', 'cardiac disorder':'Heart'}
BROAD = {**terms(SYSTEMS), 'cardiovascular disorder':'Cardiovascular system',
         'gastrointestinal disease':'Gastrointestinal tract', 'vascular disorder':'Blood vessels',
         'neuromuscular disease':'Nerves and muscles', 'respiratory or thoracic disease':'Respiratory system / thorax'}


@lru_cache(maxsize=1)
def snapshot():
    path = Path(__file__).resolve().parents[1] / 'data/reference/anatomy-ancestors.json'
    return json.loads(path.read_text('utf8'))['ancestors'] if path.is_file() else {}


def relevant(ancestors):
    return sorted({a['name'] for a in ancestors if a['name'].casefold() in SPECIFIC
                   or a['name'].casefold() in BROAD})


def resolve(row):
    if row.get('sites'):
        return dict(label=', '.join(row['sites']), basis=row.get('site_basis') or
                    ('Reference' if row.get('site_reference') else 'Direct location'))
    if row.get('indirect'):
        return dict(label=', '.join(row['indirect']), basis='Indirect location')
    ancestors = row.get('anatomical_ancestors')
    if ancestors is None:
        ancestors = snapshot().get(row['id'], [])
    names = [n.casefold() for n in [row['name'], *ancestors]]
    specific = sorted({SPECIFIC[n] for n in names if n in SPECIFIC})
    if specific:
        return dict(label=', '.join(specific), basis='Ontology class')
    broad = {BROAD[n] for n in names + [a.casefold() for a in row.get('areas', [])] if n in BROAD}
    if broad:
        if broad.intersection({'Peripheral nervous system','Central nervous system'}):
            broad.discard('Nervous system')
        return dict(label=', '.join(sorted(broad)), basis='System only')
    return dict(label='Unmapped', basis='Unknown')


def enrich(row):
    ctx = resolve(row)
    row['site_basis'] = ctx['basis']
    row['site_label'] = ctx['label']
    if ctx['basis'] in ('Indirect location', 'Ontology class'):
        row['sites'] = [ctx['label']]
    if ctx['basis'] != 'Unknown':
        row.setdefault('site_reference', 'https://platform.opentargets.org/disease/'+quote(row['id'],safe=''))
