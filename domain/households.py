"""当班登记家庭匿名码，同日跨设备只保一个有效槽位。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('device', 'household', 'neighborhood', 'consented', 'valid_end', 'preferred')
TABLE = 'households'


def values_for(conn, body):
    values = {
        'device': read(body, 'device', 'code'),
        'household': read(body, 'household', 'code'),
        'neighborhood': read(body, 'neighborhood', 'choice:east:west'),
        'consented': read(body, 'consented', 'flag'),
        'valid_end': read(body, 'valid_end', 'int:0:1000000'),
        'preferred': read(body, 'preferred', 'choice:slow:normal'),
    }

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM households_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO households_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO households(code, device, household, neighborhood, consented, valid_end, preferred) VALUES (?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE households SET device=?, household=?, neighborhood=?, consented=?, valid_end=?, preferred=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE households SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM households WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'device': 'code', 'household': 'code', 'neighborhood': 'choice:east:west', 'consented': 'flag', 'valid_end': 'int:0:1000000', 'preferred': 'choice:slow:normal'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    code = read(body,'code','code')
    at = read(body,'at','int:0:1000000')
    group = pick(conn, TABLE, code)
    if not group or group['withdrawn'] or not group['consented']:
        return {'status':'baseline_only','consent_revision':None}
    if at >= group['valid_end']:
        return {'status':'expired','consent_revision':group['revision']}
    return {'status':'eligible','device':group['device'],'neighborhood':group['neighborhood'],
            'preferred':group['preferred'],'consent_revision':group['revision']}
