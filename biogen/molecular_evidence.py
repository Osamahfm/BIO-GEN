"""Look up evidence without blending it into the C5 model score."""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import json
import re

import httpx
from rdkit import Chem, DataStructs

from .molecular import DIRECTORY, FINGERPRINT

CHEMBL = 'https://www.ebi.ac.uk/chembl/api/data'
OPEN_TARGETS = 'https://api.platform.opentargets.org/api/v4/graphql'
UNIPROT = 'https://rest.uniprot.org/uniprotkb'
POTENCY_TYPES = 'EC50,IC50,Ki,Kd,XC50,AC50,Potency'
CONTEXT_LIMIT = 60


def response_json(response):
    response.raise_for_status()
    return response.json()


def chembl(client, resource, **params):
    return response_json(client.get(f'{CHEMBL}/{resource}.json', params=params))


def graphql(client, query, **variables):
    payload = response_json(client.post(OPEN_TARGETS, json={'query': query, 'variables': variables}))
    if payload.get('errors') or not payload.get('data'):
        raise ValueError('Open Targets returned an incomplete response.')
    return payload['data']


def exact_activity(client, key, target):
    if not key:
        return {'status': 'structure_key_unavailable'}
    response = client.get(f'{CHEMBL}/molecule/{key}.json')
    if response.status_code == 404:
        return {'status': 'no_exact_structure'}
    match = response_json(response)
    if (match.get('molecule_structures') or {}).get('standard_inchi_key') != key:
        return {'status': 'no_exact_structure'}
    molecule_id = match['molecule_chembl_id']
    data = chembl(client, 'activity', molecule_chembl_id=molecule_id, target_chembl_id=target, limit=50)
    fields = ('activity_id', 'standard_type', 'standard_relation', 'standard_value', 'standard_units',
              'assay_chembl_id', 'document_chembl_id', 'molecule_chembl_id')
    rows = []
    for row in data['activities']:
        if (row.get('target_chembl_id') == target and row.get('molecule_chembl_id') == molecule_id
                and row.get('standard_value') is not None and not row.get('data_validity_comment')
                and not row.get('potential_duplicate')):
            rows.append({field: row.get(field) for field in fields})
    return dict(status='found' if rows else 'no_activity', rows=rows[:8], molecule_id=molecule_id, eligible_in_sample=len(rows),
                searched=len(data['activities']), total=data.get('page_meta', {}).get('total_count', len(rows)))


def normalized(text):
    return re.sub(r'[^\w]+', ' ', text.casefold()).strip()


@lru_cache(maxsize=1)
def protein_accessions():
    path = DIRECTORY / 'target_proteins.json'
    return json.loads(path.read_text(encoding='utf-8-sig'))['accessions'] if path.is_file() else {}


def target_disease(client, target, organism, indication):
    if organism != 'Homo sapiens':
        return {'status': 'human_targets_only'}
    if not indication.strip():
        return {'status': 'no_indication'}
    disease_hits = graphql(client, '''
        query($name:String!) {
          search(queryString:$name,entityNames:["disease"],page:{index:0,size:10}) {
            hits { id name }
          }
        }
    ''', name=indication)['search']['hits']
    exact = [hit for hit in disease_hits if normalized(hit['name']) == normalized(indication)]
    if len(exact) != 1:
        return {'status': 'disease_unmapped', 'suggestions': disease_hits[:3]}
    disease = exact[0]
    mapping = map_gene(client, target)
    if 'gene' not in mapping:
        return mapping
    gene = mapping['gene']
    result = graphql(client, '''
        query($disease:String!, $genes:[String!]!) {
          disease(efoId:$disease) {
            evidences(ensemblIds:$genes,size:5) { count rows { id datasourceId datatypeId score literature } }
          }
        }
    ''', disease=disease['id'], genes=[gene])['disease']
    if result is None:
        return {'status': 'disease_unmapped'}
    records = result['evidences']
    return dict(status='found' if records['count'] else 'no_disease_evidence', disease=disease, gene=gene,
                count=records['count'], rows=records['rows'],
                source_url=f'https://platform.opentargets.org/evidence/{gene}/{disease["id"]}')


