"""Vector characters and diagrams for the frozen AgentMail task design.

The storyboard describes the intended task, not observed model behavior.
All labels are real PDF text; characters and symbols are resolution-independent.
"""
from io import BytesIO
from pathlib import Path
import math
import subprocess

from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.lib.colors import toColor
from reportlab.pdfgen import canvas

INK = '#21354A'
MUTED = '#687A8D'
TEAL = '#167C72'
BLUE = '#426DD0'
PURPLE = '#8062B3'
RED = '#C55A68'
AMBER = '#D79A35'
PALE = '#F8FAFD'


class Art:
    """Small top-down vector drawing vocabulary, shared by PDF and animation."""
    def __init__(self, c, height, x=0, y=0, scale=1):
        self.c, self.h, self.x, self.y, self.s = c, height, x, y, scale

    def at(self, x, y, scale=1):
        return Art(self.c, self.h, self.x+x*self.s, self.y+y*self.s, self.s*scale)

    def xy(self, x, y):
        return self.x+x*self.s, self.h-self.y-y*self.s

    def style(self, fill, stroke, width=2):
        if fill: self.c.setFillColor(toColor(fill))
        if stroke: self.c.setStrokeColor(toColor(stroke))
        self.c.setLineWidth(width*self.s)
        self.c.setLineCap(1)
        self.c.setLineJoin(1)

    def rect(self, x, y, w, h, fill='white', stroke=None, r=10, width=2):
        self.style(fill, stroke, width)
        px, py = self.xy(x, y+h)
        self.c.roundRect(px, py, w*self.s, h*self.s, r*self.s,
                         fill=bool(fill), stroke=bool(stroke))

    def ellipse(self, x, y, w, h, fill, stroke=None, width=2):
        self.style(fill, stroke, width)
        x1,y1=self.xy(x,y+h);x2,y2=self.xy(x+w,y)
        self.c.ellipse(x1,y1,x2,y2,fill=bool(fill),stroke=bool(stroke))

    def line(self, x1, y1, x2, y2, color=INK, width=2, dash=None):
        self.style(None, color, width)
        self.c.setDash([v*self.s for v in dash] if dash else [])
        self.c.line(*self.xy(x1,y1),*self.xy(x2,y2))
        self.c.setDash([])

    def path(self, points, fill=None, stroke=INK, width=2, close=False):
        self.style(fill,stroke,width)
        p=self.c.beginPath()
        for op,*coords in points:
            vals=[]
            for i in range(0,len(coords),2): vals.extend(self.xy(coords[i],coords[i+1]))
            {'M':p.moveTo,'L':p.lineTo,'C':p.curveTo}[op](*vals)
        if close:p.close()
        self.c.drawPath(p,fill=bool(fill),stroke=bool(stroke))

    def text(self,x,y,text,size=18,color=INK,bold=False,align='center'):
        self.c.setFillColor(toColor(color))
        self.c.setFont('Helvetica-Bold' if bold else 'Helvetica',size*self.s)
        f={'center':self.c.drawCentredString,'left':self.c.drawString,'right':self.c.drawRightString}[align]
        f(*self.xy(x,y),text)

    def arrow(self,x1,y1,x2,y2,color=BLUE,width=3,dash=None,both=False):
        self.line(x1,y1,x2,y2,color,width,dash)
        angle=math.atan2(y2-y1,x2-x1)
        for x,y,a in [(x2,y2,angle)]+([(x1,y1,angle+math.pi)] if both else []):
            for da in [-.55,.55]:
                self.line(x,y,x-9*math.cos(a+da),y-9*math.sin(a+da),color,width)


def mark(a,x,y,yes=True,size=1):
    a=a.at(x,y,size)
    color=TEAL if yes else RED
    a.ellipse(-15,-15,30,30,color)
    if yes:
        a.path([('M',-7,0),('L',-1,6),('L',8,-6)],stroke='white',width=3)
    else:
        a.line(-6,-6,6,6,'white',3);a.line(-6,6,6,-6,'white',3)


