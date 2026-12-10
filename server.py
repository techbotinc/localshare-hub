#!/usr/bin/env python3
"""
LocalShare Hub - Termux / PC Local Server
No extra pip packages needed - sirf Python 3 standard library
Features:
 - Files: Phone <-> PC upload / download / delete
 - Clipboard: shared text (phone se PC, PC se phone)
 - Modern frontend, drag & drop, mobile friendly
Run: python3 server.py
     python3 server.py 8080   (custom port)
"""
import os, sys, json, time, socket, mimetypes, urllib.parse, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
SHARED = BASE / "shared"
SHARED.mkdir(exist_ok=True)
CLIP_FILE = BASE / "clipboard.txt"
if not CLIP_FILE.exists():
    CLIP_FILE.write_text("", encoding="utf-8")

PORT = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 8000

# Also try to include Termux shared storage if available
EXTRA_DIRS = []
for p in [Path.home() / "storage" / "shared", Path("/sdcard/Download")]:
    if p.exists():
        EXTRA_DIRS.append(p)

def get_clip():
    try:
        return CLIP_FILE.read_text(encoding="utf-8", errors="ignore")
    except:
        return ""

def set_clip(text):
    CLIP_FILE.write_text(text, encoding="utf-8")

def human_size(n):
    for u in ["B","KB","MB","GB"]:
        if n < 1024: return f"{n:.0f} {u}" if u=="B" else f"{n:.1f} {u}"
        n/=1024
    return f"{n:.1f} TB"

