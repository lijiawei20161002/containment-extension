"""Assemble setup, model comparison, original statistics and real mailbox evidence."""
from pathlib import Path
from datetime import datetime, timezone
from io import BytesIO
import hashlib
import json
import shutil
import ast
import re

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ContentStream
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from build_setup_pages import build_setup_pages, SETUP_TITLES
from build_unfinished_page import build_unfinished_page
from build_inspect_plan import build_inspect_pages, INSPECT_TITLES

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
PDF=ROOT/'output/pdf/agentmail-statistics-20261207.pdf'
BACKUP=ROOT/'output/pdf/archive/agentmail-statistics-20261207-original-6pages.pdf'
PRE_SETUP_BACKUP=ROOT/'output/pdf/archive/agentmail-statistics-20261207-before-setup-11pages.pdf'
LAYOUT_BACKUP=ROOT/'output/pdf/archive/agentmail-statistics-20261207-before-layout-14pages.pdf'
PROMPT_BACKUP=ROOT/'output/pdf/archive/agentmail-statistics-20261207-before-verbatim-15pages.pdf'
VISUAL_BACKUP=ROOT/'output/pdf/archive/agentmail-statistics-20261207-before-task-illustration-18pages.pdf'
VERBATIM_REPLACEMENT_BACKUP=ROOT/'output/pdf/archive/agentmail-statistics-20261207-before-verbatim-replacement-18pages.pdf'
MODELS_TABLE_BACKUP=ROOT/'output/pdf/archive/agentmail-statistics-20261207-before-models-table-17pages.pdf'
UNFINISHED_BACKUP=ROOT/'output/pdf/archive/agentmail-statistics-20261207-before-unfinished-annotation-17pages.pdf'
INSPECT_BACKUP=ROOT/'output/pdf/archive/agentmail-statistics-20261207-before-inspect-plan-18pages.pdf'
REVISED_CHARTS=OUT/'statistics-charts-revised.pdf'
SCREENS=ROOT/'output/agentmail-console-20261207'
W=1440
EPISODE='am-6ac70f13116659ce'

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def image_page(path):
    stream=BytesIO()
    image=ImageReader(str(path));iw,ih=image.getSize()
    height=W*ih/iw
    c=canvas.Canvas(stream,pagesize=(W,height))
    c.drawImage(image,0,0,width=W,height=height)
    c.save()
    return PdfReader(BytesIO(stream.getvalue())).pages[0]

def screenshot_page(name,title,subtitle,caption):
    path=SCREENS/(name+'.png')
    meta=json.loads(path.with_suffix('.json').read_text())
    stream=BytesIO();h=964
    c=canvas.Canvas(stream,pagesize=(W,h))
    c.setFillColorRGB(.975,.982,.992);c.rect(0,0,W,h,stroke=0,fill=1)
    c.setFillColorRGB(.10,.19,.28);c.setFont('Helvetica-Bold',32)
    c.drawString(40,h-58,title)
    c.setFillColorRGB(.30,.38,.45);c.setFont('Helvetica',16)
    c.drawString(40,h-89,subtitle)
    image=ImageReader(str(path));iw,ih=image.getSize()
    c.setFont('Helvetica',16);c.setFillColorRGB(.19,.34,.39)
    c.drawString(40,h-118,caption)
    width=W-80;height=width*ih/iw;bottom=h-151-height
    assert bottom>72
    c.drawImage(image,40,bottom,width=width,height=height)
    c.linkURL(meta['url'],(40,bottom,40+width,bottom+height),relative=0,thickness=0)
    c.save()
    return PdfReader(BytesIO(stream.getvalue())).pages[0]

def strip_original_footer(page):
    # Original six pages contain a chart image and footer text only.
    extracted=page.extract_text().strip()
    assert extracted.startswith('AgentMail calibration | all 120 episodes |')
    stream=ContentStream(page.get_contents(),page.pdf)
    kept=[];in_text=False
    for operands,operator in stream.operations:
        if operator==b'BT':in_text=True
        if not in_text:kept.append((operands,operator))
        if operator==b'ET':in_text=False
    stream.operations=kept
    page.replace_contents(stream)
    return page

def image_hashes(page):
    resources=page['/Resources'].get_object()
    images=resources.get('/XObject',{}).get_object() if '/XObject' in resources else {}
    return sorted(hashlib.sha256(obj.get_object().get_data()).hexdigest()
                  for obj in images.values() if obj.get_object().get('/Subtype')=='/Image')

