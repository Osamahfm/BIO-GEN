"""Transactional, immutable case snapshots; each transition retains prior evidence."""
from contextlib import contextmanager
from contextvars import ContextVar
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
            'prediction': None, 'production': None, 'reviews': [], 'events': [{'action': 'Case created', 'at': now()}]}
    with connect() as con:
        con.execute('INSERT INTO snapshots VALUES (?, ?, ?)', (case['id'], 0, json.dumps(case)))
    return case


_active_run = ContextVar('active_run', default=None)


@contextmanager
def atomic_run():
    """Keep every revision of a quick simulation, committing them together."""
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        token = _active_run.set(con)
        try:
            yield
        finally:
            _active_run.reset(token)


@contextmanager
def snapshot_connection(write=False):
    shared = _active_run.get()
    if shared is not None:
        yield shared
        return
    with connect() as con:
        if write:
            con.execute('BEGIN IMMEDIATE')
        yield con


def get(case_id, revision=None):
    with snapshot_connection() as con:
        if revision is None:
            row = con.execute('SELECT body FROM snapshots WHERE case_id=? ORDER BY revision DESC LIMIT 1', (case_id,)).fetchone()
        else:
            row = con.execute('SELECT body FROM snapshots WHERE case_id=? AND revision=?', (case_id, revision)).fetchone()
    if not row:
        raise KeyError('Case or revision not found')
    return json.loads(row[0])


def update(case_id, expected_revision, changes, action):
    with snapshot_connection(write=True) as con:
        row = con.execute('SELECT body FROM snapshots WHERE case_id=? ORDER BY revision DESC LIMIT 1', (case_id,)).fetchone()
        if not row:
            raise KeyError('Case not found')
        case = json.loads(row[0])
        if case['revision'] != expected_revision:
            raise ValueError('This case changed in another window. Reload before saving.')
        if case.get('combination') and 'combination' not in changes:
            if 'admet_runs' in changes and changes['admet_runs'] != case.get('admet_runs'):
                case.update(combination=None, batch=None)
                if case['stage'] in {'C7', 'C8', 'C9', 'C10'}:
                    case['stage'] = 'C6'
            elif case.get('batch') and changes.get('stage') == 'C6':
                changes = dict(changes, stage=case['stage'])
        # Archive descendants in older snapshots when their inputs are replaced.
        if 'batch' in changes or not case.get('batch'):
            case.update(nonclinical=None, trial=None, readiness=None)
        elif 'nonclinical' in changes:
            case.update(trial=None, readiness=None)
        elif 'trial' in changes or 'reviews' in changes:
            if case.get('readiness') and 'reviews' in changes:
                case['stage'] = 'C9'
            case.update(readiness=None)
        case.update(copy.deepcopy(changes))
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


def case_count():
    with connect() as con:
        return con.execute("SELECT COUNT(DISTINCT case_id) FROM snapshots").fetchone()[0]


def case_summaries():
    # Read only the latest profile per case. Never deserialize every prediction
    # or every saved revision to refresh the navigation list.
    with connect() as con:
        rows = con.execute("""
            SELECT s.case_id, s.revision,
                   json_extract(s.body, '$.stage', '$.profile', '$.updated_at')
            FROM (SELECT case_id, MAX(revision) rev FROM snapshots GROUP BY case_id) latest
            JOIN snapshots s ON s.case_id=latest.case_id AND s.revision=latest.rev
            ORDER BY s.rowid DESC
        """).fetchall()
    return [dict(id=k, revision=n, stage=stage, profile=profile, updated_at=stamp)
            for k,n,fields in rows for stage,profile,stamp in [json.loads(fields)]]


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
