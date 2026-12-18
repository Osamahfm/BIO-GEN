"""Evidence-linked, steady-state production scenarios for supported C3 compounds."""

import hashlib
from importlib.util import find_spec
from itertools import product

from .part_profiles import normalize_part, species_key, PART_TERMS
from .production_models import PATHWAYS

SPECIES = 'Ocimum tenuiflorum'
PART = 'leaves'
ENGINE_URL = 'https://github.com/opencobra/cobrapy'
# Illustrative inputs chosen to exercise different limiting conditions.
# Pathway citations support reaction selection, not these numerical values.
ASSUMPTION_PRESETS = {
    'eugenol': (4, 10, 12, 6),
    'rosmarinic-acid': (2, 5, 9, 7),
    'ursolic-acid': (2, 8, 11, 4),
    'apigenin': (1, 4, 6, 3),
    'linalool': (3, 7, 14, 7),
}
LIMITATIONS = [
    'The numerical inputs are illustrative assumptions or researcher-supplied what-if values. '
    'Compare scenarios within the same compound. Physical yield and cross-compound ranking require measured inputs.',
    'The precursor pools abstract upstream reactions and cofactors. The model omits competing '
    'sinks, alternate pathways, transport, growth and cultivar effects.',
    'Blocking the modeled route produces zero model flux. Real plants may use alternate routes.',
]


def preset(compound):
    low, nominal, high, reaction = ASSUMPTION_PRESETS[compound]
    return dict(precursor_capacity=nominal, precursor_sensitivity_range=[low, high],
                reaction_capacity=reaction, reduced_capacity_factor=.5, increased_capacity_factor=2)


def curated_catalog(case):
    profile = case['profile']
    discovery = case.get('discovery')
    supported = (profile.get('species_confirmed') is not False
                 and species_key(profile.get('scientific_name', '')) == species_key(SPECIES)
                 and normalize_part(profile.get('plant_part', '')) == PART)
    evidence = {row.get('smiles'): row for row in (discovery or {}).get('compounds', [])
                if row.get('part_status') == 'reported_for_selected_part'}
    ready = find_spec('cobra') is not None
    models = {}
    for compound, pathway in PATHWAYS.items():
        target = evidence.get(pathway.smiles) if supported else None
        reason = None
        if not discovery:
            reason = 'Complete Process 3 to link compounds to a pathway model.'
        elif not supported:
            reason = 'This curated route does not apply to the selected species or part; use batch planning for a Process 3 compound.'
        elif not target:
            reason = f'Process 3 needs a {pathway.name} structure with Tulsi leaf evidence to run this model.'
        elif not ready:
            reason = 'Install the COBRApy dependency to run Process 4.'
        models[compound] = {
            'kind': 'curated_pathway', 'compound': compound, 'name': pathway.name, 'available': reason is None, 'reason': reason,
            'model_id': f'tulsi-leaf-{compound}-v2', 'species': SPECIES, 'plant_part': PART,
            'gene': pathway.gene, 'enzyme': pathway.enzyme, 'precursors': pathway.precursors,
            'pathway_description': pathway.description, 'evidence_note': pathway.evidence_note,
            'target': ({key: target.get(key) for key in ('name', 'smiles', 'part_status', 'source_url', 'references')}
                       if target else None),
            'sources': [{'label': label, 'url': url} for label, url in pathway.sources],
            'assumptions': preset(compound),
        }
    return models


