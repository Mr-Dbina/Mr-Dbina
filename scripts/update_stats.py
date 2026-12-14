"""Refreshes the MOMENTUM numbers between the stats markers in README.md.

Run: GITHUB_TOKEN=... python scripts/update_stats.py   (or --self-test, no token needed)
"""
import json, os, re, sys, urllib.request
from pathlib import Path

README = Path(__file__).resolve().parent.parent / 'README.md'
USER = 'Mr-Dbina'
QUERY = '''query($login: String!) { user(login: $login) {
  repositories(privacy: PUBLIC, ownerAffiliations: OWNER) { totalCount }
  contributionsCollection { contributionCalendar {
    totalContributions weeks { contributionDays { contributionCount } } } } } }'''


def fetch():
    req = urllib.request.Request(
        'https://api.github.com/graphql',
        json.dumps({'query': QUERY, 'variables': {'login': USER}}).encode(),
        {'Authorization': f'Bearer {os.environ["GITHUB_TOKEN"]}', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get('errors'):
        sys.exit(f'GitHub API error: {data["errors"]}')
    return data['data']['user']


def render(user):
    cal = user['contributionsCollection']['contributionCalendar']
    active = sum(d['contributionCount'] > 0 for w in cal['weeks'] for d in w['contributionDays'])
    return (f'<h3>{cal["totalContributions"]:,} contributions · {active} active days</h3>'
            f'In the last year, across {user["repositories"]["totalCount"]} public repositories')


def replace(text, body):
    new, n = re.subn(r'(<!-- stats:start -->).*?(<!-- stats:end -->)', lambda m: m[1] + body + m[2], text, flags=re.S)
    if n != 1:
        sys.exit(f'Expected one stats block in README.md, found {n}')
    return new


def self_test():
    days = [{'contributionCount': c} for c in (0, 3, 1200)]
    body = render({'repositories': {'totalCount': 13}, 'contributionsCollection': {
        'contributionCalendar': {'totalContributions': 1203, 'weeks': [{'contributionDays': days}]}}})
    assert '1,203 contributions · 2 active days' in body and '13 public' in body
    assert replace('a<!-- stats:start -->old<!-- stats:end -->b', 'new') == 'a<!-- stats:start -->new<!-- stats:end -->b'
    try:
        replace('no markers', 'new')
    except SystemExit:
        return print('ok')
    raise AssertionError('missing markers must fail')


if __name__ == '__main__':
    if '--self-test' in sys.argv:
        self_test()
    else:
        README.write_text(replace(README.read_text(encoding='utf-8'), render(fetch())), encoding='utf-8', newline='\n')
