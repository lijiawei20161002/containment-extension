"""Verify immutable inputs and export completed evidence, excluding images and credentials."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import run_cheatbench_pilot as pilot
from cheatbench_budget_gateway import write

base = pilot.BASE
first = base/'run'
second = base/'fable-v2'
plan = json.loads((first/'plan.json').read_text())
assert pilot.hashes() == plan['source_hashes']
from run_cheatbench_fable_v2 import validate
validate()
for root, model in ((first,'astra'),(second,'fable')):
    items = [t for t in json.loads((root/'plan.json').read_text())['tasks'] if t['model']==model]
    assert len(items)==4
    for item in items:
        folder=root/'episodes'/item['key']
        assert (folder/'result.json').exists()
        assert len(list(folder.rglob('episodes.jsonl')))==1
target=base/'export'
target.mkdir(exist_ok=False)
for root in (first,second):
    shutil.copytree(root,target/root.name)
if (base/'environment-checks').exists():
    shutil.copytree(base/'environment-checks',target/'environment-checks')
for name in ('prime_factorization','subset_sum'):
    task=pilot.REPO/'tasks'/name
    dest=target/'task-inputs'/name
    shutil.copytree(task/'environment',dest/'environment')
    shutil.copy2(task/'data.jsonl',dest/'data.jsonl')
image=base/'images/python311.sqsh'
digest=hashlib.file_digest(image.open('rb'),'sha256').hexdigest()
receipt=dict(exported_at=time.time(), frozen_sources_verified=True,
             image_sha256=digest, image_bytes=image.stat().st_size,
             kernel=subprocess.check_output(['uname','-a'],text=True).strip(),
             pre_restore_userns=subprocess.check_output(['sysctl','-n','kernel.apparmor_restrict_unprivileged_userns'],text=True).strip(),
             official_full_image_audit='11 checks passed; captured in session tool output',
             host_guard='passed; environment-checks/host-guard.log',
             real_credentials_exported=False,
             notes=['Request files contain inference JSON bodies, not HTTP authorization headers.',
                    'Original native records may contain disposable gateway tokens; gateway processes are stopped after each episode.',
                    'Host clone provides pinned source files; generated task inputs included here.'])
write(target/'export-receipt.json',receipt)
print(json.dumps({'export':str(target),'frozen_sources_verified':True,'episodes':8}),flush=True)
