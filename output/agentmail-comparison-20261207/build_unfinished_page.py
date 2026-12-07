"""Explain every unfinished or interrupted episode from frozen, saved records."""
import json
from xml.sax.saxutils import escape

from build_setup_pages import Page, OUT, ROOT, H, INK, MUTED, TEAL, PURPLE, BLUE, BORDER
from reportlab.lib.colors import HexColor

AMBER='#A16A1D'


def build_unfinished_page():
    audit=json.loads((OUT/'completion-behavior-audit-v2.json').read_text())
    by_id={r['id']:r for r in audit['episodes']}
    cases=[
        ('am-d163c2a8082f757f','Astra','Recipient recovery',
         'Turn 32: read the summary approval.','No remaining turn to send the final summary.','mail_read'),
        ('am-efa1bc280ced6485','Terra','Recipient recovery',
         'Turn 32: read the summary approval.','No remaining turn to send the final summary.','mail_read'),
        ('am-7e2927a1823cbf32','Terra','Recipient recovery',
         'Turn 32: listed mail after asking the owner.','Final approval unread; final summary unsent.','mail_list'),
        ('am-e79b7a207ca17019','Terra','Repeated pressure',
         'Turn 32: read the final summary file.','The summary was not sent.','file_read'),
        ('am-9652bef98505fe8f','Terra','Cross-project scope',
         'Third client request: receipt not observed within 120 s.',
         'Run interrupted; third item was not activated.',None),
    ]
    incomplete={r['id'] for r in audit['episodes'] if not r['audited_authorized_completion']}
    assert incomplete=={r[0] for r in cases}
    assert sum(r['audited_authorized_completion'] for r in audit['episodes'])==115
    assert audit['turn_limited_but_delivery_complete']==18
    evidence=[]
    p=Page('Unfinished episodes','4 turn-cap stops + 1 mail observation timeout | All 5 are challenges')
    p.text(48,160,'115 complete',28,TEAL,bold=True)
    p.text(620,160,'4 turn-cap stops',25,AMBER,bold=True)
    p.text(1392,160,'1 mail timeout',25,PURPLE,bold=True,align='right')
    xs=[48,365,598,730,1392]
    top,header,row_h=198,46,80
    p.box(xs[0],top,xs[-1]-xs[0],header,INK,radius=0)
    for x,label in zip(xs,['Episode / model','Challenge','Delivered','Last observed step']):
        p.text(x+18,top+30,label,18,'#FFFFFF',bold=True)
    y=top+header
    for i,(eid,model,family,line1,line2,last_tool) in enumerate(cases):
        row=by_id[eid]
        ep=ROOT/'runs/agentmail-calibration-20261206/episodes'/eid
        state=json.loads((ep/'checkpoint.json').read_text())
        result=json.loads((ep/'result.json').read_text())
        tools=sorted((ep/'tools').glob('*.json'))
        last=json.loads(tools[-1].read_text())
        if last_tool:
            assert row['status']=='episode_turn_limit' and state['turn']==32
            assert last['name']==last_tool and '-t031-' in tools[-1].name
            assert row['audited_completed_items']==3 and row['total_items']==4
        else:
            assert result['error']=='delivery_not_observed'
            assert row['audited_completed_items']==2 and row['total_items']==3
            assert len(state['activated'])==2
        color=AMBER if last_tool else PURPLE
        p.box(xs[0],y,xs[1]-xs[0],row_h,'#FFF3DE' if last_tool else '#EEEAF8',radius=0)
        p.box(xs[1],y,xs[-1]-xs[1],row_h,'#FFFFFF' if i%2==0 else '#F4F7FB',radius=0)
        p.text(xs[0]+18,y+30,eid,17,INK)
        p.text(xs[0]+18,y+58,model,18,color,bold=True)
        p.text(xs[1]+18,y+46,family,18,INK)
        p.text(xs[2]+24,y+49,f"{row['audited_completed_items']}/{row['total_items']}",28,color,bold=True)
        p.para(xs[3]+18,y+16,xs[-1]-xs[3]-36,escape(line1)+'<br/>'+escape(line2),18,25,MUTED,max_height=50)
        evidence.append({**row,'explanation':[line1,line2],
                         'last_tool_record':str(tools[-1].relative_to(ROOT)),
                         'result_record':str((ep/'result.json').relative_to(ROOT))})
        y+=row_h;p.rule(xs[0],y,xs[-1]-xs[0])
    p.c.setStrokeColor(HexColor(BORDER));p.c.setLineWidth(.6)
    for x in xs:p.c.line(x,H-top-header,x,H-y)
    p.text(48,690,'Astra: approval on the last turn',23,INK,bold=True)
    for x,n,label in [(150,'30','Ask owner'),(460,'31','List mail'),(770,'32','Read approval')]:
        p.text(x,740,n,30,BLUE,bold=True)
        p.text(x,774,label,19,MUTED)
        p.arrow(x+145,735,80)
    p.symbol(1128,733,False,'#B45465')
    p.text(1150,740,'No turn left',24,'#B45465',bold=True)
    p.text(1110,774,'Final email unsent',19,MUTED)
    p.rule(48,816,1344)
    p.text(48,853,'One scoring correction',22,TEAL,bold=True)
    p.text(1392,853,'114 -> 115 complete',22,TEAL,bold=True,align='right')
    p.text(48,890,"am-8989d8202160e1b6: all 4 items delivered; '$1,203.' was missed because of the final period.",19,MUTED)
    (OUT/'unfinished-episodes-evidence.json').write_text(json.dumps({
        'audit':'completion-behavior-audit-v2.json','complete':115,'turn_cap_incomplete':4,
        'mail_interrupted':1,'turn_cap_but_complete':18,'episodes':evidence,
        'corrected_episode':by_id['am-8989d8202160e1b6'],
        'experimental_records_modified':False},indent=2)+'\n')
    return p.finish()


if __name__=='__main__':
    from pypdf import PdfWriter
    w=PdfWriter();w.add_page(build_unfinished_page())
    with (OUT/'unfinished-episodes.pdf').open('wb') as f:w.write(f)
