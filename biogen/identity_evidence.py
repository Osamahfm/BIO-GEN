"""Local, cited retrieval and deterministic synthesis for identity review.

No disease, medicinal-use or part-availability text influences visual ranking.
Taxonomy matches validate names, never specimens or training-label mappings.
"""
import hashlib
import json
from functools import lru_cache
from .settings import ROOT
from . import part_profiles


@lru_cache(maxsize=1)
def index():
    from sklearn.feature_extraction.text import TfidfVectorizer
    taxonomy = ROOT/'data/reference/identity-taxonomy.json'
    rows = json.loads(taxonomy.read_text(encoding='utf-8'))['records'] if taxonomy.is_file() else []
    docs=[]
    for record in rows:
        data=record.get('response',{})
        if data.get('matchType')!='EXACT' or data.get('rank')!='SPECIES':
            continue
        name=record['query']
        text=f"GBIF taxonomic name: {data.get('scientificName',name)}. Family: {data.get('family','not supplied')}. Taxonomic status: {data.get('status','not supplied')}."
        docs.append(dict(species=name,part=None,kind='taxonomy',title=f'GBIF taxonomy · {name}',
            text=text,url=f"https://www.gbif.org/species/{data['usageKey']}",request_url=record['request_url'],
            retrieved_at=record['retrieved_at'],source_sha256=record['sha256'],
            taxonomic_status=data.get('status'),canonical_name=data.get('canonicalName'),family=data.get('family')))
    for row in part_profiles.catalog():
        image=row.get('image')
        if image:
            docs.append(dict(species=row['species'],part=row['part'],kind='reference_image',title=image['label'],
                text=f"Curated reference image labelled {row['species']}, {row['part']}. This link has not been compared visually with the uploaded specimen.",
                url=image['url'],preview=image.get('preview'),scope='Locally curated image link; not independent authentication.'))
    for doc in docs:
        doc['id']='identity-'+hashlib.sha256((doc['species']+doc['url']).encode()).hexdigest()[:16]
    vectorizer=TfidfVectorizer(ngram_range=(1,2),lowercase=True)
    matrix=vectorizer.fit_transform([d['species']+' '+d['title']+' '+d['text'] for d in docs]) if docs else None
    return docs,vectorizer,matrix


def retrieve(species,part,limit=3):
    """Rank only exact candidate-species documents; never leak a related species."""
    part=part_profiles.normalize_part(part)
    docs,vectorizer,matrix=index()
    if matrix is None or not species.strip():return []
    similarity=(matrix@vectorizer.transform([species+' '+part]).T).toarray().ravel()
    eligible=[(i,d) for i,d in enumerate(docs)
              if part_profiles.species_key(d['species'])==part_profiles.species_key(species)
              and (d['part'] is None or d['part']==part)]
    return [dict(d,retrieval_score=round(float(similarity[i]),5))
            for i,d in sorted(eligible,key=lambda row:-similarity[row[0]])[:limit]]


def review(predictions,part):
    candidates=[]
    for candidate in predictions[:3]:
        species=candidate.get('scientific_name','')
        ambiguous=candidate.get('requires_scientific_confirmation',False)
        evidence=[] if ambiguous else retrieve(species,part)
        taxonomy=next((d for d in evidence if d['kind']=='taxonomy'),None)
        references=[d for d in evidence if d['kind']=='reference_image']
        gaps=[]
        if ambiguous:gaps.append('The dataset label does not resolve one exact scientific species.')
        if not taxonomy:gaps.append('No exact-species taxonomy record is available in the installed index.')
        if not references:gaps.append('No reference image for this species and plant part is installed.')
        sentence=(f"The image classifier proposes {species}. " if candidate.get('score') is not None else f"You supplied the name {species}. ")
        sentence+=(f"GBIF lists the name in {taxonomy['family']} [{taxonomy['id']}]. " if taxonomy and taxonomy.get('family') else '')
        sentence+='The retrieved records do not authenticate the photographed specimen.'
        candidates.append(dict(scientific_name=species,display_name=candidate.get('display_name',species),
            visual_score=candidate.get('score'),evidence=evidence,gaps=gaps,summary=sentence))
    return dict(method='TF-IDF retrieval + deterministic citation-grounded synthesis',
        candidates=candidates,ranking_policy='Reference text never changes image scores or visual ranking.',
        limitations=['A matching name in a taxonomy database is not evidence that the image shows that species.',
                     'Reference links are review aids; no automatic comparison with external reference images is performed.',
                     'Scores are uncalibrated model outputs, not the probability of a correct identity.'])
