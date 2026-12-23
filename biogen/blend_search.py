"""Read-only sensitivity search over whole-percent research scenarios."""
from functools import lru_cache
import numpy as np
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.core.problem import Problem
from pymoo.optimize import minimize

from .disease_context import rank_associations

SEED = 42
GENERATIONS = 60
POPULATION = 64


def percentages(x):
    """Reserve one unit per ingredient, then use largest remainders."""
    total = x.sum(axis=1, keepdims=True)
    ratios = np.divide(x, total, out=np.full_like(x, 1/x.shape[1], dtype=float), where=total>0)
    raw = ratios*(100-x.shape[1])
    whole = np.floor(raw).astype(int)+1
    order = np.argsort(-(raw-np.floor(raw)), axis=1, kind='stable')
    missing = 100-whole.sum(axis=1)
    whole[np.arange(len(x))[:,None],order] += np.arange(x.shape[1]) < missing[:,None]
    return whole


class BlendProblem(Problem):
    def __init__(self, scores, robust=False):
        super().__init__(n_var=len(scores), n_obj=3 if robust else 2, xl=0., xu=1.)
        self.logs = np.log(scores)
        self.inverse = 1/np.asarray(scores)
        self.visited = {}

    def evaluate_shares(self, w):
        return np.exp((w/100) @ self.logs)

    def _evaluate(self, x, out, *args, **kwargs):
        w = percentages(x)
        values = self.evaluate_shares(w)
        out['F'] = np.column_stack((-values, w.max(axis=1)))
        if self.n_obj == 3:
            out['F'] = np.column_stack((out['F'], -100/(w @ self.inverse)))
        for weights, score in zip(w.tolist(), values.tolist()):
            self.visited[tuple(weights)] = score


def frontier(visited):
    # At each largest-share value retain only the highest scoring allocation.
    best = {}
    for weights, score in visited.items():
        cap = max(weights)
        if cap not in best or score > best[cap][0]:
            best[cap] = (score, weights)
    rows = []
    for cap, (score, weights) in sorted(best.items()):
        if not rows or score > rows[-1]['score']+1e-12:
            rows.append(dict(weights=list(weights), score=score, largest=cap))
    return rows


def compromise(rows):
    first, last = rows[0], rows[-1]
    if len(rows)==1:
        return first
    def regret(r):
        score_loss = (last['score']-r['score'])/(last['score']-first['score'])
        concentration = (r['largest']-first['largest'])/(last['largest']-first['largest'])
        losses = [score_loss, concentration]
        if 'harmonic' in r and last['harmonic'] > first['harmonic']:
            losses.append((last['harmonic']-r['harmonic'])/(last['harmonic']-first['harmonic']))
        return max(losses), r['largest']
    return min(rows, key=regret)


def optimize(case, disease_id, baseline):
    combo = case.get('combination')
    if not combo or not 2 <= len(combo['keys']) <= 100:
        raise ValueError('Whole-percent search requires 2–100 saved ingredients.')
    row = next((r for r in rank_associations(case, baseline) if r['disease']['id']==disease_id), None)
    if not row:
        raise ValueError('Choose a condition with a scored target for every ingredient. Partial links cannot support a comparison.')
    scores = [x['mean'] for x in row['evidence']]
    rows, pick, checked, size, evaluated = solve(tuple(scores), all(x['model'] for x in row['evidence']))
    runs = [case['admet_runs'][k] for k in combo['keys']]
    return dict(name=row['disease']['name'], anatomy=row['anatomy'], revision=case['revision'],
                ingredients=[r['compound']['name'] for r in runs], targets=[x[2] for x in row['links']],
                scores=scores, paths=row['evidence'], records=len(row['disease']['activity']),
                flags={k:v['flagged'] for k,v in combo['stats'].items() if v['flagged']},
                baseline=dict(weights=baseline,score=row['weighted'],largest=max(baseline)),
                balanced=pick, front=rows, verification=checked, seed=SEED,
                generations=GENERATIONS, population=size, evaluated=evaluated)



@lru_cache(maxsize=512)
def solve(scores, robust=False):
    # Only target scores enter the search. Current shares affect the comparison,
    # not the feasible region. Cached results are read-only to callers.
    if min(scores)<=0 or max(scores)-min(scores)<1e-12:
        raise ValueError('These target scores give no share-sensitive contrast. No preferred split can be inferred.')
    n = len(scores)
    if n == 100:
        raise ValueError('At 1% minimum, 100 ingredients leave no room to vary the split.')
    problem = BlendProblem(scores, robust)
    size = max(POPULATION,n+1)
    seed = np.random.default_rng(SEED).random((size,n))
    seed[:n] = np.eye(n)
    seed[n] = 1
    # Assign extra percentage points on the balanced boundary to higher scores.
    seed[n] += np.array(scores)*1e-5
    minimize(problem, NSGA2(pop_size=size, sampling=seed),
                      ('n_gen',GENERATIONS), seed=SEED, verbose=False)
    def envelope(visited):
        rows = frontier(visited)
        if robust:
            for r in rows:
                r['harmonic'] = float(100/(np.asarray(r['weights']) @ problem.inverse))
        return rows
    rows = envelope(problem.visited)
    pick = compromise(rows)
    checked = None
    if n==2:
        grid = np.array([[i,100-i] for i in range(1,100)])
        exact = envelope(dict(zip(map(tuple,grid.tolist()),problem.evaluate_shares(grid).tolist())))
        exact_pick = compromise(exact)
        checked = dict(count=99, matched=pick['weights']==exact_pick['weights'],
                       found=len(rows), total=len(exact))
        rows, pick = exact, exact_pick
    else:
        # At fixed maximum share, assigning remaining units to descending
        # scores maximizes both log score and negative reciprocal score.
        grid = []
        order = np.argsort(-np.asarray(scores), kind='stable')
        for cap in range((100+n-1)//n, 102-n):
            w = np.ones(n, dtype=int)
            remaining = 100-n
            for i in order:
                extra = min(cap-1,remaining)
                w[i] += extra
                remaining -= extra
                if not remaining:
                    break
            grid.append(w)
        grid = np.array(grid)
        rows = envelope(dict(zip(map(tuple,grid.tolist()),problem.evaluate_shares(grid).tolist())))
        pick = compromise(rows)
    return rows, pick, checked, size, len(problem.visited)


def compare(case, ids, weights):
    if not case.get('combination'):
        raise ValueError('Save the combination before comparing conditions.')
    selected = set(ids)
    result = {}
    for row in rank_associations(case, weights):
        key = row['disease']['id']
        if key not in selected:
            continue
        scores = tuple(x['mean'] for x in row['evidence'])
        if len(scores) == 2 and (min(scores) == 0 or scores[0] == scores[1]):
            # A positive share of a zero link, or identical scores, gives a constant index.
            result[key] = dict(current=row['weighted'], optimized=row['weighted'],
                               difference=0, weights=None, tied=True,
                               reason='All 99 whole-percent splits tie on the index. No preferred split.')
            continue
        try:
            if len(row['links']) > 100:
                raise ValueError('Too many ingredients for whole-percent allocation.')
            front, pick, check, _, _ = solve(scores, all(x['model'] for x in row['evidence']))
        except ValueError as exc:
            result[key] = dict(reason=str(exc))
            continue
        result[key] = dict(current=row['weighted'], optimized=pick['score'],
                           weights=pick['weights'], verification=check,
                           difference=pick['score']-row['weighted'])
    for key in selected-result.keys():
        result[key] = dict(reason='Missing complete ingredient links or scores.')
    return result
