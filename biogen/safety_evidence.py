"""Endpoint evidence for Process 6, with search leads kept separate from measurements."""

from concurrent.futures import ThreadPoolExecutor
import re

import httpx
from rdkit import Chem

from .molecular_evidence import chembl, exact_activity, response_json

EUROPE_PMC = 'https://www.ebi.ac.uk/europepmc/webservices/rest/search'
SEARCH_TERMS = {
    'hERG': 'hERG OR KCNH2 OR "potassium channel"',
    'DILI': 'hepatotoxicity OR "liver injury" OR "hepatic toxicity" OR "liver toxicity" OR "hepatocellular injury"',
    'AMES': '"Ames test" OR mutagenicity',
    'HIA_Hou': '"intestinal absorption" OR "oral absorption"',
    'Solubility_AqSolDB': '"aqueous solubility" OR "water solubility"',
    'Caco2_Wang': 'Caco-2 OR "intestinal permeability"',
    'Half_Life_Obach': '"half-life" OR "elimination half-life"',
}

ORGAN_SEARCH_TERMS = {
    'organ_brain': '"blood brain barrier" OR neurotoxicity OR "brain distribution"',
    'organ_lungs': 'pulmonary toxicity OR lung injury OR pneumotoxicity',
    'organ_stomach': '"gastric toxicity" OR "gastric injury" OR gastrotoxicity',
    'organ_pancreas': 'pancreatitis OR "pancreatic toxicity" OR "pancreatic injury"',
    'organ_kidneys': 'nephrotoxicity OR "kidney injury" OR "renal toxicity"',
    'organ_intestines': '"intestinal toxicity" OR "intestinal injury" OR "intestinal permeability"',
    'organ_bladder': '"bladder toxicity" OR "bladder injury" OR "urothelial toxicity" OR cystitis',
}
SEARCH_TERMS.update(ORGAN_SEARCH_TERMS)


def search_names(client, compound, key):
    names = [compound['name']]
    cid = None
    status = 'not_available'
    if key:
        try:
            response = client.get(f'https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/inchikey/{key}/synonyms/JSON')
            if response.status_code == 404:
                status = 'no_match'
            else:
                info = response_json(response)['InformationList']['Information']
                if len(info) == 1:
                    cid = int(info[0]['CID'])
                    status = 'found'
                    for name in info[0].get('Synonym', []):
                        if (3 <= len(name) <= 80 and re.search(r'[a-zA-Z]{3}', name)
                                and not re.search(r'[:;|]|[A-Z]{2,}[- ]?\d{3,}|\d{4,}', name)):
                            names.append(name)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            status = 'source_unavailable'
    terms = {}
    for name in names:
        term = re.sub(r'[^\w .,+-]', ' ', name).strip()
        if term:
            terms.setdefault(term.casefold(),term)
    return list(terms.values())[:8], cid, status


def literature(client, names, endpoint, *, scope="title_abstract"):
    if isinstance(names, str):
        names = [names]
    if scope == 'related':
        query = f'TITLE_ABS:({SEARCH_TERMS[endpoint]}) AND PUB_TYPE:review'
    else:
        field = 'TITLE_ABS:' if scope == 'title_abstract' else ''
        query = '(' + ' OR '.join(f'{field}"{term}"' for term in names) + ')'
        if endpoint:
            query += f' AND TITLE_ABS:({SEARCH_TERMS[endpoint]})'
    data = response_json(client.get(EUROPE_PMC, params=dict(query=query, pageSize=5, format='json')))
    rows = [dict(title=row.get('title', ''), year=row.get('pubYear'), journal=row.get('journalTitle'),
                 url=f'https://europepmc.org/article/{row["source"]}/{row["id"]}')
            for row in data['resultList']['result'] if row.get('source') and row.get('id')]
    return dict(status='found' if rows else 'no_hits', rows=rows, query=query, hit_count=data['hitCount'], scope=scope)


def herg_measurements(client, compound):
    molecule = Chem.MolFromSmiles(compound['smiles'])
    key = Chem.MolToInchiKey(molecule) if molecule else ''
    results = exact_activity(client, key, 'CHEMBL240')
    rows = []
    assays = {}
    for row in results.get('rows', []):
        assay_id = row['assay_chembl_id']
        if not assay_id:
            continue
        if assay_id not in assays:
            try:
                assays[assay_id] = chembl(client, f'assay/{assay_id}')
            except (httpx.HTTPError, ValueError):
                assays[assay_id] = {}
        assay = assays[assay_id]
        rows.append(dict(assay=assay.get('description'), species=assay.get('assay_organism'),
                         metric=row['standard_type'], relation=row['standard_relation'],
                         value=row['standard_value'], units=row['standard_units'],
                         url=f'https://www.ebi.ac.uk/chembl/explore/assay/{assay_id}',
                         citation_url=f'https://www.ebi.ac.uk/chembl/explore/document/{row["document_chembl_id"]}'
                         if row.get('document_chembl_id') else None))
    return dict(status='found' if rows else 'no_measurements', rows=rows,
                molecule_id=results.get('molecule_id'), match=results.get('status'), examined=results.get('searched', 0), available=results.get('total', 0))


def lookup(compound, endpoint):
    def fetch(operation, *args, **kwargs):
        try:
            return operation(client, *args, **kwargs)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return dict(status='source_unavailable', rows=[])

    mol = Chem.MolFromSmiles(compound['smiles'])
    key = Chem.MolToInchiKey(mol) if mol else ''
    with httpx.Client(timeout=8, follow_redirects=True) as client, ThreadPoolExecutor(3) as pool:
        assays = pool.submit(fetch, herg_measurements, compound) if endpoint == 'hERG' else None
        names, cid, status = search_names(client, compound, key)
        papers = fetch(literature, names, endpoint)
        if papers['status'] == 'no_hits':
            papers = fetch(literature, names, endpoint, scope='full_record')
        measurements = assays.result() if assays else dict(status='literature_review_required', rows=[])
        context = related = None
        if not papers['rows'] and not measurements['rows']:
            compound_search = pool.submit(fetch, literature, names, None, scope='full_record')
            related = fetch(literature, [], endpoint, scope='related')
            context = compound_search.result()
            # Europe PMC can return the same indexed article in both searches.
            compound_urls = {row['url'] for row in context['rows']}
            related['rows'] = [row for row in related['rows'] if row['url'] not in compound_urls]
        return dict(literature=papers, compound_context=context, related_context=related,
                    searched_names=names, pubchem_cid=cid, synonym_status=status, inchikey=key,
                    measurements=measurements)
