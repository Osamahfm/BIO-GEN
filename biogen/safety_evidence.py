"""Endpoint evidence for Process 6, with search leads kept separate from measurements."""

import re

import httpx
from rdkit import Chem

from .molecular_evidence import chembl, exact_activity, response_json

EUROPE_PMC = 'https://www.ebi.ac.uk/europepmc/webservices/rest/search'
SEARCH_TERMS = {
    'hERG': 'hERG OR KCNH2 OR "potassium channel"',
    'DILI': 'hepatotoxicity OR "liver injury"',
    'AMES': '"Ames test" OR mutagenicity',
    'HIA_Hou': '"intestinal absorption" OR "oral absorption"',
    'Solubility_AqSolDB': '"aqueous solubility" OR "water solubility"',
    'Caco2_Wang': 'Caco-2 OR "intestinal permeability"',
    'Half_Life_Obach': '"half-life" OR "elimination half-life"',
}


def literature(client, name, endpoint):
    # Quote the candidate term and strip characters with query-language meaning.
    term = re.sub(r'[^\w .,+-]', ' ', name).strip()
    query = f'TITLE_ABS:"{term}" AND ({SEARCH_TERMS[endpoint]})'
    data = response_json(client.get(EUROPE_PMC, params=dict(query=query, pageSize=5, format='json')))
    rows = [dict(title=row.get('title', ''), year=row.get('pubYear'), journal=row.get('journalTitle'),
                 url=f'https://europepmc.org/article/{row["source"]}/{row["id"]}')
            for row in data['resultList']['result'] if row.get('source') and row.get('id')]
    return dict(status='found' if rows else 'no_hits', rows=rows, query=query, hit_count=data['hitCount'])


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
            assays[assay_id] = chembl(client, f'assay/{assay_id}')
        assay = assays[assay_id]
        rows.append(dict(assay=assay.get('description'), species=assay.get('assay_organism'),
                         metric=row['standard_type'], relation=row['standard_relation'],
                         value=row['standard_value'], units=row['standard_units'],
                         url=f'https://www.ebi.ac.uk/chembl/explore/assay/{assay_id}',
                         citation_url=f'https://www.ebi.ac.uk/chembl/explore/document/{row["document_chembl_id"]}'
                         if row.get('document_chembl_id') else None))
    return dict(status='found' if rows else 'no_measurements', rows=rows,
                examined=results.get('searched', 0), available=results.get('total', 0))


def lookup(compound, endpoint):
    def fetch(operation, *args):
        try:
            return operation(client, *args)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return dict(status='source_unavailable', rows=[])

    with httpx.Client(timeout=8, follow_redirects=True) as client:
        return dict(literature=fetch(literature, compound['name'], endpoint),
                    measurements=fetch(herg_measurements, compound) if endpoint == 'hERG'
                    else dict(status='literature_review_required', rows=[]))