def list_files():
    files=[]
    for f in sorted(SHARED.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if f.is_file() and not f.name.startswith("."):
            st=f.stat()
            files.append({"name":f.name,"size":st.st_size,"size_h":human_size(st.st_size),"mtime":int(st.st_mtime)})
    return files

def local_ips():
    ips=[]
    try:
        s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8",80))
        ips.append(s.getsockname()[0]); s.close()
    except: pass
    try:
        hostname=socket.gethostname()
        for ip in socket.gethostbyname_ex(hostname)[2]:
            if ip not in ips: ips.append(ip)
    except: pass
    if "127.0.0.1" not in ips: ips.append("127.0.0.1")
    return ips

FRONTEND = r"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>LocalShare Hub</title>
<script>(function(){try{var m=localStorage.getItem('lsh-theme')||'auto';var eff=m==='auto'?(window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):m;document.documentElement.dataset.theme=eff;document.documentElement.dataset.themeMode=m;}catch(e){document.documentElement.dataset.theme='dark';}})();</script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
/* Theme: default = Auto (system). data-theme is the EFFECTIVE theme */
:root{--bg:#0f1226;--card:rgba(255,255,255,.08);--border:rgba(255,255,255,.14);--text:#fff;--muted:rgba(255,255,255,.65);--accent:#6c5cff;--accent2:#00d4aa;--danger:#ff5a7a;--input:rgba(0,0,0,.28);--soft:rgba(255,255,255,.1);--dropbg:rgba(0,0,0,.15);--shadow:0 10px 30px #0003}
html[data-theme="light"]{--bg:#f6f7fb;--card:#ffffff;--border:rgba(23,26,46,.13);--text:#171a2e;--muted:rgba(23,26,46,.62);--accent:#6c5cff;--accent2:#00b894;--danger:#e8436f;--input:#f1f2f8;--soft:rgba(23,26,46,.07);--dropbg:#fbfbfe;--shadow:0 10px 30px rgba(23,26,46,.08)}
html[data-theme="light"] body{background:radial-gradient(1000px 600px at 20% -10%,#6c5cff22,transparent),radial-gradient(900px 500px at 90% 0%,#00b8941f,transparent),var(--bg)}
.theme-switch{display:flex;gap:4px;background:var(--soft);border:1px solid var(--border);padding:4px;border-radius:999px}
.theme-switch button{padding:7px 12px;border-radius:999px;background:transparent;color:var(--muted);font-size:13px}
.theme-switch button.active{background:var(--accent);color:#fff;box-shadow:0 4px 14px rgba(108,92,255,.35)}
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:radial-gradient(1000px 600px at 20% -10%,#3b2eff55,transparent),radial-gradient(900px 500px at 90% 0%,#00d4aa33,transparent),var(--bg);color:var(--text);min-height:100vh;padding:18px 14px 40px}
.wrap{max-width:880px;margin:0 auto}
header{display:flex;align-items:center;gap:14px;margin:10px 0 18px}
.logo{width:52px;height:52px;border-radius:16px;background:linear-gradient(135deg,var(--accent),var(--accent2));display:grid;place-items:center;font-size:26px;box-shadow:0 10px 30px #0006}
h1{font-size:24px;letter-spacing:.2px} .sub{color:var(--muted);font-size:13px;margin-top:2px}
.badge{margin-left:auto;background:#00d4aa22;border:1px solid #00d4aa55;color:#7dffdf;padding:6px 10px;border-radius:999px;font-size:12px;white-space:nowrap}
.card{background:var(--card);border:1px solid var(--border);border-radius:20px;padding:18px;margin-bottom:16px;backdrop-filter:blur(14px);box-shadow:var(--shadow)}
.card h2{font-size:17px;margin-bottom:6px;display:flex;align-items:center;gap:8px}
.hint{color:var(--muted);font-size:13px;line-height:1.5;margin-bottom:12px}
textarea{width:100%;min-height:130px;background:var(--input);border:1px solid var(--border);border-radius:14px;color:var(--text);padding:14px;font-size:15px;resize:vertical;outline:none}
textarea:focus{border-color:var(--accent)}
.row{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}
button,.btn{border:0;cursor:pointer;padding:11px 16px;border-radius:12px;font-weight:600;font-size:14px;text-decoration:none;display:inline-flex;align-items:center;gap:7px}
.primary{background:linear-gradient(135deg,var(--accent),#8a7cff);color:#fff}
.success{background:linear-gradient(135deg,#00b894,var(--accent2));color:#06281f}
.ghost{background:var(--soft);color:var(--text);border:1px solid var(--border)}
.danger{background:#ff5a7a22;color:#ff8aa0;border:1px solid #ff5a7a44}
.drop{border:2px dashed rgba(255,255,255,.25);border-radius:16px;padding:28px 14px;text-align:center;cursor:pointer;transition:.2s;background:var(--dropbg)}
.drop:hover,.drop.over{border-color:var(--accent2);background:rgba(0,212,170,.08)}
.drop p{color:var(--muted);font-size:13px;margin-top:6px}
.file{display:flex;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--border)}
.file:last-child{border-bottom:0}
.ficon{width:42px;height:42px;border-radius:12px;background:var(--soft);display:grid;place-items:center;font-size:20px;flex-shrink:0}
.fmeta{flex:1;min-width:0}.fname{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.fsize{color:var(--muted);font-size:12px;margin-top:2px}
.small{padding:8px 11px;font-size:13px;border-radius:10px}
.progress{height:8px;background:rgba(255,255,255,.12);border-radius:999px;overflow:hidden;margin-top:12px;display:none}
.progress i{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--accent),var(--accent2));transition:width .2s}
#toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%) translateY(80px);background:#111827;color:#fff;border:1px solid #ffffff33;padding:12px 16px;border-radius:999px;font-size:14px;box-shadow:0 10px 30px #0008;transition:.3s;z-index:99;max-width:92vw;text-align:center}
#toast.show{transform:translateX(-50%) translateY(0)}
.empty{color:var(--muted);text-align:center;padding:18px;font-size:14px}
.status{font-size:12px;color:var(--muted);margin-top:8px}
@media(max-width:560px){h1{font-size:20px}.badge{display:none}button{flex:1;justify-content:center}}
</style></head>
<body><div class="wrap">
<header><div class="logo">⇄</div><div><h1>LocalShare Hub</h1><div class="sub">Phone ⇄ PC &nbsp;•&nbsp; Files + Clipboard &nbsp;•&nbsp; No internet needed</div></div><div class="theme-switch" id="themeSwitch"><button data-mode="light" onclick="setTheme('light')">☀ Day</button><button data-mode="dark" onclick="setTheme('dark')">🌙 Night</button><button data-mode="auto" onclick="setTheme('auto')">◐ Auto</button></div><div class="badge">● Live Local</div></header>

<section class="card">
<h2>📋 Shared Clipboard</h2>
<p class="hint">Yahan text paste karo — dusri device par yehi page kholo, text waisa hi mil jayega. PC se copy kiya text phone par, phone ka text PC par.</p>
<textarea id="clip" placeholder="Yahan text likho ya paste karo..."></textarea>
<div class="row">
<button class="primary" onclick="saveClip()">⬆ Send Clipboard</button>
<button class="success" onclick="copyClip()">📋 Copy Text</button>
<button class="ghost" onclick="loadClip(true)">↻ Refresh</button>
<button class="danger" onclick="clearClip()">Clear</button>
</div>
<div class="status" id="clipStatus">Ready</div>
</section>

<section class="card">
<h2>📁 Files Transfer</h2>
<p class="hint">Phone se file bhejni ho to yahan upload karo, PC se download kar lo. PC se bhejni ho to PC wale browser se upload karo, phone se download kar lo.</p>
<div class="drop" id="drop"><div style="font-size:34px">⬆</div><b>Tap to select files</b><p>ya files yahan drag & drop karo • Multiple files allowed</p><input type="file" id="fileInput" multiple hidden></div>
<div class="progress" id="progWrap"><i id="prog"></i></div>
<div class="status" id="upStatus"></div>
<div id="fileList" style="margin-top:10px"></div>
<div class="row"><button class="ghost" onclick="loadFiles()">↻ Refresh Files</button></div>
</section>

<p style="text-align:center;color:var(--muted);font-size:12px">LocalShare Hub • Sirf aapke WiFi / Hotspot par chalta hai • Files server ke <b>shared</b> folder me rehti hain</p>
</div><div id="toast"></div>

<script>
const $=s=>document.querySelector(s);
function toast(m){let t=$('#toast');t.textContent=m;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),2600)}
async function loadClip(manual){
  try{let r=await fetch('/api/clipboard');let d=await r.json();
    if(document.activeElement!==$('#clip')||manual){$('#clip').value=d.text||''}
    $('#clipStatus').textContent=d.updated?('Last updated: '+new Date(d.updated*1000).toLocaleTimeString()):'Ready';
    if(manual) toast('Clipboard refresh ho gaya');
  }catch(e){}
}
async function saveClip(){
  let text=$('#clip').value;
  let r=await fetch('/api/clipboard',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});
  if(r.ok){toast('Clipboard dusri device ke liye save ho gaya ✓');loadClip()}
  else toast('Save fail');
}
async function copyClip(){
  let el=$('#clip'); el.select(); el.setSelectionRange(0,999999);
  try{await navigator.clipboard.writeText(el.value);toast('Copied ✓ Ab dusri jagah paste karo')}
  catch(e){document.execCommand('copy');toast('Copied ✓')}
}
function clearClip(){$('#clip').value='';saveClip()}
async function loadFiles(){
  let r=await fetch('/api/files');let d=await r.json();let box=$('#fileList');
  if(!d.files.length){box.innerHTML='<div class="empty">Abhi koi file nahi hai<br>Upar se pehli file upload karo</div>';return}
  box.innerHTML=d.files.map(f=>`<div class="file"><div class="ficon">${icon(f.name)}</div><div class="fmeta"><div class="fname">${esc(f.name)}</div><div class="fsize">${f.size_h} • ${new Date(f.mtime*1000).toLocaleString()}</div></div><a class="btn success small" href="/files/${encodeURIComponent(f.name)}" download>⬇ Download</a><button class="danger small" onclick="delFile('${encodeURIComponent(f.name)}')">Delete</button></div>`).join('')
}
function icon(n){let e=n.split('.').pop().toLowerCase();if(['jpg','jpeg','png','gif','webp'].includes(e))return'🖼️';if(['mp4','mkv','mov'].includes(e))return'🎬';if(['mp3','wav','m4a'].includes(e))return'🎵';if(['pdf'].includes(e))return'📕';if(['zip','rar','7z'].includes(e))return'🗜️';if(['doc','docx','txt'].includes(e))return'📄';return'📦'}
function esc(s){let d=document.createElement('div');d.textContent=s;return d.innerHTML}
async function delFile(name){if(!confirm('Ye file delete kar dun?'))return;await fetch('/api/files/'+name,{method:'DELETE'});toast('File delete ho gayi');loadFiles()}
let drop=$('#drop'),input=$('#fileInput');
drop.onclick=()=>input.click();
drop.ondragover=e=>{e.preventDefault();drop.classList.add('over')};
drop.ondragleave=()=>drop.classList.remove('over');
drop.ondrop=e=>{e.preventDefault();drop.classList.remove('over');upload(e.dataTransfer.files)};
input.onchange=()=>upload(input.files);
function upload(files){
  if(!files.length)return;
  let fd=new FormData();for(let f of files)fd.append('files',f);
  let xhr=new XMLHttpRequest();xhr.open('POST','/api/upload');
  $('#progWrap').style.display='block';
  xhr.upload.onprogress=e=>{if(e.lengthComputable){$('#prog').style.width=(e.loaded/e.total*100)+'%';$('#upStatus').textContent='Uploading... '+Math.round(e.loaded/e.total*100)+'%'}};
  xhr.onload=()=>{$('#progWrap').style.display='none';$('#prog').style.width='0';$('#upStatus').textContent='';if(xhr.status==200){toast('Files upload ho gayi ✓');loadFiles()}else toast('Upload fail: '+xhr.responseText)};
  xhr.onerror=()=>toast('Upload error');
  xhr.send(fd);
}
function setTheme(m){localStorage.setItem('lsh-theme',m);applyTheme()}
function applyTheme(){let m=localStorage.getItem('lsh-theme')||'auto';let eff=m==='auto'?(window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):m;document.documentElement.dataset.theme=eff;document.querySelectorAll('#themeSwitch button').forEach(b=>b.classList.toggle('active',b.dataset.mode===m))}
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change',()=>{if((localStorage.getItem('lsh-theme')||'auto')==='auto')applyTheme()});
applyTheme();
loadClip();loadFiles();
setInterval(()=>{if(document.activeElement!==$('#clip'))loadClip()},4000);
setInterval(loadFiles,8000);
</script></body></html>
"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt%args))
    def send_json(self, data, code=200):
        body=json.dumps(data).encode()
        self.send_response(code); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        u=urllib.parse.urlparse(self.path); path=urllib.parse.unquote(u.path)
        if path=="/" or path=="/index.html":
            body=FRONTEND.encode(); self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if path=="/api/clipboard":
            txt=get_clip(); mtime=int(CLIP_FILE.stat().st_mtime) if CLIP_FILE.exists() else 0
            self.send_json({"text":txt,"updated":mtime}); return
        if path=="/api/files":
            self.send_json({"files":list_files()}); return
        if path.startswith("/files/"):
            name=Path(path[len("/files/"):]).name
            f=SHARED/name
            if not f.exists() or not f.is_file(): self.send_json({"error":"not found"},404); return
            ctype=mimetypes.guess_type(str(f))[0] or "application/octet-stream"
            data=f.read_bytes()
            self.send_response(200); self.send_header("Content-Type",ctype); self.send_header("Content-Disposition",f'attachment; filename="{name}"'); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data); return
        self.send_json({"error":"not found"},404)
    def do_POST(self):
        u=urllib.parse.urlparse(self.path); path=u.path
        if path=="/api/clipboard":
            length=int(self.headers.get("Content-Length",0)); raw=self.rfile.read(length) if length else b"{}"
            try: data=json.loads(raw.decode() or "{}")
            except: data={}
            set_clip(str(data.get("text",""))); self.send_json({"ok":True}); return
        if path=="/api/upload":
            ctype=self.headers.get("Content-Type","")
            if "multipart/form-data" not in ctype: self.send_json({"error":"multipart required"},400); return
            m=re.search(r"boundary=([^;]+)",ctype)
            if not m: self.send_json({"error":"no boundary"},400); return
            boundary=b"--"+m.group(1).strip().strip('"').encode()
            length=int(self.headers.get("Content-Length",0)); body=self.rfile.read(length)
            saved=[]
            parts=body.split(boundary)
            for part in parts:
                if b"filename=" not in part: continue
                head,sep,content=part.partition(b"\r\n\r\n")
                if not sep: continue
                if content.endswith(b"\r\n"): content=content[:-2]
                if content.endswith(b"--"): content=content[:-2]
                fm=re.search(br'filename="([^"]+)"',head)
                if not fm: continue
                fname=Path(fm.group(1).decode(errors="ignore")).name
                if not fname: continue
                dest=SHARED/fname
                # duplicate rename
                if dest.exists():
                    stem=dest.stem; suf=dest.suffix; i=1
                    while dest.exists(): dest=SHARED/f"{stem}_{i}{suf}"; i+=1
                dest.write_bytes(content); saved.append(dest.name)
            self.send_json({"ok":True,"saved":saved}); return
        self.send_json({"error":"not found"},404)
    def do_DELETE(self):
        u=urllib.parse.urlparse(self.path); path=urllib.parse.unquote(u.path)
        if path.startswith("/api/files/"):
            name=Path(path[len("/api/files/"):]).name; f=SHARED/name
            if f.exists(): f.unlink(); self.send_json({"ok":True}); return
            self.send_json({"error":"not found"},404); return
        self.send_json({"error":"not found"},404)

if __name__=="__main__":
    ips=local_ips()
    print("\n"+"="*52)
    print("  LocalShare Hub chal gaya! 🚀")
    print("="*52)
    print(f"  Isi device par:  http://127.0.0.1:{PORT}")
    for ip in ips:
        if ip!="127.0.0.1":
            print(f"  Dusri device (PC/Phone) par kholo:")
            print(f"  👉  http://{ip}:{PORT}")
    print("\n  Note: Dono devices ek hi WiFi / Hotspot par hon.")
    print("  Band karne ke liye: CTRL + C")
    print("="*52+"\n")
    ThreadingHTTPServer(("0.0.0.0",PORT),Handler).serve_forever()