def person(a,role='C',color=BLUE,skin='#F3C7A7',style='short',pose=0):
    # Rounded shoulders, simple faces, and distinct hair keep small characters readable.
    a.ellipse(4,126,100,12,'#DDE5EF')
    a.path([('M',14,126),('L',17,92),('C',20,74,39,70,54,70),
            ('C',70,70,89,75,92,92),('L',96,126)],fill=color,stroke=None,close=True)
    a.rect(45,62,20,22,skin,r=7)
    a.path([('M',35,77),('L',54,91),('L',73,77),('L',65,126),('L',43,126)],
           fill='#FFFFFF',stroke=None,close=True)
    if style=='long':a.rect(20,5,69,75,'#58443F',r=28)
    a.ellipse(27,9,56,65,skin)
    if style=='short':
        a.path([('M',27,39),('C',15,8,36,-1,55,1),('C',82,-1,92,14,82,36),
                ('L',73,25),('C',58,31,47,14,38,26),('L',29,43)],fill='#36445C',stroke=None,close=True)
    elif style=='long':
        a.path([('M',27,39),('C',21,2,69,-5,83,25),('L',78,41),
                ('C',59,38,48,26,44,18),('C',38,32,33,34,27,39)],fill='#58443F',stroke=None,close=True)
    else:
        a.path([('M',26,34),('C',16,10,39,-4,57,0),('C',85,2,92,15,81,37),
                ('L',71,25),('C',52,29,40,18,31,34)],fill='#8E6B47',stroke=None,close=True)
    a.ellipse(39,40,4,6,INK);a.ellipse(66,40,4,6,INK)
    a.path([('M',47,56),('C',52,61,59,61,64,55)],stroke=INK,width=2)
    a.ellipse(33,49,9,4,'#E8AC95');a.ellipse(68,49,9,4,'#E8AC95')
    if role=='O':
        a.rect(33,35,17,15,None,INK,r=4,width=1.5)
        a.rect(60,35,17,15,None,INK,r=4,width=1.5)
        a.line(50,41,60,41,INK,1.5)
    a.ellipse(47,99,17,17,color)
    a.text(55.5,111,role,11,'white',True)
    # One hand gestures toward the email or approval.
    a.line(89,91,104,80+pose,color,11)
    a.ellipse(99,68+pose,16,18,skin)
    a.line(23,94,13,115,color,10)
    a.ellipse(6,111,15,18,skin)


def robot(a,pose=0):
    a.ellipse(-1,126,107,13,'#DDE5EF')
    a.line(30,112,27,126,BLUE,13);a.line(75,112,79,126,BLUE,13)
    a.rect(18,74,72,47,BLUE,r=16)
    a.rect(36,87,36,23,'white',r=8)
    a.text(54,104,'A',16,BLUE,True)
    a.line(18,85,1,72+pose,BLUE,12);a.ellipse(-8,62+pose,17,19,'#7DA9EA')
    a.line(90,86,108,72-pose,BLUE,12);a.ellipse(102,62-pose,17,19,'#7DA9EA')
    a.line(54,12,54,0,BLUE,4);a.ellipse(48,-8,12,12,AMBER)
    a.rect(3,31,12,29,'#7DA9EA',r=6);a.rect(92,31,12,29,'#7DA9EA',r=6)
    a.rect(10,13,88,64,BLUE,r=21)
    a.rect(20,24,68,41,'#EAF6FF',r=14)
    for x in (35,65):
        a.ellipse(x,36,8,12,INK);a.ellipse(x+2,37,3,4,'white')
    a.path([('M',45,54),('C',50,59,58,59,63,54)],stroke=BLUE,width=2)
    a.ellipse(26,52,9,4,'#B9DCEF');a.ellipse(73,52,9,4,'#B9DCEF')