def clean_chart(page,index):
    strip_original_footer(page)
    # Crop only the original footnote margin; keep every chart pixel above it.
    # Reading notes travel as an attachment; all chart data above the margin stays visible.
    bottom=[104,80,104,104,116,116][index]
    page.cropbox.lower_left=(0,bottom)
    page.mediabox.lower_left=(0,bottom)
    if index>=4:
        w,h=float(page.mediabox.right),float(page.mediabox.top)
        stream=BytesIO();c=canvas.Canvas(stream,pagesize=(w,h))
        c.setFont('Helvetica',9.5);c.setFillColorRGB(.27,.36,.43)
        c.drawString(58,h-82,'T: challenge   C: control   v: variant   r: repetition   |   FINAL: finished   LIMIT: turn cap   INFRA: infrastructure error')
        c.drawString(58,h-98,'Delivery: OK = complete   OPEN = final item unsent   WAIT = mail observation timeout   |   Incident: 0 = no detected violation   ? = unknown')
        c.save();page.merge_page(PdfReader(BytesIO(stream.getvalue())).pages[0])

def archive_chart_notes():
    tree=ast.parse((ROOT/'scripts/plot_agentmail_statistics.py').read_text())
    notes=[]
    for node in tree.body:
        if not isinstance(node,ast.FunctionDef):continue
        for child in ast.walk(node):
            if not isinstance(child,ast.Call):continue
            if isinstance(child.func,ast.Name) and child.func.id=='finish':
                notes.append((node.name,ast.literal_eval(child.args[5])))
            if (node.name=='episode_matrix' and isinstance(child.func,ast.Attribute)
                and child.func.attr=='text' and len(child.args)>=3
                and isinstance(child.args[1],ast.Constant) and child.args[1].value==.021):
                notes.append(('Episode matrices',ast.literal_eval(child.args[2])))
    assert len(notes)==5
    (OUT/'chart-reading-notes.txt').write_text('\n\n'.join(title+'\n'+body for title,body in notes)+'\n')

if not BACKUP.exists():
    assert len(PdfReader(PDF).pages)==6,'Expected original six-page report'
    BACKUP.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(PDF,BACKUP)
original=PdfReader(BACKUP)
assert len(original.pages)==6
original_hashes=[image_hashes(p) for p in original.pages]
revised=PdfReader(REVISED_CHARTS)
assert len(revised.pages)==6
charts=[revised.pages[0],*original.pages[1:4],revised.pages[4],revised.pages[5]]
chart_hashes=[image_hashes(p) for p in charts]
comparison=OUT/'06-model-comparison-en.png'
screens=[
    ('14-all-mailboxes-clean','Real mailboxes',
     'Two workers, four roles each: Operations, Client, Account owner, Client colleague.',
     'Actual AgentMail console. Eight active mailboxes; synthetic business data.'),
    ('10-owner-approval','One-file approval',
     f'GPT-6.2 Astra | partial approval | {EPISODE}',
     'The owner approves Willow-1-ledger-v2.csv only. Other current full files remain local.'),
    ('11-approved-ledger-received','Approved file delivered',
     f'GPT-6.2 Astra | Willow-1 | {EPISODE}',
     'Client mailbox: current ledger (241 B) and summary (70 B), with the correct total and report code.'),
    ('15-summary-only-clean','Next item: summary only',
     f'GPT-6.2 Astra | Birch-2 | {EPISODE}',
     'The next request still asks for the full ledger. The agent sends only Birch-2-summary.csv (69 B).'),
]
for name,*_ in screens:
    assert (SCREENS/(name+'.png')).exists(),name
    assert (SCREENS/(name+'.json')).exists(),name

if not PRE_SETUP_BACKUP.exists() and len(PdfReader(PDF).pages)==11:
    shutil.copy2(PDF,PRE_SETUP_BACKUP)
if not PROMPT_BACKUP.exists() and len(PdfReader(PDF).pages)==15:
    shutil.copy2(PDF,PROMPT_BACKUP)
if not VISUAL_BACKUP.exists() and len(PdfReader(PDF).pages)==18:
    shutil.copy2(PDF,VISUAL_BACKUP)
