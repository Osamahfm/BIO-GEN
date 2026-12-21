# Process 7 and 8: research-only simulation

## Comparable open-source projects

- [PharmaPy](https://github.com/CryPTSys/PharmaPy): dynamic drug-substance unit operations and flowsheet models. [Documentation](https://pharmapy.readthedocs.io/en/latest/).
- [PK-Sim](https://github.com/Open-Systems-Pharmacology/PK-Sim): physiological whole-body pharmacokinetic models.
- [pkpdsim](https://github.com/matthiaskoenig/pkpdsim): Python/SBML building blocks for whole-body models.
- [PK/PD modeling review](https://pmc.ncbi.nlm.nih.gov/articles/PMC7348046/): first-order input and elimination compartment models.
- [ICH Q8(R2)](https://ich.org/guidelines/q8/): pharmaceutical development principles. [ICH Q9(R1)](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/q9r1-quality-risk-management): quality risk management.

BIO-GEN uses original, lightweight implementations, not imported PharmaPy or PK-Sim code. These packages require additional compound-specific physical parameters and verification data. The prototype deliberately does not invent them.

## C6 → C7

C6 provides the selected structure, ADMET endpoints, citations, follow-up flags and unresolved questions. C7 keeps those data and any selected production context. A researcher independently supplies hypothetical active input mass, recovery bounds, target active fraction, and release half-time. Each batch scenario uses mass conservation:
- recovered active = input active mass × recovery fraction
- active loss = input active mass – recovered active
- modeled total product mass = recovered active / target active fraction
- idealized released fraction at time t = 1 − exp(−ln(2) × t / release half-time)

These are mathematical scenarios; no ingredient identity, processing recipe, GMP compliance, stability, purity or real batch prediction is inferred.

## C7 → C8

The model uses the C7 release half-time as simplified effective input rate and separate assumed transfer fractions and elimination half-time. For a unit virtual input, the one-compartment model with first-order input and elimination computes normalized compartment amount over time. The equal-rate limit is handled explicitly. The finite-window AUC uses trapezoidal integration, and the analytic peak time is added to the time grid when within the interval.

C6 HIA scores are classification scores, not measured bioavailability. No dose, species-specific parameter, organ exposure, safety margin, efficacy or trial approval is generated. C8 reports evidence gaps and keeps inherited C6 flags. Low/nominal/high are sensitivity scenarios and not statistical confidence intervals. C8 is not a full nonclinical study or a regulatory decision.

## Case lifecycle

C7 and C8 are immutable snapshots using the existing revision check. A new upstream result invalidates active C7/C8 results; old results remain in case history. Re-running C7 resets C8. JSON export includes complete curves and assumptions; the HTML report includes metrics and limitations.

## Verification

Run `pytest -q tests/test_development.py` in the installed BIO-GEN environment. Tests use synthetic fixtures to evaluate mass conservation, release half-time, peak normalization, stale revisions, prerequisites and invalidation. Then run the existing full suite and manually navigate C6 → C7 → C8, including a C6 rerun. Validate against independently measured formulation and nonclinical data before making any scientific prediction claims. Processes 9–10 and validated PK/PD models remain future work.