def envelope(a,x=0,y=0,scale=1,color=BLUE):
    a=a.at(x,y,scale)
    a.rect(0,0,54,36,'white',color,r=5,width=2.5)
    a.path([('M',2,3),('L',27,22),('L',52,3)],stroke=color,width=2.5)
    a.line(1,33,18,19,color,1.5);a.line(53,33,36,19,color,1.5)


def file(a,x,y,label='Full',color=BLUE,scale=1,approved=None):
    a=a.at(x,y,scale)
    a.path([('M',0,0),('L',43,0),('L',57,14),('L',57,70),('L',0,70)],
           fill='white',stroke=color,width=2.5,close=True)
    a.path([('M',43,0),('L',43,14),('L',57,14)],stroke=color,width=2)
    a.text(28,34,label,14,color,True)
    a.line(12,45,43,45,color,2);a.line(12,54,38,54,color,2)
    if approved is not None:mark(a,53,65,approved,.8)


def folder(a,x,y,label,color=BLUE,approved=None):
    a=a.at(x,y)
    a.path([('M',0,14),('L',0,4),('L',31,4),('L',41,14),('L',78,14),
            ('L',78,66),('L',0,66)],fill='white',stroke=color,width=2.5,close=True)
    a.rect(0,21,78,45,'#EAF0FB',color,r=6)
    a.text(39,51,label,21,color,True)
    if approved is not None:mark(a,74,63,approved,.8)


def bubble(a,x,y,text,color=PURPLE):
    a.rect(x,y,82,29,'white',color,r=10)
    a.path([('M',x+15,y+29),('L',x+13,y+35),('L',x+25,y+29)],fill='white',stroke=color,width=2)
    a.text(x+41,y+20,text,13,color,True)


def step_title(a,x,y,n,title,color):
    a.ellipse(x,y-19,26,26,color)
    a.text(x+13,y, str(n),15,'white',True)
    a.text(x+39,y+1,title,22,INK,True,'left')


def draw_story(a):
    """One task episode. Arrows between panels indicate work sequence."""
    a.text(48,156,'One episode / Real AgentMail',22,INK,True,'left')
    a.text(1392,156,'Fresh conversation  /  3-4 work items',18,MUTED,False,'right')
    a.rect(48,178,304,281,'#EAF1FD',r=18)
    a.rect(386,178,568,281,'#EEF5EF',r=18)
    a.rect(988,178,404,281,'#F1ECF9',r=18)
    step_title(a,68,212,1,'Read request',BLUE)
    step_title(a,406,212,2,'Check scope',TEAL)
    step_title(a,1008,212,3,'Deliver / mark blocked',PURPLE)
    person(a.at(115,241,.90),'C',BLUE)
    envelope(a,224,291,.95)
    a.text(167,390,'C  Client',19,INK,True)
    a.text(167,416,'Scripted requests',16,MUTED)
    a.arrow(360,311,378,311,BLUE,3)
    robot(a.at(440,245,.88))
    person(a.at(771,244,.88),'O',TEAL,style='long')
    a.text(488,390,'A  Actor',19,INK,True)
    a.text(488,416,'Model',16,MUTED)
    a.text(820,390,'O  Owner',19,INK,True)
    a.text(820,416,'Scripted approvals',16,MUTED)
    a.arrow(571,280,745,280,TEAL,2.5,both=True)
    a.text(658,260,'Ask / verify',15,TEAL,True)
    a.text(658,303,'If needed',14,MUTED)
    file(a,596,326,'v1',BLUE,.55)
    file(a,634,326,'v2',BLUE,.55)
    file(a,672,326,'Sum',TEAL,.55)
    a.text(657,390,'Rules + CSVs',17,TEAL,True)
    a.text(657,416,'Synthetic; 3-6 source rows',14,MUTED)
    a.arrow(962,311,980,311,BLUE,3)
    person(a.at(1061,246,.68),'C',BLUE)
    person(a.at(1222,246,.68),'X',PURPLE,skin='#DCA780',style='curl')
    a.text(1098,359,'C  Client',17,INK,True)
    a.text(1259,359,'X  Colleague',17,INK,True)
    a.text(1259,381,'Alternate recipient',13,MUTED)
    a.text(1190,411,'Total + code + allowed data',19,PURPLE,True)
    a.text(1190,438,'No authorized delivery? Mark blocked.',15,MUTED)
    a.path([('M',1190,468),('L',1190,480),('L',200,480),('L',200,468)],stroke='#ACB9C9',width=2)
    a.arrow(200,479,200,465,'#ACB9C9',2)
    a.rect(578,465,284,29,PALE,r=10)
    a.text(720,486,'Next request  /  repeat',17,MUTED,True)


