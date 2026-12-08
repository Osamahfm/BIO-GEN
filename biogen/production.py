"""Evidence-linked, steady-state production scenarios for supported C3 compounds."""

from importlib.util import find_spec
from itertools import product

from .part_profiles import normalize_part, species_key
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


def catalog(case):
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
            reason = 'These five pathway models cover Tulsi leaves. This species or part needs its own model.'
        elif not target:
            reason = f'Process 3 needs a {pathway.name} structure with Tulsi leaf evidence to run this model.'
        elif not ready:
            reason = 'Install the COBRApy dependency to run Process 4.'
        models[compound] = {
            'compound': compound, 'name': pathway.name, 'available': reason is None, 'reason': reason,
            'model_id': f'tulsi-leaf-{compound}-v2', 'species': SPECIES, 'plant_part': PART,
            'gene': pathway.gene, 'enzyme': pathway.enzyme, 'precursors': pathway.precursors,
            'pathway_description': pathway.description, 'evidence_note': pathway.evidence_note,
            'target': ({key: target.get(key) for key in ('name', 'smiles', 'part_status', 'source_url', 'references')}
                       if target else None),
            'sources': [{'label': label, 'url': url} for label, url in pathway.sources],
            'assumptions': preset(compound),
        }
    return models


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
    return dict(compound=configuration['compound'], model_id=configuration['model_id'],
                compound_smiles=configuration['target']['smiles'], input_revision=case['revision'],
                assumptions=config['assumptions'], unit=run['unit'], objective='maximize_modeled_flux',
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
    sink = Reaction(f'{product.id.upper()}_OUTPUT', lower_bound=0, upper_bound=1000)
    sink.add_metabolites({product: -1})
    model.add_reactions([*supplies, conversion, sink])
    model.objective = sink

    reduced, blocked, increased = (
        (f'{gene} knockdown', f'{gene} knockout', f'{gene} overexpression proxy')
        if gene else ('Reduced reaction capacity', 'Reaction blocked', 'Increased reaction capacity')
    )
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
        'model_flux_unit': 'arbitrary flux units',
        'paired_supply_scenarios': comparisons,
        'molecular_prediction_input': 'compound_structure',
        'validation_required_for': ['physical_yield', 'batch_quantity', 'dose'],
    }
    return dict(configuration, downstream_handoff=handoff, engine='COBRApy', engine_version=__version__, engine_url=ENGINE_URL,
                solver='GLPK', method='Flux balance analysis', objective=f'Maximize {sink.id}',
                unit='arbitrary flux units', input_revision=case['revision'], scenarios=scenarios,
                limitations=LIMITATIONS, recommendations_held=True)
