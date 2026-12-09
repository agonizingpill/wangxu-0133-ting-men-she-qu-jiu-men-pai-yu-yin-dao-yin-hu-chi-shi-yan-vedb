"""按时间和优先级为入口排他层选唯一获胜试验，并按匿名码稳定分桶。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('slot', 'base', 'treatment', 'start', 'stop', 'priority', 'fraction', 'salt')
TABLE = 'experiment_layers'


def values_for(conn, body):
    values = {
        'slot': read(body, 'slot', 'code'),
        'base': read(body, 'base', 'code'),
        'treatment': read(body, 'treatment', 'code'),
        'start': read(body, 'start', 'int:0:1000000'),
        'stop': read(body, 'stop', 'int:1:1000000'),
        'priority': read(body, 'priority', 'int:0:100'),
        'fraction': read(body, 'fraction', 'int:0:10000'),
        'salt': read(body, 'salt', 'code'),
    }
    require(conn, 'direction_clips', values['base'], live=True)
    require(conn, 'direction_clips', values['treatment'], live=True)
    if values['start'] >= values['stop'] or values['base'] == values['treatment']:
        raise BusinessError('Experiment requires a nonempty interval and different cards')
    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM experiment_layers_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO experiment_layers_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO experiment_layers(code, slot, base, treatment, start, stop, priority, fraction, salt) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE experiment_layers SET slot=?, base=?, treatment=?, start=?, stop=?, priority=?, fraction=?, salt=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE experiment_layers SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM experiment_layers WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'slot': 'code', 'base': 'code', 'treatment': 'code', 'start': 'int:0:1000000', 'stop': 'int:1:1000000', 'priority': 'int:0:100', 'fraction': 'int:0:10000', 'salt': 'code'}
    return read(body, column, policies[column])


from hashlib import sha256


def evaluate(conn, body, role):
    layer = read(body,'slot','code')
    at = read(body,'at','int:0:1000000')
    hash_id = read(body,'anonymous','code')
    options = rows(conn, """SELECT * FROM experiment_layers WHERE slot=? AND withdrawn=0
        AND start<=? AND ?<stop ORDER BY priority, code""", (layer,at,at))
    if not options:
        return {'status':'closed','slot':layer}
    experiment = options[0]
    digest = sha256(f"{experiment['salt']}|{hash_id}".encode()).digest()
    bucket = int.from_bytes(digest[:8],'big') % 10000
    selected = 'treatment' if bucket < experiment['fraction'] else 'base'
    return {'status':'open','experiment':experiment['code'],'experiment_revision':experiment['revision'],
            'bucket':bucket,'arm':selected,'clip':experiment[selected],
            'suppressed':[other['code'] for other in options[1:]]}
