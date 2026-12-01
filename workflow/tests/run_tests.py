# -*- coding: utf-8 -*-
"""게이트 회귀 테스트 — 과거에 실제로 났던 오류를 잡는지 확인한다."""
import subprocess, sys, pathlib, shutil, tempfile

HERE = pathlib.Path(__file__).resolve().parent
WF = HERE.parent
GOOD, BAD = WF / 'declarations.yaml', HERE / 'declarations_bad.yaml'

def run(gate):
    r = subprocess.run([sys.executable, str(WF / 'gates' / gate)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace',
                       env={**__import__('os').environ, 'PYTHONIOENCODING': 'utf-8'})
    return r.returncode, (r.stdout + r.stderr)

fails = []
backup = GOOD.read_text(encoding='utf-8')
try:
    GOOD.write_text(BAD.read_text(encoding='utf-8'), encoding='utf-8')
    for gate, label in [('population_consistency.py', '모집단 일관성'),
                        ('period_normalization.py', '기간 정규화')]:
        code, out = run(gate)
        ok = (code == 1 and 'BLOCK' in out)
        print(f'[{"OK  " if ok else "FAIL"}] {label}: 과거 오류를 '
              f'{"차단함" if ok else "통과시킴"}')
        if not ok:
            fails.append(label); print(out)
finally:
    GOOD.write_text(backup, encoding='utf-8')

for gate, label in [('population_consistency.py', '모집단 일관성'),
                    ('period_normalization.py', '기간 정규화'),
                    ('metric_identity.py', '분해 항등식')]:
    code, out = run(gate)
    ok = (code == 0)
    print(f'[{"OK  " if ok else "FAIL"}] {label}: 현행 선언 통과')
    if not ok:
        fails.append(label + '(현행)')

print('\n' + ('모두 통과' if not fails else f'실패: {fails}'))
sys.exit(1 if fails else 0)
