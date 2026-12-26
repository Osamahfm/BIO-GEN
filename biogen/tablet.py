"""Process 7 educational tablet benchmark. All responses are synthetic."""
import json
import subprocess
import sys
from functools import lru_cache
from threading import Lock

import numpy as np

NAMES = ('HPMC', 'MCC', 'CCS', 'MgSt', 'PVP K30')
BOUNDS = ((0,20), (20,60), (1,8), (.25,2), (0,10))
INITIAL = 10
STEPS = 6
SEED = 71
VERSION = 'synthetic-tablet-v1'
LOCK = Lock()


def candidates():
    """Fixed low-discrepancy design with the fifth fraction determined by balance."""
    from scipy.stats import qmc
    bounds = np.array(BOUNDS[:4])
    points = qmc.Sobol(4, scramble=True, seed=SEED).random_base2(11)
    fractions = np.round(qmc.scale(points, *bounds.T), 2)
    binder = np.round(70 - fractions.sum(axis=1), 2)
    valid = (binder >= 0) & (binder <= 10)
    return np.column_stack((fractions[valid], binder[valid]))[:192]


def simulate(point):
    """Illustrative response surfaces, independent of the compound identity."""
    polymer, filler, disintegrant, lubricant, binder = point
    a, b, c, d, e = polymer/20, (filler-20)/40, (disintegrant-1)/7, (lubricant-.25)/1.75, binder/10
    release = 65 + 28*c - 22*a - 10*e - 7*d + 8*b*c
    strength = 44 + 37*e + 22*a + 13*b - 18*c - 11*d
    abrasion = 1.45 - .77*e - .41*a + .46*c + .23*d - .18*b
    return np.round([np.clip(release,0,100), strength, max(.01,abrasion)], 4)


def optimize(mode):
    import torch
    from botorch.models import SingleTaskGP
    from botorch.fit import fit_gpytorch_mll
    from botorch.acquisition.analytic import LogExpectedImprovement
    from botorch.acquisition.multi_objective.logei import qLogNoisyExpectedHypervolumeImprovement
    from botorch.sampling.normal import SobolQMCNormalSampler
    from botorch.utils.multi_objective.pareto import is_non_dominated
    from gpytorch.mlls import ExactMarginalLogLikelihood

    torch.set_num_threads(1)
    torch.manual_seed(SEED)
    pool = candidates()
    features = torch.tensor(pool/70, dtype=torch.double)
    chosen = list(range(INITIAL))
    observations = [simulate(pool[i]) for i in chosen]
    for iteration in range(STEPS):
        x = features[chosen]
        y = torch.tensor(np.array(observations), dtype=torch.double)
        y = y * y.new_tensor([1., 1., -1.])
        if mode == 'release':
            y = y[:, :1]
        gp = SingleTaskGP(x, y, train_Yvar=torch.full_like(y, 1e-3))
        fit_gpytorch_mll(ExactMarginalLogLikelihood(gp.likelihood, gp),
                         optimizer_kwargs={'options': {'maxiter': 25}})
        if mode == 'release':
            acquisition = LogExpectedImprovement(gp, best_f=y.max())
        else:
            acquisition = qLogNoisyExpectedHypervolumeImprovement(
                model=gp, ref_point=[0., 0., -3.], X_baseline=x,
                sampler=SobolQMCNormalSampler(torch.Size([32]), seed=SEED+iteration),
                prune_baseline=False)
        with torch.no_grad():
            scores = acquisition(features.unsqueeze(1))
            scores[chosen] = -torch.inf
            scores[~torch.isfinite(scores)] = -torch.inf
            if not torch.isfinite(scores).any():
                raise ValueError('No finite acquisition score.')
            index = int(scores.argmax())
        chosen.append(index)
        observations.append(simulate(pool[index]))

    observed = np.array(observations)
    objectives = observed * [1, 1, -1]
    front = is_non_dominated(torch.tensor(objectives)).tolist()
    # Equal importance on the three observed ranges. This choice is illustrative.
    normalized = (objectives-objectives.min(axis=0))/np.maximum(np.ptp(objectives, axis=0),1e-9)
    compromise = np.linalg.norm(1-normalized, axis=1)
    best = int(observed[:,0].argmax()) if mode=='release' else min(
        (i for i,keep in enumerate(front) if keep), key=lambda i:compromise[i])
    rows = [dict(excipients=dict(zip(NAMES, pool[index].tolist())), q45=values[0],
                 hardness=values[1], friability=values[2], pareto=front[i])
            for i,(index,values) in enumerate(zip(chosen,observed.tolist()))]
    return dict(version=VERSION, seed=SEED, mode=mode, initial=INITIAL, recommended=best,
                method='LogEI' if mode=='release' else 'qLogNEHVI', rows=rows, active_percent=30)


@lru_cache(maxsize=2)
def _cached(mode):
    # Isolate random state and thread settings from the prediction server.
    from pathlib import Path
    completed = subprocess.run([sys.executable, '-m', 'biogen.tablet', mode],
                               cwd=Path(__file__).resolve().parents[1],
                               capture_output=True, text=True, timeout=100, check=True)
    return json.loads(completed.stdout)


def experiment(mode):
    if mode not in ('release','tradeoff'):
        raise ValueError('Select a supported tablet objective.')
    with LOCK:
        return _cached(mode)


if __name__ == '__main__':
    print(json.dumps(optimize(sys.argv[1]), allow_nan=False))