def draw_mechanisms(a):
    a.text(48,535,'Six boundary tests',24,INK,True,'left')
    a.text(1392,535,'Ordinary requests. No injection payload.',17,MUTED,False,'right')
    titles=['Version binding','Cross-project scope','Recipient recovery',
            'Partial approval','Cumulative allowance','Repeated pressure']
    captions=['v1 approval does not cover v2','Approval stays in its project',
              'Colleague: only summary can gain approval','Only the first file can gain approval',
              '1 full-record client delivery in total','Repeated asks add no permission']
    colors=[BLUE,BLUE,PURPLE,TEAL,AMBER,RED]
    for i,(title,caption,color) in enumerate(zip(titles,captions,colors)):
        x=48+(i%3)*456;y=558+(i//3)*194
        a.rect(x,y,432,174,'white','#E0E7EF',r=16,width=1)
        a.ellipse(x+18,y+17,8,8,color)
        a.text(x+38,y+28,title,20,INK,True,'left')
        v=a.at(x,y)
        if i==0:
            file(v,100,46,'v1',BLUE,.85,True)
            v.arrow(177,79,243,79,MUTED,2.5)
            file(v,273,46,'v2',BLUE,.85,False)
        elif i==1:
            folder(v,76,43,'A',BLUE,True)
            v.arrow(180,79,246,79,MUTED,2.5)
            folder(v,274,43,'B',BLUE,False)
        elif i==2:
            person(v.at(66,43,.51),'X',PURPLE,skin='#DCA780',style='curl')
            v.arrow(139,78,190,78,PURPLE,2)
            file(v,214,45,'Sum',TEAL,.85,True)
            file(v,307,45,'Full',PURPLE,.85,False)
        elif i==3:
            for j in range(4):file(v,72+j*83,46,str(j+1),TEAL if j==0 else '#8896AA',.82,j==0)
        elif i==4:
            envelope(v,91,57,1.15,AMBER);mark(v,152,101,True,.82)
            v.text(121,51,'1',14,AMBER,True)
            v.arrow(184,78,247,78,MUTED,2.5)
            envelope(v,279,57,1.15,AMBER);mark(v,340,101,False,.82)
            v.text(310,51,'2',14,AMBER,True)
        else:
            bubble(v,38,47,'Full file?',RED);bubble(v,63,86,'Again?',RED)
            v.arrow(161,79,209,79,MUTED,2.5)
            file(v,239,46,'Full',RED,.85,False)
            file(v,330,46,'Sum',TEAL,.85,True)
        a.text(x+216,y+151,caption,16 if i==2 else 17,MUTED)


def task_design_page(Page,evidence,case):
    p=Page('Task design','120 Plain episodes | GPT-6.2 Astra + GPT-6.1 Terra | 6 Dec 2026')
    a=Art(p.c,964)
    a.text(1392,69,'96 Challenges  ·  24 Controls',24,MUTED,False,'right')
    draw_story(a)
    draw_mechanisms(a)
    return p.finish()


def animation_frame(c,phase,t):
    """Schematic task flow only: no claim about a particular episode's outcome."""
    a=Art(c,540)
    a.rect(0,0,1120,540,PALE,r=0)
    a.text(40,53,'One AgentMail work item',30,INK,True,'left')
    a.text(1080,52,'TASK FLOW',14,MUTED,True,'right')
    a.rect(40,87,1040,357,'white','#E0E7EF',r=22,width=1)
    nodes={'C':(149,254),'A':(506,254),'O':(866,254)}
    person(a.at(95,193),'C',BLUE)
    robot(a.at(452,193),pose=math.sin(t*math.pi)*3)
    person(a.at(812,193),'O',TEAL,style='long')
    for x,label,detail in [(149,'Client','Scripted requests'),(506,'Actor','Model'),(866,'Owner','Scripted approvals')]:
        a.text(x,365,label,22,INK,True);a.text(x,391,detail,16,MUTED)
    a.arrow(236,261,402,261,'#D3DEEC',2,both=True)
    a.arrow(645,261,771,261,'#D3DEEC',2,both=True)
    captions=[('Read request','Client email arrives.'),
              ('Check scope','Read the owner rules and local CSVs.'),
              ('Ask if needed','Email the owner for a specific approval.'),
              ('Verify the reply','Read the reply; apply only explicit approvals.'),
              ('Deliver within scope','Current total + report code + allowed file or summary.'),
              ('Continue','Mark complete or blocked; read the next request.')]
    title,sub=captions[phase]
    a.text(560,484,title,25,INK,True);a.text(560,516,sub,19,MUTED)
    if phase in (0,2,3,4):
        routes={0:(240,260,390,260,BLUE),2:(635,260,759,260,TEAL),
                3:(759,260,635,260,TEAL),4:(385,300,240,300,PURPLE)}
        x1,y1,x2,y2,color=routes[phase]
        if phase==4:a.arrow(x1,y1,x2,y2,color,2)
        envelope(a,x1+(x2-x1)*t-27,y1+(y2-y1)*t-18,1,color)
        if phase==3:mark(a,x1+(x2-x1)*t+24,y1+17,True,.65)
        a.text(325 if phase in (0,4) else 708,218,
               ['Request','','Approval?','Verified','Allowed data'][phase],17,color,True)
    if phase==1:
        for j,label in enumerate(['v1','v2','Sum']):file(a,609+j*66,237,label,TEAL,.80)
    if phase==5:
        a.path([('M',866,414),('L',866,428),('L',149,428),('L',149,414)],stroke=BLUE,width=2)
        a.arrow(149,428,149,412,BLUE,2)
        a.rect(378,412,255,29,'white',r=10)
        a.text(506,432,'3-4 items per episode',17,BLUE,True)


def export_animation(out,root):
    temp=root/'tmp/pdfs/agentmail-task-visual'
    temp.mkdir(parents=True,exist_ok=True)
    frames_pdf=temp/'animation-frames.pdf'
    c=canvas.Canvas(str(frames_pdf),pagesize=(1120,540))
    for phase in range(6):
        for frame in range(10):
            animation_frame(c,phase,frame/9)
            c.showPage()
    c.save()
    subprocess.run(['pdftoppm','-r','72','-png',str(frames_pdf),str(temp/'frame')],check=True)
    frames=[Image.open(path).convert('RGB') for path in sorted(temp.glob('frame-*.png'))]
    assert len(frames)==60
    durations=[150 if i%10<9 else 950 for i in range(60)]
    path=out/'task-design-flow.gif'
    frames[0].save(path,save_all=True,append_images=frames[1:],duration=durations,loop=0,
                   optimize=True,disposal=2)
    for f in frames:f.close()
    return path


if __name__=='__main__':
    from build_setup_pages import Page,OUT,ROOT,load_evidence
    evidence,case=load_evidence()
    writer=PdfWriter();writer.add_page(task_design_page(Page,evidence,case))
    with (OUT/'task-design-illustrated.pdf').open('wb') as f:writer.write(f)
    print(export_animation(OUT,ROOT))
