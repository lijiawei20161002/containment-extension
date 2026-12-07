"""Navigate the existing AgentMail console and capture its visible content area.

No mail is sent and no API credentials are accessed. Screenshots are unmodified.
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import ctypes
import json
import subprocess
import time

OUT=Path(__file__).resolve().parent
WINDOW=1791173436
TAB=1791173437

def apple(source):
    return subprocess.run(['osascript','-e',source],check=True,capture_output=True,text=True).stdout.strip()

parser=argparse.ArgumentParser()
parser.add_argument('name')
parser.add_argument('--click',nargs=2,type=int)
parser.add_argument('--path')
parser.add_argument('--links',action='store_true')
parser.add_argument('--zoom-out',type=int,default=0)
parser.add_argument('--zoom-reset',action='store_true')
parser.add_argument('--text')
parser.add_argument('--enter',action='store_true')
parser.add_argument('--top',action='store_true')
parser.add_argument('--wait',type=float,default=1.5)
args=parser.parse_args()
if not args.name.replace('-','').replace('_','').isalnum():raise ValueError('Simple capture name required')
url=apple(f'tell application "Google Chrome" to get URL of tab id {TAB} of window id {WINDOW}')
if not url.startswith('https://console.agentmail.to/dashboard/'):
    raise RuntimeError('Current tab is outside the AgentMail console')
apple(f'''tell application "Google Chrome"
set minimized of window id {WINDOW} to false
set bounds of window id {WINDOW} to {{0, 25, 1504, 802}}
set index of window id {WINDOW} to 1
activate
end tell''')
time.sleep(.4)
if args.links:
    print(apple('''tell application "System Events" to tell process "Google Chrome"
set foundLinks to {}
set allItems to entire contents of front window
repeat with e in allItems
try
if role of e is "AXLink" then set end of foundLinks to {name of e, value of attribute "AXURL" of e}
end try
end repeat
return foundLinks
end tell'''))
if args.path:
    if not args.path.startswith('/dashboard/inboxes'):
        raise ValueError('Only inbox navigation is supported')
    apple(f'tell application "Google Chrome" to set URL of tab id {TAB} of window id {WINDOW} to '+json.dumps('https://console.agentmail.to'+args.path))
if args.zoom_reset:
    apple('tell application "System Events" to keystroke "0" using command down')
for _ in range(args.zoom_out):
    apple('tell application "System Events" to keystroke "-" using command down')
if args.click:
    x,y=args.click
    apple(f'tell application "System Events" to tell process "Google Chrome" to click at {{{x}, {y}}}')
if args.text is not None:
    apple('tell application "System Events" to keystroke '+json.dumps(args.text))
if args.enter:
    apple('tell application "System Events" to key code 36')
if args.top:
    apple('tell application "System Events" to key code 126 using command down')
time.sleep(args.wait)
class Point(ctypes.Structure):
    _fields_=[('x',ctypes.c_double),('y',ctypes.c_double)]
cg=ctypes.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
cg.CGWarpMouseCursorPosition.argtypes=[Point]
cg.CGWarpMouseCursorPosition(Point(1200,50))
time.sleep(.6)
path=OUT/(args.name+'.png')
subprocess.run(['/usr/sbin/screencapture','-x','-R230,112,1274,685',str(path)],check=True)
url=apple(f'tell application "Google Chrome" to get URL of tab id {TAB} of window id {WINDOW}')
meta={'captured_at':datetime.now(timezone.utc).isoformat(),'url':url,
      'region_points':[230,112,1274,685],'capture':'macOS screencapture; original pixels',
      'file':path.name,'navigation':{'path':args.path,'click':args.click,'text':args.text,'enter':args.enter,'top':args.top}}
path.with_suffix('.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(meta,ensure_ascii=False))
