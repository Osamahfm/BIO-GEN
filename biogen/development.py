"""C7/C8 research-only scenario models. No recipe, dose, safety or efficacy claims."""
import math
from pydantic import BaseModel, Field, model_validator


class FormulationInputs(BaseModel):
    input_mass_g: float = Field(ge=0.000001, le=1e6, allow_inf_nan=False)
    recovery_low: float = Field(ge=0, le=1, allow_inf_nan=False)
    recovery_nominal: float = Field(ge=0, le=1, allow_inf_nan=False)
    recovery_high: float = Field(ge=0, le=1, allow_inf_nan=False)
    active_fraction: float = Field(ge=0.000001, le=1, allow_inf_nan=False)
    release_half_time_h: float = Field(ge=0.1, le=100, allow_inf_nan=False)
    basis: str = Field(pattern=r'^(assumed|literature|measured)$')
    reference_url: str = Field(default='', max_length=1000)
    notes: str = Field(min_length=5, max_length=2000)

    @model_validator(mode='after')
    def check(self):
        if not self.recovery_low <= self.recovery_nominal <= self.recovery_high:
            raise ValueError('Recovery: low must be <= nominal <= high.')
        if self.basis != 'assumed' and not self.reference_url.startswith('https://'):
            raise ValueError('Literature or measured assumptions require an HTTPS reference.')
        return self


class NonclinicalInputs(BaseModel):
    transfer_fraction_low: float = Field(ge=0, le=1, allow_inf_nan=False)
    transfer_fraction_nominal: float = Field(ge=0, le=1, allow_inf_nan=False)
    transfer_fraction_high: float = Field(ge=0, le=1, allow_inf_nan=False)
    elimination_half_time_h: float = Field(ge=0.1, le=100, allow_inf_nan=False)
    duration_h: float = Field(ge=1, le=240, allow_inf_nan=False)
    basis: str = Field(pattern=r'^(assumed|literature|measured)$')
    reference_url: str = Field(default='', max_length=1000)
    notes: str = Field(min_length=5, max_length=2000)

    @model_validator(mode='after')
    def check(self):
        if not self.transfer_fraction_low <= self.transfer_fraction_nominal <= self.transfer_fraction_high:
            raise ValueError('Transfer fraction: low must be <= nominal <= high.')
        if self.basis != 'assumed' and not self.reference_url.startswith('https://'):
            raise ValueError('Literature or measured assumptions require an HTTPS reference.')
        return self


def formulation(case, inputs):
    handoff = case.get('formulation_input')
    if not handoff or not (case.get('admet_runs') or {}).get(handoff['compound']['smiles']):
        raise ValueError('Save a current C6 formulation intake first.')
    p = inputs
    batches = []
    for label, recovery in [('low', p.recovery_low), ('nominal', p.recovery_nominal), ('high', p.recovery_high)]:
        recovered = p.input_mass_g * recovery
        product = recovered / p.active_fraction
        batches.append(dict(scenario=label, recovery=recovery, recovered_active_g=recovered,
                            active_lost_g=p.input_mass_g-recovered, formulated_product_g=product,
                            other_material_g=product-recovered))
    horizon = 5*p.release_half_time_h
    curve = [dict(time_h=horizon*i/100, released_fraction=-math.expm1(-math.log(2)*horizon*i/100/p.release_half_time_h))
             for i in range(101)]
    return dict(compound=handoff['compound'], input_revision=case['revision'],
                c6_model=handoff['model'], c6_model_version=handoff['model_version'],
                production_context=handoff.get('production_context'),
                source_estimates=handoff['estimates'], endpoint_evidence=handoff.get('endpoint_evidence', {}),
                assumptions=p.model_dump(), batches=batches, release_curve=curve,
                flags=handoff.get('flags', []), uncertainty=handoff.get('uncertainty', [])+[
                    'Recovery and release are scenario inputs, not predicted from molecular structure.',
                    'The release curve is an idealized first-order model, not a measured dissolution profile.',
                    'Product mass does not establish formulation composition, compatibility, stability or batch quality.',
                    'Recovery bounds are sensitivity scenarios, not statistical confidence intervals.'],
                status='research_only', progression_held=True,
                hold_reason='Experimental formulation and quality evidence are required before real development.',
                references=['https://pharmapy.readthedocs.io/en/latest/', 'https://ich.org/guidelines/q8/'])


def exposure_fraction(t, fraction, ka, ke):
    # Stable form of the first-order input / elimination solution.
    if math.isclose(ka, ke, rel_tol=1e-8):
        return fraction * ka * t * math.exp(-ke*t)
    return fraction*ka*math.exp(-min(ka, ke)*t)*(-math.expm1(-abs(ka-ke)*t))/abs(ka-ke)


def nonclinical(case, inputs):
    formulation_result = case.get('formulation')
    if not formulation_result:
        raise ValueError('Save a current C7 formulation simulation first.')
    p = inputs
    ka = math.log(2)/formulation_result['assumptions']['release_half_time_h']
    ke = math.log(2)/p.elimination_half_time_h
    times = [p.duration_h*i/240 for i in range(241)]
    # Include the analytical peak when inside the horizon.
    peak = 1/ke if math.isclose(ka, ke, rel_tol=1e-8) else math.log(ka/ke)/(ka-ke)
    if 0 < peak < p.duration_h:
        times = sorted(set(times+[peak]))
    curve = []
    scenarios = [('low',p.transfer_fraction_low), ('nominal',p.transfer_fraction_nominal), ('high',p.transfer_fraction_high)]
    for time in times:
        curve.append(dict(time_h=time, **{label:exposure_fraction(time, fraction, ka, ke) for label,fraction in scenarios}))
    metrics = []
    for label, fraction in scenarios:
        maximum = max(curve, key=lambda x:x[label])
        auc = sum((b['time_h']-a['time_h'])*(a[label]+b[label])/2 for a,b in zip(curve,curve[1:]))
        metrics.append(dict(scenario=label, peak_fraction=maximum[label], peak_time_h=maximum['time_h'],
                            auc_fraction_h=auc, eventual_transferred_fraction=fraction))
    return dict(compound=formulation_result['compound'], input_revision=case['revision'],
                formulation_revision=formulation_result['input_revision'],
                assumptions=p.model_dump(), release_half_time_h=formulation_result['assumptions']['release_half_time_h'],
                model='Normalized first-order input / one-compartment elimination',
                curve=curve, metrics=metrics, flags=formulation_result['flags'],
                uncertainty=formulation_result['uncertainty']+[
                    'Release half-time serves as a simplified effective input rate; real absorption is not modeled separately.',
                    'Transfer fractions and elimination half-time are supplied assumptions; C6 classification scores are not fractions.',
                    'Values represent normalized amount, not plasma concentration, organ exposure, dose, animal or human results.',
                    'No PK/PD activity, NOAEL, organ toxicity or safety margin is established.'],
                study_evidence_gaps=['Identity and purity of simulated batch', 'Measured dissolution and stability',
                    'Validated in-vitro activity and toxicity assays', 'Measured species-specific exposure and toxicokinetics',
                    'Independent expert and ethics review of any real study'],
                progression_held=True, status='research_only',
                hold_reason='Nonclinical evidence is missing; no clinical progression or dosing decision is supported.',
                references=['https://pmc.ncbi.nlm.nih.gov/articles/PMC7348046/',
                            'https://github.com/Open-Systems-Pharmacology/PK-Sim'])