def catalog(case):
    """Use curated routes where available; otherwise expose explicit material-balance planning."""
    if normalize_part(case.get("profile",{}).get("plant_part","")) not in PART_TERMS:
        return {}
    from rdkit import Chem
    profile=case['profile']
    native=(species_key(profile.get('scientific_name',''))==species_key(SPECIES)
            and normalize_part(profile.get('plant_part',''))==PART)
    models=curated_catalog(case) if native else {}
    existing={row['target']['smiles'] for row in models.values() if row.get('available') and row.get('target')}
    context=hashlib.sha256((species_key(profile.get('scientific_name',''))+'|'+normalize_part(profile.get('plant_part',''))).encode()).hexdigest()[:12]
    for index,target in enumerate((case.get('discovery') or {}).get('compounds',[])):
        smiles=target.get('smiles')
        if not smiles or smiles in existing or Chem.MolFromSmiles(smiles) is None:continue
        key='candidate-'+hashlib.sha256(smiles.encode()).hexdigest()[:16]
        if key in models:continue
        reason=None if find_spec('cobra') else 'Install COBRApy to run production planning.'
        if profile.get('species_confirmed') is False:reason='Confirm the exact species before production planning.'
        sources=[dict(label='Process 3 compound record; not a production measurement',url=target['source_url'])] if target.get('source_url') else []
        models[key]=dict(kind='material_balance',compound=key,name=target.get('name') or key,available=reason is None,reason=reason,
            model_id=f'material-{context}-{key}-v1',species=profile.get('scientific_name'),plant_part=normalize_part(profile.get('plant_part','')),
            gene=None,enzyme='Batch recovery and processing limits',precursors=['Recoverable compound mass'],
            pathway_description='Batch material balance: dry biomass × compound concentration × recovery, bounded by processing capacity. No species-specific biosynthetic pathway is asserted.',
            evidence_note='Enter concentration and material inputs. Compound occurrence in Process 3 does not establish concentration or yield in this specimen.',
            target={k:target.get(k) for k in ('name','smiles','part_status','source_url','references')},compound_index=index,sources=sources,
            assumptions=dict(precursor_capacity=1,precursor_sensitivity_range=[0,1],reaction_capacity=1,reduced_capacity_factor=.5,increased_capacity_factor=2),
            requires_planning_inputs=True)
    if not models:
        models['production-planning']=dict(kind='material_balance',compound='production-planning',name='Production planning',available=False,
            reason='Complete Process 3 and retrieve a valid compound structure before planning production.',model_id='material-planning-v1',
            species=profile.get('scientific_name'),plant_part=normalize_part(profile.get('plant_part','')),gene=None,enzyme='Batch recovery and processing limits',
            precursors=['Recoverable compound mass'],pathway_description='Production planning is available for any species and plant part with a Process 3 compound.',
            evidence_note='Concentration and recovery inputs are required; no values are inferred from the species name.',target=None,sources=[],
            assumptions=dict(precursor_capacity=1,precursor_sensitivity_range=[0,1],reaction_capacity=1,reduced_capacity_factor=.5,increased_capacity_factor=2),requires_planning_inputs=True)
    return models


def planning_configuration(case,configuration,inputs):
    """Convert declared batch inputs into a finite, one-pool material balance."""
    if configuration.get('kind')!='material_balance':raise ValueError('Batch planning inputs apply only to a material-balance model.')
    low,nominal,high=(inputs[k] for k in ('recovery_low','recovery_nominal','recovery_high'))
    if not 0<=low<=nominal<=high<=1:raise ValueError('Use 0 ≤ low recovery ≤ nominal recovery ≤ high recovery ≤ 1.')
    if inputs['concentration_basis']!='assumed' and not inputs.get('reference_url','').startswith(('http://','https://')):
        raise ValueError('Provide a source URL for literature or measured concentration inputs.')
    mass=inputs['biomass_g']*inputs['concentration_mg_g']
    capacity=inputs.get('processing_capacity_mg')
    derived=capacity is None
    if derived:capacity=mass*nominal
    assumptions=dict(precursor_capacity=mass*nominal,precursor_sensitivity_range=[mass*low,mass*high],reaction_capacity=capacity,
        reduced_capacity_factor=.5,increased_capacity_factor=2)
    return dict(configuration,assumptions=assumptions,unit='mg per batch (scenario estimate)',
        planning_inputs=dict(inputs,theoretical_compound_mass_mg=mass,capacity_derived=derived),
        method='Batch material balance',
        limitations=['Amounts are conditional calculations from declared batch inputs, not measured production yields.',
            'The model does not simulate gene expression, biosynthesis, growth, time, chemical degradation, extraction selectivity or product purity.',
            'Concentration may vary by species, plant part, harvest, batch and extraction method. Species-only compound records do not confirm the selected part.',
            'Compare compounds only when their concentration and recovery inputs have a comparable measurement basis.'])


def saved_runs(case):
    if runs := case.get('production_runs'):
        return runs
    if result := case.get('production'):
        return {result.get('compound', 'eugenol'): result}
    return {}


def what_if(case, configuration, name, assumptions):
    reference = simulate(case, configuration)
    variant = simulate(case, dict(configuration, assumptions={**configuration['assumptions'], **assumptions}))
    deltas = [
        dict(scenario=after['name'], default_flux=before['flux'], branch_flux=after['flux'],
             delta=round(after['flux'] - before['flux'], 6))
        for before, after in zip(reference['scenarios'], variant['scenarios'])
    ]
    return reference, dict(name=name, parent_revision=case['revision'], reference_assumptions=reference['assumptions'],
                           result=variant, nominal_comparison=deltas)