def reference_similarity(client, mol, key, target):
    # The upstream weights do not ship a training membership list. Use an
    # explicitly labelled sample of standardised assays as reference context.
    data = chembl(client, 'activity', target_chembl_id=target, standard_units='nM',
                  standard_type__in=POTENCY_TYPES, pchembl_value__isnull='false',
                  data_validity_comment__isnull='true', potential_duplicate=0,
                  assay_type='B', order_by='activity_id', limit=CONTEXT_LIMIT)
    query = FINGERPRINT.GetFingerprint(mol)
    seen = set()
    nearest = None
    for row in data['activities']:
        if row.get('target_chembl_id') != target or not row.get('canonical_smiles'):
            continue
        reference = Chem.MolFromSmiles(row['canonical_smiles'])
        if not reference:
            continue
        ref_key = Chem.MolToInchiKey(reference)
        if not ref_key or ref_key == key or ref_key in seen:
            continue
        seen.add(ref_key)
        value = DataStructs.TanimotoSimilarity(query, FINGERPRINT.GetFingerprint(reference))
        if nearest is None or value > nearest['similarity']:
            nearest = dict(similarity=value, molecule_id=row['molecule_chembl_id'],
                           document_id=row.get('document_chembl_id'))
    if nearest:
        nearest['similarity'] = round(nearest['similarity'], 3)
    return dict(status='found' if nearest else 'no_reference', training_membership='unverified',
                reference_count=len(seen), assay_limit=CONTEXT_LIMIT, nearest=nearest)


def lookup(prediction, target):
    mol = Chem.MolFromSmiles(prediction['compound']['smiles'])
    key = Chem.MolToInchiKey(mol) if mol else ''

    def fetch(operation, *args):
        try:
            return operation(client, *args)
        except (httpx.HTTPError, OSError, ValueError, KeyError, TypeError, AttributeError):
            return {'status': 'source_unavailable'}

    with httpx.Client(timeout=12, follow_redirects=True) as client, ThreadPoolExecutor(max_workers=3) as pool:
        assays = pool.submit(fetch, exact_activity, key, target['id'])
        disease = pool.submit(fetch, target_disease, target['id'], target['organism'], prediction['indication'])
        similarity = pool.submit(fetch, reference_similarity, mol, key, target['id']) if mol else None
        return dict(activity=assays.result(), disease=disease.result(),
                    similarity=similarity.result() if similarity else {'status': 'structure_key_unavailable'})



def map_gene(client, target):
    accession = protein_accessions().get(target)
    if not accession:
        try:
            components = chembl(client, f'target/{target}')['target_components']
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code < 500:
                raise
            candidates = chembl(client, 'target', target_chembl_id__in=target, limit=5)['targets']
            components = next((row['target_components'] for row in candidates if row['target_chembl_id'] == target), [])
        accessions = {row['accession'] for row in components if row.get('accession')}
        if len(accessions) != 1:
            return {'status': 'protein_unmapped'}
        accession = next(iter(accessions))
    protein = response_json(client.get(f'{UNIPROT}/{accession}.json'))
    gene_ids = {prop['value'].split('.')[0] for xref in protein.get('uniProtKBCrossReferences', [])
                if xref['database'] == 'Ensembl' for prop in xref.get('properties', [])
                if prop['key'] == 'GeneId' and prop['value'].startswith('ENSG')}
    if len(gene_ids) != 1:
        return {'status': 'protein_unmapped'}
    return {'gene': next(iter(gene_ids))}


def associated_diseases(target):
    try:
        with httpx.Client(timeout=15, follow_redirects=True) as client:
            gene = map_gene(client, target)['gene']
            data = graphql(client, '''
                query($gene:String!) {
                  target(ensemblId:$gene) {
                    associatedDiseases(enableIndirect:false,page:{index:0,size:100}) {
                      rows { score disease { id name isTherapeuticArea resolvedAncestors { name } therapeuticAreas { name } directLocations { name } indirectLocations { name } } }
                    }
                  }
                }
            ''', gene=gene)
            return gene, data['target']['associatedDiseases']['rows']
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return None


def checked_activity(key, target):
    try:
        with httpx.Client(timeout=15, follow_redirects=True) as client:
            return exact_activity(client, key, target)
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return {'status': 'lookup_failed'}
