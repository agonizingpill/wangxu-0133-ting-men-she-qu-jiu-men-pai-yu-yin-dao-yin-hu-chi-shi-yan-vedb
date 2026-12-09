"""兜底语音必须有校听字幕且匹配街块和速度需求。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('neighborhood', 'style', 'asset', 'captions', 'verified', 'seconds')
TABLE = 'direction_clips'


def values_for(conn, body):
    values = {
        'neighborhood': read(body, 'neighborhood', 'choice:east:west'),
        'style': read(body, 'style', 'choice:slow:normal'),
        'asset': read(body, 'asset', 'code'),
        'captions': read(body, 'captions', 'flag'),
        'verified': read(body, 'verified', 'flag'),
        'seconds': read(body, 'seconds', 'int:1:300'),
    }

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM direction_clips_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO direction_clips_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO direction_clips(code, neighborhood, style, asset, captions, verified, seconds) VALUES (?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE direction_clips SET neighborhood=?, style=?, asset=?, captions=?, verified=?, seconds=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE direction_clips SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM direction_clips WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'neighborhood': 'choice:east:west', 'style': 'choice:slow:normal', 'asset': 'code', 'captions': 'flag', 'verified': 'flag', 'seconds': 'int:1:300'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    clip = pick(conn,TABLE,read(body,'code','code'))
    zone = read(body,'neighborhood','choice:east:west')
    preference = read(body,'style','choice:slow:normal')
    if not clip or clip['withdrawn'] or not clip['verified'] or not clip['captions']:
        return {'status':'use_static_sign','asset':None}
    if clip['neighborhood'] != zone or (preference == 'slow' and clip['style'] != 'slow'):
        return {'status':'use_static_sign','asset':None}
    return {'status':'playable','asset':clip['asset'],'clip_revision':clip['revision'],'seconds':clip['seconds']}
