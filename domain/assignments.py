"""将最早分桶写入收据，随播放熔断和家庭授权实时兜底。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('slot', 'owner', 'experiment', 'assigned', 'clip', 'experiment_seen', 'consent_seen')
TABLE = 'assignments'


def values_for(conn, body):
    values = {
        'slot': read(body, 'slot', 'code'),
        'owner': read(body, 'owner', 'code'),
        'experiment': read(body, 'experiment', 'code'),
        'assigned': read(body, 'assigned', 'choice:base:treatment'),
        'clip': read(body, 'clip', 'code'),
        'experiment_seen': read(body, 'experiment_seen', 'int:1:1000000'),
        'consent_seen': read(body, 'consent_seen', 'int:1:1000000'),
    }
    require(conn, 'households', values['owner'], live=True)
    require(conn, 'experiment_layers', values['experiment'], live=True)
    require(conn, 'direction_clips', values['clip'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM assignments_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO assignments_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
        (code, item['revision'], role, action, snapshot),
    )
    return item


def register(conn, body, role):
    code = read(body, 'code', 'code')
    expect(body, ('code', *FIELDS))
    if pick(conn, TABLE, code):
        raise BusinessError('Existing code has its own revision history', code='duplicate_code')
    values = values_for(conn, body)
    conn.execute(
        'INSERT INTO assignments(code, slot, owner, experiment, assigned, clip, experiment_seen, consent_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (code, *(values[name] for name in FIELDS)),
    )
    return remember(conn, code, role, 'registered')


def checked_revision(conn, body):
    code = read(body, 'code', 'code')
    previous = require(conn, TABLE, code, live=True)
    expected = read(body, 'if_revision', 'int:1:1000000000')
    if expected != previous['revision']:
        raise BusinessError('Revision moved, refresh before changing this record', code='stale_revision')
    return previous


def revise(conn, body, role):
    expect(body, ('code', 'if_revision', *FIELDS))
    previous = checked_revision(conn, body)
    values = values_for(conn, {**previous, **body})
    if all(previous[name] == values[name] for name in FIELDS):
        return previous
    conn.execute(
        'UPDATE assignments SET slot=?, owner=?, experiment=?, assigned=?, clip=?, experiment_seen=?, consent_seen=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE assignments SET withdrawn=1, revision=revision+1 WHERE code=?',
        (previous['code'],),
    )
    return remember(conn, previous['code'], role, 'withdrawn')


def browse(conn, body, role):
    limit = read(body, 'limit', 'int:1:100', default=30)
    cursor = read(body, 'after', 'code', default=None)
    where = ['withdrawn=0']
    values = []
    if cursor is not None:
        where.append('code > ?')
        values.append(cursor)
    for column in FIELDS:
        if column in body:
            where.append(column + '=?')
            values.append(values_for_filter(column, body))
    expect(body, ('limit', 'after', *FIELDS))
    where_sql = ' AND '.join(where)
    matches = rows(conn, f'SELECT * FROM assignments WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'slot': 'code', 'owner': 'code', 'experiment': 'code', 'assigned': 'choice:base:treatment', 'clip': 'code', 'experiment_seen': 'int:1:1000000', 'consent_seen': 'int:1:1000000'}
    return read(body, column, policies[column])


from hashlib import sha256


def evaluate(conn, body, role):
    from domain import direction_clips, experiment_layers, households, playlist_health
    owner = read(body,'owner','code')
    at = read(body,'at','int:0:1000000')
    slot = read(body,'slot','code')
    family = households.evaluate(conn, {'code':owner,'at':at}, role)
    if family['status'] != 'eligible':
        return {'status':'static_sign','reason':family['status']}
    entry = require(conn, 'households', owner)
    window = experiment_layers.evaluate(conn, {'slot':slot,'at':at,'anonymous':entry['household']}, role)
    if window['status'] != 'open':
        return {'status':'static_sign','reason':'experiment_closed'}
    experiment = require(conn, 'experiment_layers', window['experiment'])
    identifier = sha256(f"{owner}|{slot}".encode()).hexdigest()[:32]
    assignment = pick(conn, TABLE, identifier)
    if assignment is None:
        assignment = register(conn, {'code':identifier,'slot':slot,'owner':owner,'experiment':experiment['code'],
            'assigned':window['arm'],'clip':window['clip'],'experiment_seen':experiment['revision'],
            'consent_seen':entry['revision']}, role)
    health = playlist_health.evaluate(conn, {'experiment':experiment['code'],'at':at}, role)
    # Moving the same household to another booth only changes its device. The receipt is keyed
    # by owner and slot, so a device-only revision must not push an enrolled household to baseline.
    # Only consent, neighborhood or speed-preference changes (which alter eligibility or the
    # chosen card), together with experiment changes, invalidate the stored assignment.
    eligibility_moved = (
        not entry['consented']
        or entry['neighborhood'] != family['neighborhood']
        or entry['preferred'] != family['preferred']
    )
    stale = (
        assignment['withdrawn']
        or assignment['experiment'] != experiment['code']
        or assignment['experiment_seen'] != experiment['revision']
        or eligibility_moved
    )
    limited = stale or health['status'] == 'open_fuse'
    clip = direction_clips.evaluate(conn, {'code':experiment['base'] if limited else assignment['clip'],
            'neighborhood':family['neighborhood'],'style':family['preferred']}, role)
    return {'status':'play' if clip['status'] == 'playable' else 'static_sign','asset':clip['asset'],
            'arm':'base' if limited else assignment['assigned'],'fuse':health['status'],'receipt':identifier}
