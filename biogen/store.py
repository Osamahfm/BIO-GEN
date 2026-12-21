"""Transactional, immutable case snapshots; each transition retains prior evidence."""
import copy
import json
import sqlite3
import uuid
from datetime import datetime, timezone

from .settings import DATA


def now():
    return datetime.now(timezone.utc).isoformat()


def connect():
    con = sqlite3.connect(DATA / 'cases.sqlite3', timeout=30)
    con.execute('PRAGMA foreign_keys=ON')
    con.execute('CREATE TABLE IF NOT EXISTS snapshots (case_id TEXT, revision INTEGER, body TEXT NOT NULL, PRIMARY KEY(case_id, revision))')
    return con


def create(payload):
    case = {'id': uuid.uuid4().hex, 'revision': 0, 'stage': 'C0', 'created_at': now(),
            'updated_at': now(), 'profile': payload, 'quality': None, 'discovery': None,
            'prediction': None, 'production': None, 'formulation': None, 'nonclinical': None, 'reviews': [], 'events': [{'action': 'Case created', 'at': now()}]}
    with connect() as con:
        con.execute('INSERT INTO snapshots VALUES (?, ?, ?)', (case['id'], 0, json.dumps(case)))
    return case


def get(case_id, revision=None):
    with connect() as con:
        if revision is None:
            row = con.execute('SELECT body FROM snapshots WHERE case_id=? ORDER BY revision DESC LIMIT 1', (case_id,)).fetchone()
        else:
            row = con.execute('SELECT body FROM snapshots WHERE case_id=? AND revision=?', (case_id, revision)).fetchone()
    if not row:
        raise KeyError('Case or revision not found')
    return json.loads(row[0])


def update(case_id, expected_revision, changes, action):
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        row = con.execute('SELECT body FROM snapshots WHERE case_id=? ORDER BY revision DESC LIMIT 1', (case_id,)).fetchone()
        if not row:
            raise KeyError('Case not found')
        case = json.loads(row[0])
        if case['revision'] != expected_revision:
            raise ValueError('This case changed in another window. Reload before saving.')
        # A new upstream result invalidates active C7/C8 outputs, not historical snapshots.
        changes = copy.deepcopy(changes)
        upstream = {'profile', 'prediction', 'identity_review', 'vision', 'quality', 'discovery',
                    'production', 'production_runs', 'production_branches', 'production_searches',
                    'molecular_prediction', 'safety_shortlist', 'admet_runs', 'formulation_input',
                    'candidate_comparison', 'candidate_selection'}
        if upstream.intersection(changes) and (case.get('formulation') or case.get('nonclinical')):
            # A case title change is not scientific evidence.
            rename_only = set(changes) == {'profile'} and {
                k: v for k, v in changes['profile'].items() if k != 'title'
            } == {k: v for k, v in case['profile'].items() if k != 'title'}
            if not rename_only:
                changes.update(formulation=None, nonclinical=None)
                if changes.get('stage', case['stage']) in {'C7', 'C8'}:
                    changes['stage'] = 'C6'
        if 'formulation' in changes and 'nonclinical' not in changes:
            changes['nonclinical'] = None
        case.update(changes)
        case['revision'] += 1
        case['updated_at'] = now()
        case['events'].append({'action': action, 'at': now(), 'revision': case['revision']})
        con.execute('INSERT INTO snapshots VALUES (?, ?, ?)', (case_id, case['revision'], json.dumps(case, allow_nan=False)))
    return case


def delete(case_id, expected_revision):
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        rows = con.execute('SELECT revision, body FROM snapshots WHERE case_id=? ORDER BY revision DESC', (case_id,)).fetchall()
        if not rows:
            raise KeyError('Case not found')
        if rows[0][0] != expected_revision:
            raise ValueError('This case changed in another window. Open it again before deleting.')
        filenames = set()
        for _, body in rows:
            case = json.loads(body)
            filenames.update(image_names(case))
        con.execute('DELETE FROM snapshots WHERE case_id=?', (case_id,))
        referenced = set()
        for row in con.execute('SELECT body FROM snapshots'):
            referenced.update(image_names(json.loads(row[0])))
        return filenames - referenced


def list_cases():
    with connect() as con:
        rows = con.execute('SELECT body FROM snapshots s WHERE revision=(SELECT MAX(revision) FROM snapshots WHERE case_id=s.case_id) ORDER BY rowid DESC').fetchall()
    return [json.loads(r[0]) for r in rows]


def history(case_id):
    with connect() as con:
        rows = con.execute('SELECT body FROM snapshots WHERE case_id=? ORDER BY revision', (case_id,)).fetchall()
    return [json.loads(r[0]) for r in rows]


def image_names(case):
    from .vision import artifact_files
    names = {case['profile'].get('image'), (case.get('quality') or {}).get('overlay')}
    return (names - {None}) | artifact_files(case.get('vision'))
