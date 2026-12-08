"""Reduced Tulsi leaf pathways and the evidence used to choose each reaction."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Pathway:
    name: str
    smiles: str
    enzyme: str
    precursors: tuple[str, ...]
    description: str
    evidence_note: str
    sources: tuple[tuple[str, str], ...]
    gene: str | None = None


PATHWAYS = {
    'eugenol': Pathway(
        'Eugenol', 'C=CCc1ccc(O)c(OC)c1', 'Eugenol synthase',
        ('activated coniferyl pool',), 'Activated coniferyl precursor → eugenol.',
        'Holy basil research supports including EGS1. Reaction capacities are hypothetical.',
        (('Holy basil leaf EGS1 expression and essential oil study',
          'https://ojs.kmutnb.ac.th/index.php/ijst/article/view/6797'),
         ('Functional characterization of eugenol synthase across Ocimum species',
          'https://pubmed.ncbi.nlm.nih.gov/27519164/')),
        gene='EGS1',
    ),
    'rosmarinic-acid': Pathway(
        'Rosmarinic acid', 'O=C(/C=C/c1ccc(O)c(O)c1)O[C@H](Cc1ccc(O)c(O)c1)C(=O)O',
        'Rosmarinic acid synthase (RAS)', ('4-coumaroyl-CoA', '4-hydroxyphenyllactate'),
        'RAS couples the two precursor pools. The model groups the coupling and downstream hydroxylation into one conversion.',
        'Holy basil transcriptome evidence supports the pathway. Enzyme studies in Coleus inform the reduced conversion.',
        (('Holy and sweet basil transcriptomes', 'https://pmc.ncbi.nlm.nih.gov/articles/PMC4125705/'),
         ('Experimental characterization of RAS in Coleus',
          'https://www.sciencedirect.com/science/article/pii/S0031942200982177'),
         ('Experimental characterization of downstream hydroxylation in Coleus',
          'https://www.sciencedirect.com/science/article/pii/S0031942297001350')),
    ),
    'ursolic-acid': Pathway(
        'Ursolic acid',
        'C[C@H]1[C@H](C)CC[C@]2(C(=O)O)CC[C@]3(C)C(=CC[C@@H]4[C@@]5(C)CC[C@H](O)C(C)(C)[C@@H]5CC[C@]43C)[C@H]12',
        'Amyrin C28 oxidation (CYP716A)', ('α-amyrin',),
        'The model groups the C28 oxidation steps that convert α-amyrin to ursolic acid.',
        'Holy basil genomic evidence supports candidate pathway enzymes. Functional CYP716A evidence comes from sweet basil.',
        (('Holy basil genome and candidate ursolic acid pathway',
          'https://pmc.ncbi.nlm.nih.gov/articles/PMC4552454/'),
         ('Functional CYP716A evidence in sweet basil', 'https://pmc.ncbi.nlm.nih.gov/articles/PMC5684119/')),
    ),
    'apigenin': Pathway(
        'Apigenin', 'O=c1cc(-c2ccc(O)cc2)oc2cc(O)cc(O)c12',
        'Flavone synthase (FNS II)', ('naringenin',), 'Naringenin → apigenin via a flavone synthase reaction.',
        'The holy basil study measured apigenin and characterized its downstream glucosylation. The synthesis step is informed by functional FNS II evidence in citrus.',
        (('Apigenin measurements and downstream glucosylation in holy basil',
          'https://doi.org/10.1111/tpj.70111'),
         ('Experimental naringenin-to-apigenin conversion by citrus FNS II',
          'https://pmc.ncbi.nlm.nih.gov/articles/PMC10419818/')),
    ),
    'linalool': Pathway(
        'Linalool', 'C=CC(C)(O)CCC=C(C)C', 'Linalool synthase (LIS)', ('geranyl diphosphate',),
        'Geranyl diphosphate → linalool via a linalool synthase reaction.',
        'Functional synthase evidence comes from sweet basil. The Process 3 structure does not specify a linalool stereoisomer.',
        (('Experimental linalool synthase characterization in sweet basil',
          'https://pmc.ncbi.nlm.nih.gov/articles/PMC527170/'),),
    ),
}
