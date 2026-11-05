# -*- coding: utf-8 -*-
"""eda.sql 을 순서대로 실행하고 결과를 출력한다.
실행: python3 src/run_sql.py   (레포 루트에서)
"""
import re, sys, duckdb, pandas as pd
pd.set_option('display.width', 200); pd.set_option('display.max_columns', 40)

SQL = __file__.rsplit('/', 1)[0] + '/../sql/eda.sql'
con = duckdb.connect()
text = open(SQL, encoding='utf-8').read()

for stmt in [s.strip() for s in text.split(';') if s.strip()]:
    name = re.search(r'@name (\S+)', stmt)
    body = '\n'.join(l for l in stmt.splitlines() if not l.strip().startswith('--'))
    if not body.strip():
        continue
    try:
        res = con.execute(body)
        if body.lstrip().upper().startswith(('SELECT','WITH')):
            df = res.fetchdf()
            print('\n' + '=' * 70)
            print(name.group(1) if name else 'SELECT')
            print('=' * 70)
            print(df.to_string(index=False))
    except Exception as e:
        print(f'\n[FAIL] {name.group(1) if name else body[:50]}\n  {e}', file=sys.stderr)