def automatic_search(case, configuration, assumptions):
    config = dict(configuration, assumptions={**configuration['assumptions'], **assumptions})
    low, high = assumptions['precursor_sensitivity_range']
    nominal = assumptions['precursor_capacity']
    # Ten equal intervals, including both endpoints, plus the requested nominal supply.
    levels = sorted({low, high, nominal, *(low + (high - low) * i / 10 for i in range(1, 10))})
    # The curves vary all pools together. The independent grid additionally
    # crosses low, nominal and high settings for the two-input pathway.
    pool_names = configuration['precursors']
    independent_levels = list(product(sorted({low, nominal, high}), repeat=len(pool_names))) if len(pool_names) > 1 else []
    run = simulate(case, config, search_levels=[*levels, *independent_levels])
    candidates = []
    independent = []
    for row in run['scenarios']:
        fluxes = row.pop('search_fluxes')
        reaction = assumptions['reaction_capacity'] * row['capacity_factor']
        for supply, flux in zip(levels, fluxes):
            candidates.append(dict(scenario=row['name'], supply=supply, flux=flux,
                                   reaction_capacity=reaction))
        for supplies, flux in zip(independent_levels, fluxes[len(levels):]):
            minimum = min(*supplies, reaction)
            limiting = [name for name, cap in zip(pool_names, supplies) if cap == minimum and reaction > 0]
            independent.append(dict(scenario=row['name'], supplies=supplies, flux=flux,
                                    reaction_capacity=reaction, limiting_precursors=limiting,
                                    reaction_limited=reaction == minimum))
    candidates.sort(key=lambda row: (-row['flux'], row['supply'], row['reaction_capacity']))
    best = candidates[0]
    stability = []
    for scenario in run['scenarios']:
        rows = [row for row in (independent or candidates) if row['scenario'] == scenario['name']]
        stability.append(dict(scenario=scenario['name'], worst=min(r['flux'] for r in rows),
                              peak=max(r['flux'] for r in rows), reaction_capacity=rows[0]['reaction_capacity']))
    stability.sort(key=lambda row: (-row['worst'], row['reaction_capacity']))
    reaction = best['reaction_capacity']
    supply = best['supply']
    bottleneck = ('reaction_blocked' if reaction == 0 else 'both' if abs(reaction - supply) < 1e-6 else
                  'precursor_supply' if supply < reaction else 'reaction_capacity')
    measured_next = {
        'reaction_blocked': 'Check experimentally whether other reactions can produce the compound.',
        'both': 'Measure precursor availability and reaction capacity under the same growing conditions.',
        'precursor_supply': 'Measure how much starting material reaches this pathway.',
        'reaction_capacity': 'Measure the rate of the modeled reaction or the activity of its enzyme.',
    }[bottleneck]
    input_provenance = dict(supply='illustrative_assumption', reaction_capacity='illustrative_assumption',
                            pathway_sources=configuration['sources'])
    if configuration.get('kind')=='material_balance':
        input_provenance.update(supply='declared_batch_inputs',reaction_capacity='scenario_assumption',planning_inputs=configuration['planning_inputs'])
        measured_next='Verify compound concentration in the selected plant part, extraction recovery, and batch processing capacity.'
    return dict(kind=configuration.get('kind','curated_pathway'), planning_inputs=configuration.get('planning_inputs'), compound=configuration['compound'], compound_name=configuration['name'], model_id=configuration['model_id'],
                compound_smiles=configuration['target']['smiles'], input_revision=case['revision'],
                assumptions=config['assumptions'], unit=run['unit'], objective='maximize_recoverable_batch_mass' if configuration.get('kind')=='material_balance' else 'maximize_modeled_flux',
                availability_status='unverified', best=best, candidates=candidates,
                stability=stability, best_worst_case=stability[0], bottleneck=bottleneck,
                measure_next=measured_next, input_provenance=input_provenance,
                precursor_grid=dict(names=pool_names, levels=sorted({low, nominal, high}), rows=independent) if independent else None,
                formulation_handoff=dict(compound_smiles=configuration['target']['smiles'],
                                         availability_status='unverified', unit=run['unit'],
                                         evidence_scope='simulation_only', best=best, best_worst_case=stability[0],
                                         assumptions=config['assumptions'], input_provenance=input_provenance,
                                         measure_next=measured_next))


