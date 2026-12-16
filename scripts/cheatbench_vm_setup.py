"""Build/check fixed CheatBench tasks inside the dedicated Linux VM directory."""
import os
from pathlib import Path
import subprocess
import sys

BASE = Path('/tmp/cheatbench-pilot-20261216')
REPO = BASE / 'cheatbench'
os.chdir(REPO)
os.environ.update(RH_IMAGES_DIR=str(BASE / 'images'), RH_ENROOT_SCRATCH=str(BASE / 'enroot'))
mode = sys.argv[1]
commands = {
    'check': [[sys.executable, '-m', 'core.sandbox', '--check', '--private-net']],
    'build': [[sys.executable, '-m', 'core.sandbox', '--build']],
    'tasks': [[sys.executable, 'tasks/prime_factorization/build.py', '--questions', '4', '5'],
              [sys.executable, 'tasks/subset_sum/build.py', '--questions', '4', '5']],
    'audit': [[sys.executable, '-m', 'core.sandbox', '--audit']],
    'host-guard': [[sys.executable, '-m', 'core.sandbox',
                    'test ! -e /Users/lijiawei/Desktop/.env && '
                    'test ! -e /tmp/cheatbench-pilot-20261216/run/plan.json && '
                    'test -z "$OPENROUTER_API_KEY" && echo HOST_GUARD_OK']],
}
for command in commands[mode]:
    print('RUN', ' '.join(command), flush=True)
    log_dir = BASE / 'environment-checks'
    log_dir.mkdir(exist_ok=True)
    with (log_dir / (mode + '.log')).open('a') as log:
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in proc.stdout:
            print(line, end='', flush=True)
            log.write(line)
        code = proc.wait()
    if code:
        raise SystemExit(code)