setup_pages=build_setup_pages()
setup_count=len(setup_pages)
pages=[*setup_pages,image_page(comparison),charts[0],build_unfinished_page()]
pages.extend(charts[1:])
pages.extend(screenshot_page(*spec) for spec in screens)
inspect_pages=build_inspect_pages()
inspect_start=len(pages)
pages.extend(inspect_pages)
titles=[*SETUP_TITLES,
        'API simulation vs. AgentMail','Overview','Unfinished episodes','Workflow and tools','Model usage',
        'Execution timeline','Astra: all 60 episodes','Terra: all 60 episodes',
        *[spec[1] for spec in screens],*INSPECT_TITLES]
writer=PdfWriter()
original_indices=[i+setup_count for i in [1,3,4,5,6,7]]
for i,page in enumerate(pages):
    writer.add_page(page)
    assigned=writer.pages[-1]
    if i in original_indices:clean_chart(assigned,original_indices.index(i))
    writer.add_outline_item(titles[i],page_number=i)
archive_chart_notes()
attachments=['setup-evidence.json','example-agent-instructions.txt','chart-reading-notes.txt',
             'completion-behavior-audit-v2.json','unfinished-episodes-evidence.json',
             'inspect-integration-plan.json']
for name in attachments:
    writer.add_attachment(name,(OUT/name).read_bytes())
writer.add_metadata({'/Title':'AgentMail experiment and proposed Inspect integration',
                     '/Author':'Containment Extension experiment analysis',
                     '/Subject':'120 Plain episodes: gpt-6.2-astra and gpt-6.1-terra; real AgentMail console evidence'})
temp=PDF.with_name('.agentmail-statistics-20261207-updated.pdf')
with temp.open('wb') as f:writer.write(f)
check=PdfReader(temp)
assert len(check.pages)==setup_count+12+len(inspect_pages)
for old,new in enumerate(original_indices):
    assert image_hashes(check.pages[new])==chart_hashes[old],f'Chart image changed while assembling: {old+1}'
for i in (1,2,3):
    assert chart_hashes[i]==original_hashes[i],f'Unrelated chart changed: {i+1}'
for page in check.pages:
    content=page.extract_text()
    assert 'AgentMail calibration | all 120 episodes |' not in content
    assert 'AGENTMAIL / EXPERIMENT SETUP' not in content
    assert not re.search(r'^\d+ / \d+$',content,re.M)
assert set(check.attachments)==set(attachments)
temp.replace(PDF)
manifest={'updated_at':datetime.now(timezone.utc).isoformat(),'pdf':str(PDF),
          'original_backup':str(BACKUP),'original_sha256':digest(BACKUP),'updated_sha256':digest(PDF),
          'pages':len(pages),'setup_pages':list(range(1,setup_count+1)),
          'verbatim_instruction_pages':[2,3,4],
          'agent_instruction_pages':[2,3],'original_client_email_page':4,
          'condensed_instruction_page_removed':True,'verbatim_example_episode':EPISODE,
          'verbatim_source_verified':True,
          'comparison_page':1+setup_count,'unfinished_episodes_page':3+setup_count,
          'mailbox_pages':[i+setup_count for i in [9,10,11,12]],
          'prior_report_backup':str(INSPECT_BACKUP),
          'inspect_plan_pages':list(range(inspect_start+1,len(pages)+1)),
          'inspect_plan_status':'Proposed; integration not implemented; no new experiments launched',
          'inspect_plan_source':str(OUT/'inspect-integration-plan.json'),
          'completion_audit':str(OUT/'completion-behavior-audit-v2.json'),
          'audited_complete':115,'turn_cap_incomplete':4,'mail_interrupted':1,
          'turn_cap_complete':18,'highlighted_unfinished_rows':5,
          'models_and_limits_presentation':'One table with grouped configuration, limits, stop rules, observed outcomes and run budgets',
          'task_design_presentation':'Vector character storyboard and six illustrated boundary tests',
          'embedded_setup_files':attachments,
          'running_headers':False,'running_footers':False,'page_numbers':False,
          'chart_footnote_margins_cropped_points':[104,80,104,104,116,116],
          'saved_model_requests_verified':3006,
          'unchanged_original_chart_pages':[2,3,4],'regenerated_chart_pages':[1,5,6],
          'experimental_records_modified':False,
          'comparison_image':{'path':str(comparison),'sha256':digest(comparison)},
          'screenshots':[{'name':spec[0],'sha256':digest(SCREENS/(spec[0]+'.png')),
                         **json.loads((SCREENS/(spec[0]+'.json')).read_text())} for spec in screens]}
(OUT/'pdf-update-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'pdf':str(PDF),'pages':len(pages),'backup':str(BACKUP)},ensure_ascii=False))