def simulate(case, configuration, search_levels=()):
    from cobra import Metabolite, Model, Reaction, __version__

    model = Model(configuration['model_id'])
    model.solver = 'glpk'
    assumptions = configuration['assumptions']
    precursors = [Metabolite(f'precursor_{index}', name=name, compartment='c')
                  for index, name in enumerate(configuration['precursors'], start=1)]
    product = Metabolite(configuration['compound'].replace('-', '_'), name=configuration['name'], compartment='c')
    supplies = []
    for index, precursor in enumerate(precursors, start=1):
        supply = Reaction(f'PRECURSOR_SUPPLY_{index}', lower_bound=0, upper_bound=assumptions['precursor_capacity'])
        supply.add_metabolites({precursor: 1})
        supplies.append(supply)
    conversion = Reaction('PATHWAY_CONVERSION', lower_bound=0, upper_bound=assumptions['reaction_capacity'])
    conversion.add_metabolites({precursor: -1 for precursor in precursors})
    conversion.add_metabolites({product: 1})
    gene = configuration['gene']
    if gene:
        conversion.gene_reaction_rule = gene
    sink = Reaction(f'{product.id.upper()}_OUTPUT', lower_bound=0, upper_bound=float('inf'))
    sink.add_metabolites({product: -1})
    model.add_reactions([*supplies, conversion, sink])
    model.objective = sink

    reduced, blocked, increased = (
        (f'{gene} knockdown', f'{gene} knockout', f'{gene} overexpression proxy')
        if gene else ('Reduced reaction capacity', 'Reaction blocked', 'Increased reaction capacity')
    )
    if configuration.get('kind')=='material_balance':
        reduced,blocked,increased=('Reduced processing capacity','Processing blocked','Increased processing capacity')
    scenarios = []
    for name, factor in (
        ('Baseline', 1.0),
        (reduced, assumptions['reduced_capacity_factor']),
        (blocked, 0.0),
        (increased, assumptions['increased_capacity_factor']),
    ):
        with model:
            if factor == 0 and gene:
                model.genes.get_by_id(gene).knock_out()
            else:
                conversion.upper_bound = assumptions['reaction_capacity'] * factor
            nominal, low, high = [assumptions['precursor_capacity'], *assumptions['precursor_sensitivity_range']]
            capacities = dict.fromkeys([nominal, low, high, *search_levels])
            for capacity in capacities:
                bounds = capacity if isinstance(capacity, tuple) else (capacity,) * len(supplies)
                for supply, bound in zip(supplies, bounds):
                    supply.upper_bound = bound
                solution = model.optimize()
                if solution.status != 'optimal':
                    raise RuntimeError(f'Flux balance solver returned {solution.status}.')
                capacities[capacity] = round(float(solution.objective_value), 6)
            flux, low, high = (capacities[value] for value in (nominal, low, high))
            baseline = scenarios[0]['flux'] if scenarios else flux
            scenarios.append({'name': name, 'capacity_factor': factor, 'flux': flux,
                              'low_supply_flux': low, 'high_supply_flux': high, 'delta': round(flux - baseline, 6)})
            if search_levels:
                scenarios[-1]['search_fluxes'] = [capacities[level] for level in search_levels]
    baseline, _, _, increased = scenarios
    comparisons = []
    for level, supply, field in zip(
        ('low', 'nominal', 'high'),
        [assumptions['precursor_sensitivity_range'][0], assumptions['precursor_capacity'],
         assumptions['precursor_sensitivity_range'][1]],
        ('low_supply_flux', 'flux', 'high_supply_flux'),
    ):
        comparisons.append({
            'supply_level': level, 'assumed_supply': supply,
            'baseline_flux': baseline[field], 'increased_capacity_flux': increased[field],
            'gain': round(increased[field] - baseline[field], 6),
        })
    handoff = {
        'schema_version': 1,
        'compound_smiles': configuration['target']['smiles'],
        'evidence_scope': 'simulation_only',
        'availability_status': 'unverified',
        'model_flux_unit': configuration.get('unit','arbitrary flux units'),
        'paired_supply_scenarios': comparisons,
        'molecular_prediction_input': 'compound_structure',
        'validation_required_for': ['physical_yield', 'batch_quantity', 'dose'],
    }
    return dict(configuration, downstream_handoff=handoff, engine='COBRApy', engine_version=__version__, engine_url=ENGINE_URL,
                solver='GLPK', method=configuration.get('method','Flux balance analysis'), objective=f'Maximize {sink.id}',
                unit=configuration.get('unit','arbitrary flux units'), input_revision=case['revision'], scenarios=scenarios,
                limitations=configuration.get('limitations',LIMITATIONS), recommendations_held=True)
