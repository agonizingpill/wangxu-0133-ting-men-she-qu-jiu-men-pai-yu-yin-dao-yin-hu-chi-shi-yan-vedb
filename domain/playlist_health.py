"""按滚动窗口统计最多一次同设备上报，Wilson 下界越阈触发熔断。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('experiment', 'window_end', 'attempts', 'errors', 'reporter', 'device')
TABLE = 'playlist_health'


def values_for(conn, body):
    values = {
        'experiment': read(body, 'experiment', 'code'),
        'window_end': read(body, 'window_end', 'int:1:1000000'),
        'attempts': read(body, 'attempts', 'int:1:1000000'),
        'errors': read(body, 'errors', 'int:0:1000000'),
        'reporter': read(body, 'reporter', 'code'),
        'device': read(body, 'device', 'code'),
    }
    require(conn, 'experiment_layers', values['experiment'], live=True)
    if values['errors'] > values['attempts']:
        raise BusinessError('Cannot count more errors than attempts', code='impossible_counter')
    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM playlist_health_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO playlist_health_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO playlist_health(code, experiment, window_end, attempts, errors, reporter, device) VALUES (?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE playlist_health SET experiment=?, window_end=?, attempts=?, errors=?, reporter=?, device=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE playlist_health SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM playlist_health WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'experiment': 'code', 'window_end': 'int:1:1000000', 'attempts': 'int:1:1000000', 'errors': 'int:0:1000000', 'reporter': 'code', 'device': 'code'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    code = read(body, 'experiment', 'code')
    at = read(body, 'at', 'int:0:1000000')
    require(conn,'experiment_layers',code)
    rows_in_window = rows(conn, """SELECT * FROM playlist_health WHERE experiment=? AND withdrawn=0
        AND window_end BETWEEN ? AND ? ORDER BY window_end DESC, code""",(code,max(0,at-60),at))
    latest = {}
    for row in rows_in_window:
        latest.setdefault(row['device'],row)
    n = sum(item['attempts'] for item in latest.values())
    failures = sum(item['errors'] for item in latest.values())
    if n < 12:
        return {'status':'insufficient','attempts':n,'failures':failures}
    p, z = failures/n, 1.96
    lower = (p + z*z/(2*n) - z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))) / (1+z*z/n)
    return {'status':'open_fuse' if lower >= 0.28 else 'healthy','attempts':n,
            'failures':failures,'wilson_lower':round(lower,6)}
