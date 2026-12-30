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
import os, sys, json, time, socket, mimetypes, urllib.parse, re, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
SHARED = BASE / "shared"
SHARED.mkdir(exist_ok=True)
CLIP_FILE = BASE / "clipboard.txt"
HIST_FILE = BASE / "clipboard_history.json"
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

def get_history():
    try:
        return json.loads(HIST_FILE.read_text(encoding="utf-8"))
    except:
        return []

def add_history(text):
    hist=get_history()
    hist=[h for h in hist if h.get("text")!=text]
    hist.insert(0,{"text":text,"ts":int(time.time())})
    HIST_FILE.write_text(json.dumps(hist[:20], ensure_ascii=False), encoding="utf-8")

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
    def rank(ip):
        if ip.startswith("192.168.") or ip.startswith("10."): return 0
        if ip.startswith("172.") and ip.split(".")[1].isdigit() and 16 <= int(ip.split(".")[1]) <= 31: return 0
        if ip == "127.0.0.1": return 2
        return 1
    ips.sort(key=rank)
    return ips

FRONTEND = r"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>LocalShare Hub</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 512 512'><rect width='512' height='512' rx='112' fill='%23FFFFFF'/><circle cx='198' cy='256' r='80' fill='none' stroke='%232563EB' stroke-width='44'/><circle cx='314' cy='256' r='80' fill='none' stroke='%23059669' stroke-width='44'/><path d='M242.7 189.7A80 80 0 0 1 266.6 214.8' fill='none' stroke='%23FFFFFF' stroke-width='62' stroke-linecap='round'/><path d='M242.7 189.7A80 80 0 0 1 266.6 214.8' fill='none' stroke='%232563EB' stroke-width='44' stroke-linecap='round'/></svg>">
<script>(function(){try{var m=localStorage.getItem('lsh-theme')||'auto';var eff=m==='auto'?(window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):m;document.documentElement.dataset.theme=eff;}catch(e){document.documentElement.dataset.theme='dark';}})();</script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{--bg:#000000;--surface:#0C0C0D;--surface-2:#181818;--input-bg:#121212;--border:#262626;--border-row:#1F1F22;--text:#F8FAFC;--text-2:#94A3B8;--text-label:#94A3B8;--accent-text:#34D399;--accent-btn:#047857;--on-accent:#FFFFFF;--accent-soft:#052E22;--success:#34D399;--live-bg:#052E22;--live-text:#34D399;--danger:#F87171;--danger-bg:#2A0E0E;--danger-border:#5B2121;--seg-bg:#181818;--seg-on:#262626;--shadow:0 10px 28px rgba(0,0,0,.45);--tile-img-bg:#2A1D05;--tile-img:#FBBF24;--tile-vid-bg:#2D0E18;--tile-vid:#FB7185;--tile-aud-bg:#1E1533;--tile-aud:#A78BFA;--tile-zip-bg:#042F2E;--tile-zip:#2DD4BF;--tile-doc-bg:#052E22;--tile-doc:#34D399;--tile-slate-bg:#1E293B;--tile-slate:#94A3B8;--sp-1:4px;--sp-2:8px;--sp-3:12px;--sp-4:16px;--sp-5:20px;--sp-6:24px;--r-sm:12px;--r-md:14px;--r-lg:16px;--r-xl:20px;--r-pill:999px;--fs-label:11px;--fs-caption:12.5px;--fs-body:14px;--fs-row:14.5px;--fs-heading:15.5px;--fs-title:19px}
html[data-theme="light"]{--bg:#F8FAFC;--surface:#FFFFFF;--surface-2:#F1F5F9;--input-bg:#F8FAFC;--border:#E2E8F0;--border-row:#EDF1F7;--text:#0F172A;--text-2:#475569;--text-label:#64748B;--accent-text:#2563EB;--accent-btn:#2563EB;--on-accent:#FFFFFF;--accent-soft:#EFF6FF;--success:#15803D;--live-bg:#DCFCE7;--live-text:#166534;--danger:#B91C1C;--danger-bg:#FEF2F2;--danger-border:#FECACA;--seg-bg:#EEF2F9;--seg-on:#FFFFFF;--shadow:0 10px 28px rgba(15,23,42,.10);--tile-img-bg:#FEF3C7;--tile-img:#B45309;--tile-vid-bg:#FFE4E6;--tile-vid:#BE123C;--tile-aud-bg:#EDE9FE;--tile-aud:#7C3AED;--tile-zip-bg:#CCFBF1;--tile-zip:#0F766E;--tile-doc-bg:#EFF6FF;--tile-doc:#2563EB;--tile-slate-bg:#E2E8F0;--tile-slate:#475569}
body{font-family:Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--text);min-height:100vh;padding:var(--sp-5) var(--sp-4) 110px;font-variant-numeric:tabular-nums}
.wrap{max-width:640px;margin:0 auto}
.icn{width:18px;height:18px;flex:0 0 auto}button .icn{width:16px;height:16px}.ficon .icn{width:20px;height:20px}nav.bottom .ic .icn{width:22px;height:22px}.ibtn .icn{width:18px;height:18px}
header.top{display:flex;align-items:center;gap:6px;margin-bottom:16px;flex-wrap:nowrap}
.logo{width:36px;height:36px;border-radius:var(--r-md);display:grid;place-items:center;background:#FFFFFF;border:1px solid #E2E8F0;flex:none}
.logo svg{width:30px;height:auto;display:block}
.ht{flex:1;min-width:0}
header.top h1{font-size:16px;font-weight:700;letter-spacing:-.02em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ht .sub{font-size:12.5px;color:var(--text-2)}
.pill{display:flex;align-items:center;gap:5px;font-size:12.5px;font-weight:700;padding:6px 8px;flex:none;border-radius:var(--r-pill);background:var(--live-bg);color:var(--live-text);white-space:nowrap}
.top-act{flex:none;width:44px;height:44px;min-height:44px;padding:0;display:grid;place-items:center;background:var(--surface-2);color:var(--text-2);border:1px solid var(--border);border-radius:var(--r-md)}
.top-act .icn{width:20px;height:20px}
@media (min-width:560px){header.top h1{font-size:19px}}
.view{display:none}.view.active{display:block}
#view-home.active{display:flex;flex-direction:column}
#view-home .hero{order:1}#view-home .grid{display:contents}
#view-home #files{order:2}#view-home #clipboard{order:3}#view-home #recent{order:4}#view-home .devices-card{order:5}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--r-xl);padding:var(--sp-4);margin-bottom:var(--sp-4)}
.card h2{font-size:var(--fs-heading);font-weight:700;letter-spacing:-.01em;display:flex;align-items:center;gap:var(--sp-2);margin-bottom:var(--sp-2);white-space:nowrap}
.card h2>svg{display:none}
.card .right-note{margin-left:auto;color:var(--accent-text);background:var(--surface-2);font-size:var(--fs-caption);font-weight:700;padding:3px 10px;border-radius:var(--r-pill);white-space:nowrap;flex:none}
.card .right-note:empty{display:none}
.hero{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
.hero-main{flex:1;min-width:0}
.hero-label{font-size:11px;font-weight:700;letter-spacing:.12em;color:var(--accent-text);text-transform:uppercase}
.hero-name{font-size:var(--fs-caption);color:var(--text-2);margin:-6px 0 12px}
.hero-addr{display:block;margin:4px 0 10px;background:none;border:0;padding:0;color:var(--text);font-weight:700;font-size:19px;letter-spacing:-.01em;text-align:left;font-family:ui-monospace,Menlo,Consolas,monospace;overflow-wrap:anywhere}
.addr-btns{display:flex;gap:8px}
#qrBox{background:#fff;border-radius:var(--r-md);padding:8px;line-height:0;flex:none}
#qrBox svg{width:84px;height:84px}
#files{background:transparent;border:0;padding:0;margin-bottom:0}
#files h2{display:none}
.drop{cursor:pointer}
.drop.over{outline:2px dashed var(--accent-text);outline-offset:4px;border-radius:var(--r-lg)}
.drop .cloud,.drop b,.drop p{display:none}
button,.btn{border:0;cursor:pointer;min-height:44px;padding:0 16px;border-radius:var(--r-md);font-weight:600;font-size:14px;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;gap:7px;font-family:inherit;background:var(--surface-2);color:var(--text);white-space:nowrap}
.primary,.teal{background:var(--accent-btn);color:var(--on-accent)}
.drop .primary{width:100%;min-height:56px;border-radius:var(--r-lg);font-size:16.5px;font-weight:700;box-shadow:0 8px 20px rgba(37,99,235,.28);margin-bottom:10px}
html[data-theme="dark"] .drop .primary{box-shadow:0 8px 24px rgba(5,150,105,.35)}
.ghost{background:var(--surface-2);color:var(--accent-text)}
html[data-theme="dark"] .ghost{background:var(--surface-2);color:var(--text);border:1px solid #2A2A2A}
.chips{display:flex;gap:10px;margin-bottom:14px;flex-wrap:wrap}
.chip{flex:1 1 140px;min-height:50px;background:var(--surface);border:1px solid var(--border);border-radius:var(--r-md);color:var(--text);font-weight:600;font-size:14.5px;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:8px}
.uprow{background:var(--surface);border:1px solid var(--border);border-radius:var(--r-lg);padding:12px 14px;margin-bottom:10px}
.uprow .top{display:flex;gap:10px;align-items:baseline}
.uprow .nm{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:14.5px}
.uprow .pc{margin-left:auto;font-weight:700;font-size:var(--fs-caption);color:var(--accent-text)}
.uprow .meta{color:var(--text-2);font-size:12.5px;margin-top:2px}
.bar{height:5px;background:var(--border);border-radius:var(--r-pill);margin-top:8px;overflow:hidden}
.bar i{display:block;height:100%;width:0;background:var(--accent-btn);border-radius:var(--r-pill);transition:width .2s}
textarea{width:100%;min-height:64px;scroll-margin-bottom:120px;background:var(--input-bg);border:1.5px dashed var(--border);border-radius:var(--r-md);color:var(--text);padding:14px;font-size:16px;line-height:1.5;resize:vertical;outline:none;font-family:inherit}
textarea:focus{border-color:var(--accent-text);border-style:solid}
#clip{min-height:56px}#clip2{min-height:96px;border-style:solid}
.btnrow{display:flex;gap:8px;margin-top:12px;align-items:center;flex-wrap:wrap}
.btnrow>button{flex:1 1 28%;justify-content:center}.btnrow .icon-btns{order:4;margin-left:auto}
.btnrow .icon-btns{flex:none}
#clipboard .btnrow button:nth-child(1){order:2}
#clipboard .btnrow button:nth-child(2){order:3}
#clipboard .btnrow button:nth-child(3){order:1}
#view-clipboard .btnrow button:nth-child(1){order:2}
#view-clipboard .btnrow button:nth-child(2){order:3}
#view-clipboard .btnrow button:nth-child(3){order:1}
.icon-btns{display:flex;gap:8px;margin-left:auto}
.ibtn{width:44px;height:44px;background:var(--surface);border:1px solid var(--border);border-radius:var(--r-sm);color:var(--text-2);cursor:pointer;display:grid;place-items:center;padding:0;min-height:44px}
.clipmeta{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px}.clipmeta .synced{color:var(--success);font-weight:600;font-size:var(--fs-caption)}.clipmeta .right-note{margin-left:0}
.clipfoot{display:flex;justify-content:space-between;gap:10px;margin-top:10px;font-size:12.5px;color:var(--text-label)}
.clipfoot .synced{color:var(--success);font-weight:600}
.file,.devrow,.hist{display:flex;align-items:center;gap:12px;padding:9px 0;border-bottom:1px solid var(--border-row)}
.file:last-child,.devrow:last-child,.hist:last-child{border-bottom:0}
.ficon{width:44px;height:44px;border-radius:var(--r-md);display:grid;place-items:center;flex:none}
.fmeta,.devrow .dmeta,.hist .prev{flex:1;min-width:0}
.fname,.devrow .dname,.hist .txt{font-weight:600;font-size:14.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fsize,.devrow .dsub,.hist .tm{color:var(--text-2);font-size:12.5px;margin-top:2px}
.devrow .on{color:var(--success);font-size:var(--fs-caption);font-weight:700;white-space:nowrap;flex:none}
.devrow .off{color:var(--text-label);font-size:12.5px;white-space:nowrap}
.fbtn{width:44px;height:44px;border-radius:var(--r-md);display:grid;place-items:center;text-decoration:none;cursor:pointer;border:1px solid var(--border);background:var(--surface);color:var(--text);padding:0;flex:none}
.fbtn.del{color:var(--danger)}
.empty{color:var(--text-label);padding:16px 0;font-size:14px;text-align:center}
.page-h{font-size:24px;font-weight:800;letter-spacing:-.03em;margin:2px 0 14px}
.searchbar{width:100%;min-height:52px;background:var(--surface);border:1.5px solid var(--border);border-radius:var(--r-lg);color:var(--text);padding:0 16px;font-size:16px;outline:none;scroll-margin-bottom:120px;font-family:inherit;margin-bottom:12px}
.searchbar:focus{border-color:var(--accent-text)}
.searchbar::placeholder{color:var(--text-label)}
#view-files.active{display:flex;flex-direction:column}
#view-files .page-h{order:0}#view-files .searchbar{order:1}#view-files .fchips{order:2}#view-files .storage-card{order:3}#view-files #groupList{order:4}
.storage-bar{height:8px;background:var(--border);border-radius:var(--r-pill);overflow:hidden;margin:4px 0 8px}
.storage-bar i{display:block;height:100%;background:var(--accent-btn);border-radius:var(--r-pill)}
.small-note{color:var(--text-2);font-size:var(--fs-caption)}
.fchips{display:flex;gap:8px;overflow-x:auto;padding:0 0 14px;scrollbar-width:none}
.fchips::-webkit-scrollbar{display:none}
.fchip{flex:0 0 auto;min-height:44px;background:var(--surface);border:1px solid var(--border);border-radius:var(--r-pill);color:var(--text-2);padding:0 16px;font-weight:600;font-size:14px;cursor:pointer;font-family:inherit}
.fchip.active{background:var(--accent-btn);border-color:var(--accent-btn);color:#fff}
.ghead{font-size:11px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--text-label);margin:6px 0 8px}
#groupList .card{padding:6px 16px}
.fab{position:fixed;right:20px;bottom:104px;width:58px;height:58px;border-radius:var(--r-lg);background:var(--accent-btn);color:#fff;font-size:26px;z-index:60;display:none;place-items:center;padding:0;box-shadow:0 10px 24px rgba(37,99,235,.4)}
.fab.show{display:grid}
.hist{cursor:pointer}
.hist.current .ficon{outline:2px solid var(--accent-text)}
.danger-btn{width:100%;min-height:52px;border-radius:var(--r-lg);background:var(--danger-bg);border:1px solid var(--danger-border);color:var(--danger);font-weight:700;font-size:15px;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:8px;font-family:inherit;margin-bottom:14px}
.set-group{font-size:11px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--text-label);margin:16px 0 8px}
.set-group:first-of-type{margin-top:0}
.srow{display:flex;align-items:center;gap:12px;padding:11px 0;border-bottom:1px solid var(--border-row);min-height:48px}
.srow:last-child{border-bottom:0}
.srow .k{font-weight:600;font-size:14.5px}
.srow .v{margin-left:auto;color:var(--text-2);font-size:14px;text-align:right}
.mono{font-family:ui-monospace,Menlo,Consolas,monospace}
.danger-txt{color:var(--danger)}
nav.bottom{display:flex;align-items:stretch;position:fixed;left:16px;right:16px;bottom:16px;max-width:608px;margin:0 auto;background:var(--surface);border:1px solid var(--border);border-radius:24px;padding:6px;z-index:50;box-shadow:var(--shadow)}
nav.bottom button{flex:1;min-width:0;overflow:hidden;background:transparent;color:var(--text-label);font-size:11px;font-weight:600;padding:8px 0 6px;border-radius:var(--r-lg);min-height:52px;flex-direction:column;gap:3px}
nav.bottom button .ic{display:block}
nav.bottom button.active{background:var(--accent-soft);color:var(--accent-text)}
.stopped-banner{background:var(--danger-bg);border:1px solid var(--danger-border);color:var(--danger);border-radius:var(--r-lg);padding:12px 16px;margin-bottom:16px;font-size:14px;font-weight:600;line-height:1.45}
.stopped-banner[hidden]{display:none}
#toast{position:fixed;left:50%;bottom:104px;transform:translateX(-50%) translateY(80px);background:var(--text);color:var(--bg);padding:12px 18px;border-radius:var(--r-md);font-size:14px;font-weight:600;transition:.3s;z-index:99;max-width:92vw;text-align:center;opacity:0}
#toast.show{transform:translateX(-50%) translateY(0);opacity:1}
:focus-visible{outline:2px solid var(--accent-text);outline-offset:2px}
button,.btn,.fbtn,.fchip,.hist{transition:transform .15s cubic-bezier(.2,0,0,1),background-color .15s cubic-bezier(.2,0,0,1),filter .15s}button:active,.btn:active,.fbtn:active,.fchip:active{transform:scale(.98)}
button:disabled{opacity:.45;cursor:default}

/* Modern UI pass (skill-grounded): state layers, skeleton, empty states, search, sticky heads, adaptive */
html{scroll-padding-top:16px;scroll-padding-bottom:120px}
@media (hover:hover){.ghost:hover,.ibtn:hover,.fbtn:hover,.fchip:hover{background:var(--accent-soft)}.primary:hover,.teal:hover,.fab:hover{filter:brightness(1.07)}nav.bottom button:hover{color:var(--accent-text)}.top-act:hover{background:var(--accent-soft);color:var(--accent-text)}.hist:hover{background:var(--surface-2)}}
.pill .dot{width:8px;height:8px;border-radius:50%;background:var(--success);flex:none;animation:pulse 2.4s ease-in-out infinite}
.pill.off{background:var(--surface-2);color:var(--text-2)}.pill.off .dot{background:var(--text-label);animation:none}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}
.skel{display:flex;align-items:center;gap:12px;padding:9px 0;border-bottom:1px solid var(--border-row)}
.skel:last-child{border-bottom:0}
.skel-tile{width:44px;height:44px;border-radius:var(--r-md);flex:none}
.skel-lines{flex:1;min-width:0}
.skel-line{height:12px;border-radius:6px;margin:5px 0}
.skel-line.w60{width:60%}.skel-line.w40{width:40%}
.skel-tile,.skel-line{background:linear-gradient(100deg,var(--surface-2) 40%,var(--border) 50%,var(--surface-2) 60%);background-size:200% 100%;animation:shimmer 1.4s linear infinite}
@keyframes shimmer{to{background-position:-200% 0}}
.empty-state{text-align:center;padding:22px 14px}
.empty-state .eicon{width:52px;height:52px;border-radius:50%;background:var(--accent-soft);color:var(--accent-text);display:grid;place-items:center;margin:0 auto 10px}
.empty-state .eicon .icn{width:24px;height:24px}
.empty-state .etitle{font-weight:700;font-size:15px}
.empty-state .emsg{color:var(--text-2);font-size:13.5px;margin:4px auto 0;max-width:340px;line-height:1.45}
.empty-state .eaction{margin-top:14px}
.empty-state.err .eicon{background:var(--danger-bg);color:var(--danger)}
.search-wrap{position:relative;margin-bottom:12px}
.search-wrap .searchbar{margin-bottom:0;padding-right:56px}
.search-clear{position:absolute;right:4px;top:50%;transform:translateY(-50%);width:44px;height:44px;min-height:44px;padding:0;border-radius:50%;background:transparent;color:var(--text-2);display:none;place-items:center}
.search-clear.show{display:grid}
.search-clear:active{transform:translateY(-50%) scale(.94)}
.ghead{position:sticky;top:0;z-index:5;background:var(--bg);padding:10px 2px 8px;margin:0}
#toast{display:flex;align-items:center;gap:14px;justify-content:center}
#toast button{background:transparent;color:inherit;font-weight:800;text-decoration:underline;min-height:44px;padding:0 6px}
.uprow .acts{margin-left:auto;display:flex;gap:8px;align-items:center}
.uprow .acts button{min-height:44px;padding:0 14px;font-size:13px}
button.copied{background:var(--live-bg)!important;color:var(--live-text)!important}
.fchip.active::before{content:"✓ "}
@media (min-width:900px){
 .wrap{max-width:980px}
 #view-home.active{display:grid;grid-template-columns:1fr 1fr;gap:0 16px;align-items:start}
 #view-home .hero{grid-column:1/-1}
 #view-files,#view-clipboard,#view-settings{max-width:760px;margin:0 auto}
 body{padding-left:32px;padding-right:32px}
 nav.bottom button{font-size:12px}
}
@media (max-width:320px){.hero{flex-direction:column;align-items:flex-start}#qrBox svg{width:72px;height:72px}.ht .sub{display:none}header.top h1{font-size:17px}.chips{flex-direction:column}nav.bottom button{font-size:10px}.card{padding:12px}}
/* Transitions pass: sliding nav indicator, view/card/row entrances, theme crossfade */
body,.card,nav.bottom,.pill,.searchbar,textarea,.ficon,.storage-bar,.bar{transition:background-color .25s cubic-bezier(.2,0,0,1),color .25s cubic-bezier(.2,0,0,1),border-color .25s cubic-bezier(.2,0,0,1)}
.top-act,.ibtn,.fbtn,.fchip,.chip,.danger-btn{transition:transform .15s cubic-bezier(.2,0,0,1),background-color .25s cubic-bezier(.2,0,0,1),color .25s cubic-bezier(.2,0,0,1),border-color .25s cubic-bezier(.2,0,0,1)}
nav.bottom{--nav-i:0}
nav.bottom::before{content:"";position:absolute;top:6px;bottom:6px;left:6px;width:calc((100% - 12px)/4);border-radius:var(--r-lg);background:var(--accent-soft);transform:translateX(calc(var(--nav-i)*100%));transition:transform .28s cubic-bezier(.2,0,0,1),background-color .25s cubic-bezier(.2,0,0,1)}
nav.bottom.no-anim::before{transition:none}
nav.bottom button{position:relative;z-index:1;transition:color .2s cubic-bezier(.2,0,0,1),transform .15s cubic-bezier(.2,0,0,1)}
nav.bottom button.active{background:transparent}
nav.bottom button .ic{transition:transform .25s cubic-bezier(.2,0,0,1)}
nav.bottom button.active .ic{transform:translateY(-1px) scale(1.08)}
@keyframes viewIn{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
.view.active{animation:viewIn .26s cubic-bezier(.2,0,0,1)}
@keyframes cardIn{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
.view.first>*,.view.first .grid>*{animation:cardIn .32s cubic-bezier(.2,0,0,1) both}
.view.first>*:nth-child(2),.view.first .grid>*:nth-child(1){animation-delay:.04s}
.view.first>*:nth-child(3),.view.first .grid>*:nth-child(2){animation-delay:.08s}
.view.first>*:nth-child(4),.view.first .grid>*:nth-child(3){animation-delay:.12s}
.view.first>*:nth-child(5),.view.first .grid>*:nth-child(4){animation-delay:.16s}
.view.first>*:nth-child(6){animation-delay:.2s}
@keyframes rowIn{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.file,.devrow,.hist{animation:rowIn .24s cubic-bezier(.2,0,0,1) both}
.file:nth-child(2),.devrow:nth-child(2),.hist:nth-child(2){animation-delay:.03s}
.file:nth-child(3),.devrow:nth-child(3),.hist:nth-child(3){animation-delay:.06s}
.file:nth-child(4),.devrow:nth-child(4),.hist:nth-child(4){animation-delay:.09s}
.file:nth-child(5),.devrow:nth-child(5),.hist:nth-child(5){animation-delay:.12s}
.file:nth-child(6),.devrow:nth-child(6),.hist:nth-child(6){animation-delay:.15s}
.hist{transition:background-color .15s cubic-bezier(.2,0,0,1)}
@keyframes popIn{from{opacity:0;transform:scale(.8)}to{opacity:1;transform:scale(1)}}
.empty-state .eicon{animation:popIn .3s cubic-bezier(.2,0,0,1)}
.fab.show{animation:popIn .25s cubic-bezier(.2,0,0,1)}
.uprow{animation:cardIn .25s cubic-bezier(.2,0,0,1)}
.storage-bar i{transition:width .45s cubic-bezier(.2,0,0,1)}
.bar i{transition:width .25s cubic-bezier(.2,0,0,1)}
#toast{transition:transform .3s cubic-bezier(.2,0,0,1),opacity .3s cubic-bezier(.2,0,0,1)}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{transition:none!important;animation:none!important;scroll-behavior:auto!important}}
</style></head>
<body><div class="wrap">
<header class="top">
<div class="logo" aria-hidden="true"><svg viewBox="76 134 360 244" fill="none"><circle cx="198" cy="256" r="80" stroke="#2563EB" stroke-width="44"/><circle cx="314" cy="256" r="80" stroke="#059669" stroke-width="44"/><path d="M242.7 189.7A80 80 0 0 1 266.6 214.8" stroke="#FFFFFF" stroke-width="62" stroke-linecap="round"/><path d="M242.7 189.7A80 80 0 0 1 266.6 214.8" stroke="#2563EB" stroke-width="44" stroke-linecap="round"/></svg></div><div class="ht"><h1>LocalShare Hub</h1><span class="sub">Phone &harr; PC</span></div>
<span class="pill" id="livePill"><span class="dot" aria-hidden="true"></span><span id="liveText">Live</span></span>
<button class="top-act" id="topTheme" onclick="cycleTheme()" aria-label="Theme: Auto. Tap to change" title="Theme: Auto"><span id="topThemeIcon"></span></button>
<button class="top-act" id="topPower" onclick="toggleServer()" aria-label="Stop server" title="Stop server"><span id="topPowerIcon"></span></button>
</header>
<div class="stopped-banner" id="stoppedBanner" role="alert" hidden>Server stopped. Start it from the LocalShare Hub app on your phone, then reload this page.</div>

<main id="view-home" class="view active">
<section class="card hero">
<div class="hero-main">
<div class="hero-label">This Device</div>
<div class="hero-addr" id="heroAddr">—</div>
<div class="hero-name" id="serverName">This Server</div><div class="addr-btns"><button class="ghost" onclick="copyAddr(this)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg> Copy address</button></div>
</div>
<div id="qrBox"></div>
</section>

<section class="card devices-card">
<h2>Devices <span class="right-note" id="devCount"></span></h2>
<div id="devList" aria-busy="true" aria-label="Loading devices"><div aria-hidden="true"><div class="skel"><div class="skel-tile"></div><div class="skel-lines"><div class="skel-line w60"></div><div class="skel-line w40"></div></div></div><div class="skel"><div class="skel-tile"></div><div class="skel-lines"><div class="skel-line w60"></div><div class="skel-line w40"></div></div></div></div></div>
</section>

<div class="grid">
<section class="card" id="files">
<h2>File Transfer</h2>
<div class="drop" id="drop"><div class="cloud"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M4 14.9A7 7 0 1 1 15.7 8h1.8a4.5 4.5 0 0 1 2.5 8.2"/><path d="M12 12v9"/><path d="m16 16-4-4-4 4"/></svg></div><button class="primary" type="button"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/></svg> Send files</button><input type="file" id="fileInput" multiple hidden></div>
<div id="upList"></div>
</section>

<section class="card" id="clipboard">
<h2>Clipboard</h2>
<textarea id="clip" placeholder="Type or paste text here..." aria-label="Shared clipboard text"></textarea>
<div class="btnrow">
<button class="ghost grow" onclick="copyClipFrom('clip',this)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg> Copy</button>
<button class="primary grow" onclick="saveClipFrom('clip',this)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/></svg> Send</button>
<button class="ghost" onclick="pasteClipTo('clip')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="8" height="4" x="8" y="2" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/></svg> Paste</button>

</div>
</section>
</div>

<section class="card" id="recent">
<h2>Recent</h2>
<div id="fileList" aria-busy="true" aria-label="Loading recent files"><div aria-hidden="true"><div class="skel"><div class="skel-tile"></div><div class="skel-lines"><div class="skel-line w60"></div><div class="skel-line w40"></div></div></div><div class="skel"><div class="skel-tile"></div><div class="skel-lines"><div class="skel-line w60"></div><div class="skel-line w40"></div></div></div><div class="skel"><div class="skel-tile"></div><div class="skel-lines"><div class="skel-line w60"></div><div class="skel-line w40"></div></div></div></div></div>
</section>

</main>


<main id="view-files" class="view">
<h1 class="page-h">Files</h1>
<div class="search-wrap"><input class="searchbar" id="searchBox" type="search" placeholder="Search files  ( / )" aria-label="Search files" autocomplete="off" oninput="renderFilesView();updateSearchClear()"><button class="search-clear" id="searchClear" aria-label="Clear search" onclick="clearSearch()"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" class="icn"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg></button></div>
<section class="card storage-card">
<h2>Storage <span class="right-note" id="storageCount"></span></h2>
<div class="storage-bar"><i id="storageBar" style="width:0%"></i></div>
<div class="small-note" id="storageText">—</div>
</section>
<div class="fchips" id="filterChips">
<button class="fchip active" aria-pressed="true" data-filter="all" onclick="setFilter('all')">All</button>
<button class="fchip" aria-pressed="false" data-filter="images" onclick="setFilter('images')">Images</button>
<button class="fchip" aria-pressed="false" data-filter="videos" onclick="setFilter('videos')">Videos</button>
<button class="fchip" aria-pressed="false" data-filter="docs" onclick="setFilter('docs')">Docs</button>
<button class="fchip" aria-pressed="false" data-filter="audio" onclick="setFilter('audio')">Audio</button>
<button class="fchip" aria-pressed="false" data-filter="archives" onclick="setFilter('archives')">Archives</button>
</div>
<div id="groupList" aria-busy="true" aria-label="Loading files"><div aria-hidden="true"><div class="skel"><div class="skel-tile"></div><div class="skel-lines"><div class="skel-line w60"></div><div class="skel-line w40"></div></div></div><div class="skel"><div class="skel-tile"></div><div class="skel-lines"><div class="skel-line w60"></div><div class="skel-line w40"></div></div></div><div class="skel"><div class="skel-tile"></div><div class="skel-lines"><div class="skel-line w60"></div><div class="skel-line w40"></div></div></div></div></div>
</main>
<button class="fab" id="fabUpload" aria-label="Upload files" onclick="document.getElementById('fileInput').click()">+</button>

<main id="view-clipboard" class="view">
<h1 class="page-h">Clipboard</h1>
<section class="card" style="margin-bottom:20px">
<div class="clipmeta"><span class="synced" id="syncNote2">✓ Synced</span><span class="right-note" id="charCount2">0 chars</span></div>
<textarea id="clip2" placeholder="Type or paste text here..." aria-label="Shared clipboard text"></textarea>
<div class="btnrow">
<button class="ghost grow" onclick="copyClipFrom('clip2',this)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg> Copy</button>
<button class="primary grow" onclick="saveClipFrom('clip2',this)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/></svg> Send</button>
<button class="ghost" onclick="pasteClipTo('clip2')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="8" height="4" x="8" y="2" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/></svg> Paste</button>
<div class="icon-btns"><button class="ibtn" title="Refresh" aria-label="Refresh clipboard" onclick="loadClip(true)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/></svg></button><button class="ibtn" title="Clear" aria-label="Clear clipboard" onclick="clearClipFrom('clip2')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6"/><path d="M14 11v6"/></svg></button></div>
</div>
</section>
<section class="card">
<h2>History <span class="right-note" id="histCount"></span></h2>
<div id="histList" aria-busy="true" aria-label="Loading clipboard history"><div aria-hidden="true"><div class="skel"><div class="skel-tile"></div><div class="skel-lines"><div class="skel-line w60"></div><div class="skel-line w40"></div></div></div><div class="skel"><div class="skel-tile"></div><div class="skel-lines"><div class="skel-line w60"></div><div class="skel-line w40"></div></div></div></div></div>
<button class="danger-btn" onclick="clearHistory()">Clear History</button>
</section>
</main>

<main id="view-settings" class="view">
<h1 class="page-h">Settings</h1>
<div class="set-group">Server</div>
<section class="card">
<div class="srow"><span class="k">Address</span><span class="v mono" id="setAddr">—</span></div>
<div class="btnrow"><button class="ghost grow" onclick="serverAction('restart')">Restart</button></div>
</section>
<div class="set-group">Danger Zone</div>
<button class="danger-btn" onclick="clearAllFiles()">Clear All Files</button>
<div class="set-group">About</div>
<section class="card">
<div class="srow"><span class="k">Version</span><span class="v" id="aboutVer">v1.9</span></div>
<div class="small-note" style="margin-top:10px">Local network only — no internet used.</div>
</section>
</main>
</div>

<nav class="bottom">
<button class="navbtn active" aria-current="page" data-view="home" onclick="showView('home')"><span class="ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 22V12h6v10"/></svg></span>Home</button>
<button class="navbtn" data-view="files" onclick="showView('files')"><span class="ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/></svg></span>Files</button>
<button class="navbtn" data-view="clipboard" onclick="showView('clipboard')"><span class="ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="8" height="4" x="8" y="2" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/></svg></span>Clipboard</button>
<button class="navbtn" data-view="settings" onclick="showView('settings')"><span class="ic"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M21 4h-7"/><path d="M10 4H3"/><path d="M21 12h-9"/><path d="M8 12H3"/><path d="M21 20h-5"/><path d="M12 20H3"/><path d="M14 2v4"/><path d="M8 10v4"/><path d="M16 18v4"/></svg></span>Settings</button>
</nav>
<div id="toast" role="status" aria-live="polite"></div>

<script>var qrcode=function(){function i(t,r){function a(t,r){g=function(t){for(var r=new Array(t),e=0;e<t;e+=1){r[e]=new Array(t);for(var n=0;n<t;n+=1)r[e][n]=null}return r}(l=4*u+17),e(0,0),e(l-7,0),e(0,l-7),i(),o(),v(t,r),7<=u&&h(t),null==n&&(n=w(u,f,c)),d(n,r)}var u=t,f=y[r],g=null,l=0,n=null,c=[],s={},e=function(t,r){for(var e=-1;e<=7;e+=1)if(!(t+e<=-1||l<=t+e))for(var n=-1;n<=7;n+=1)r+n<=-1||l<=r+n||(g[t+e][r+n]=0<=e&&e<=6&&(0==n||6==n)||0<=n&&n<=6&&(0==e||6==e)||2<=e&&e<=4&&2<=n&&n<=4)},o=function(){for(var t=8;t<l-8;t+=1)null==g[t][6]&&(g[t][6]=t%2==0);for(var r=8;r<l-8;r+=1)null==g[6][r]&&(g[6][r]=r%2==0)},i=function(){for(var t=B.getPatternPosition(u),r=0;r<t.length;r+=1)for(var e=0;e<t.length;e+=1){var n=t[r],o=t[e];if(null==g[n][o])for(var i=-2;i<=2;i+=1)for(var a=-2;a<=2;a+=1)g[n+i][o+a]=-2==i||2==i||-2==a||2==a||0==i&&0==a}},h=function(t){for(var r=B.getBCHTypeNumber(u),e=0;e<18;e+=1){var n=!t&&1==(r>>e&1);g[Math.floor(e/3)][e%3+l-8-3]=n}for(e=0;e<18;e+=1){n=!t&&1==(r>>e&1);g[e%3+l-8-3][Math.floor(e/3)]=n}},v=function(t,r){for(var e=f<<3|r,n=B.getBCHTypeInfo(e),o=0;o<15;o+=1){var i=!t&&1==(n>>o&1);o<6?g[o][8]=i:o<8?g[o+1][8]=i:g[l-15+o][8]=i}for(o=0;o<15;o+=1){i=!t&&1==(n>>o&1);o<8?g[8][l-o-1]=i:o<9?g[8][15-o-1+1]=i:g[8][15-o-1]=i}g[l-8][8]=!t},d=function(t,r){for(var e=-1,n=l-1,o=7,i=0,a=B.getMaskFunction(r),u=l-1;0<u;u-=2)for(6==u&&(u-=1);;){for(var f=0;f<2;f+=1)if(null==g[n][u-f]){var c=!1;i<t.length&&(c=1==(t[i]>>>o&1)),a(n,u-f)&&(c=!c),g[n][u-f]=c,-1==(o-=1)&&(i+=1,o=7)}if((n+=e)<0||l<=n){n-=e,e=-e;break}}},w=function(t,r,e){for(var n=b.getRSBlocks(t,r),o=M(),i=0;i<e.length;i+=1){var a=e[i];o.put(a.getMode(),4),o.put(a.getLength(),B.getLengthInBits(a.getMode(),t)),a.write(o)}var u=0;for(i=0;i<n.length;i+=1)u+=n[i].dataCount;if(o.getLengthInBits()>8*u)throw"code length overflow. ("+o.getLengthInBits()+">"+8*u+")";for(o.getLengthInBits()+4<=8*u&&o.put(0,4);o.getLengthInBits()%8!=0;)o.putBit(!1);for(;!(o.getLengthInBits()>=8*u||(o.put(236,8),o.getLengthInBits()>=8*u));)o.put(17,8);return function(t,r){for(var e=0,n=0,o=0,i=new Array(r.length),a=new Array(r.length),u=0;u<r.length;u+=1){var f=r[u].dataCount,c=r[u].totalCount-f;n=Math.max(n,f),o=Math.max(o,c),i[u]=new Array(f);for(var g=0;g<i[u].length;g+=1)i[u][g]=255&t.getBuffer()[g+e];e+=f;var l=B.getErrorCorrectPolynomial(c),h=C(i[u],l.getLength()-1).mod(l);a[u]=new Array(l.getLength()-1);for(g=0;g<a[u].length;g+=1){var s=g+h.getLength()-a[u].length;a[u][g]=0<=s?h.getAt(s):0}}var v=0;for(g=0;g<r.length;g+=1)v+=r[g].totalCount;var d=new Array(v),w=0;for(g=0;g<n;g+=1)for(u=0;u<r.length;u+=1)g<i[u].length&&(d[w]=i[u][g],w+=1);for(g=0;g<o;g+=1)for(u=0;u<r.length;u+=1)g<a[u].length&&(d[w]=a[u][g],w+=1);return d}(o,n)};s.addData=function(t,r){var e=null;switch(r=r||"Byte"){case"Numeric":e=x(t);break;case"Alphanumeric":e=m(t);break;case"Byte":e=L(t);break;case"Kanji":e=D(t);break;default:throw"mode:"+r}c.push(e),n=null},s.isDark=function(t,r){if(t<0||l<=t||r<0||l<=r)throw t+","+r;return g[t][r]},s.getModuleCount=function(){return l},s.make=function(){if(u<1){for(var t=1;t<40;t++){for(var r=b.getRSBlocks(t,f),e=M(),n=0;n<c.length;n++){var o=c[n];e.put(o.getMode(),4),e.put(o.getLength(),B.getLengthInBits(o.getMode(),t)),o.write(e)}var i=0;for(n=0;n<r.length;n++)i+=r[n].dataCount;if(e.getLengthInBits()<=8*i)break}u=t}a(!1,function(){for(var t=0,r=0,e=0;e<8;e+=1){a(!0,e);var n=B.getLostPoint(s);(0==e||n<t)&&(t=n,r=e)}return r}())},s.createTableTag=function(t,r){t=t||2;var e="";e+='<table style="',e+=" border-width: 0px; border-style: none;",e+=" border-collapse: collapse;",e+=" padding: 0px; margin: "+(r=void 0===r?4*t:r)+"px;",e+='">',e+="<tbody>";for(var n=0;n<s.getModuleCount();n+=1){e+="<tr>";for(var o=0;o<s.getModuleCount();o+=1)e+='<td style="',e+=" border-width: 0px; border-style: none;",e+=" border-collapse: collapse;",e+=" padding: 0px; margin: 0px;",e+=" width: "+t+"px;",e+=" height: "+t+"px;",e+=" background-color: ",e+=s.isDark(n,o)?"#000000":"#ffffff",e+=";",e+='"/>';e+="</tr>"}return e+="</tbody>",e+="</table>"},s.createSvgTag=function(t,r,e,n){var o={};"object"==typeof t&&(t=(o=t).cellSize,r=o.margin,e=o.alt,n=o.title),t=t||2,r=void 0===r?4*t:r,(e="string"==typeof e?{text:e}:e||{}).text=e.text||null,e.id=e.text?e.id||"qrcode-description":null,(n="string"==typeof n?{text:n}:n||{}).text=n.text||null,n.id=n.text?n.id||"qrcode-title":null;var i,a,u,f,c=s.getModuleCount()*t+2*r,g="";for(f="l"+t+",0 0,"+t+" -"+t+",0 0,-"+t+"z ",g+='<svg version="1.1" xmlns="http://www.w3.org/2000/svg"',g+=o.scalable?"":' width="'+c+'px" height="'+c+'px"',g+=' viewBox="0 0 '+c+" "+c+'" ',g+=' preserveAspectRatio="xMinYMin meet"',g+=n.text||e.text?' role="img" aria-labelledby="'+p([n.id,e.id].join(" ").trim())+'"':"",g+=">",g+=n.text?'<title id="'+p(n.id)+'">'+p(n.text)+"</title>":"",g+=e.text?'<description id="'+p(e.id)+'">'+p(e.text)+"</description>":"",g+='<rect width="100%" height="100%" fill="white" cx="0" cy="0"/>',g+='<path d="',a=0;a<s.getModuleCount();a+=1)for(u=a*t+r,i=0;i<s.getModuleCount();i+=1)s.isDark(a,i)&&(g+="M"+(i*t+r)+","+u+f);return g+='" stroke="transparent" fill="black"/>',g+="</svg>"},s.createDataURL=function(o,t){o=o||2,t=void 0===t?4*o:t;var r=s.getModuleCount()*o+2*t,i=t,a=r-t;return I(r,r,function(t,r){if(i<=t&&t<a&&i<=r&&r<a){var e=Math.floor((t-i)/o),n=Math.floor((r-i)/o);return s.isDark(n,e)?0:1}return 1})},s.createImgTag=function(t,r,e){t=t||2,r=void 0===r?4*t:r;var n=s.getModuleCount()*t+2*r,o="";return o+="<img",o+=' src="',o+=s.createDataURL(t,r),o+='"',o+=' width="',o+=n,o+='"',o+=' height="',o+=n,o+='"',e&&(o+=' alt="',o+=p(e),o+='"'),o+="/>"};var p=function(t){for(var r="",e=0;e<t.length;e+=1){var n=t.charAt(e);switch(n){case"<":r+="&lt;";break;case">":r+="&gt;";break;case"&":r+="&amp;";break;case'"':r+="&quot;";break;default:r+=n}}return r};return s.createASCII=function(t,r){if((t=t||1)<2)return function(t){t=void 0===t?2:t;var r,e,n,o,i,a=1*s.getModuleCount()+2*t,u=t,f=a-t,c={"██":"█","█ ":"▀"," █":"▄","  ":" "},g={"██":"▀","█ ":"▀"," █":" ","  ":" "},l="";for(r=0;r<a;r+=2){for(n=Math.floor((r-u)/1),o=Math.floor((r+1-u)/1),e=0;e<a;e+=1)i="█",u<=e&&e<f&&u<=r&&r<f&&s.isDark(n,Math.floor((e-u)/1))&&(i=" "),u<=e&&e<f&&u<=r+1&&r+1<f&&s.isDark(o,Math.floor((e-u)/1))?i+=" ":i+="█",l+=t<1&&f<=r+1?g[i]:c[i];l+="\n"}return a%2&&0<t?l.substring(0,l.length-a-1)+Array(1+a).join("▀"):l.substring(0,l.length-1)}(r);t-=1,r=void 0===r?2*t:r;var e,n,o,i,a=s.getModuleCount()*t+2*r,u=r,f=a-r,c=Array(t+1).join("██"),g=Array(t+1).join("  "),l="",h="";for(e=0;e<a;e+=1){for(o=Math.floor((e-u)/t),h="",n=0;n<a;n+=1)i=1,u<=n&&n<f&&u<=e&&e<f&&s.isDark(o,Math.floor((n-u)/t))&&(i=0),h+=i?c:g;for(o=0;o<t;o+=1)l+=h+"\n"}return l.substring(0,l.length-1)},s.renderTo2dContext=function(t,r){r=r||2;for(var e=s.getModuleCount(),n=0;n<e;n++)for(var o=0;o<e;o++)t.fillStyle=s.isDark(n,o)?"black":"white",t.fillRect(n*r,o*r,r,r)},s}i.stringToBytes=(i.stringToBytesFuncs={default:function(t){for(var r=[],e=0;e<t.length;e+=1){var n=t.charCodeAt(e);r.push(255&n)}return r}}).default,i.createStringToBytes=function(u,f){var i=function(){function t(){var t=r.read();if(-1==t)throw"eof";return t}for(var r=S(u),e=0,n={};;){var o=r.read();if(-1==o)break;var i=t(),a=t()<<8|t();n[String.fromCharCode(o<<8|i)]=a,e+=1}if(e!=f)throw e+" != "+f;return n}(),a="?".charCodeAt(0);return function(t){for(var r=[],e=0;e<t.length;e+=1){var n=t.charCodeAt(e);if(n<128)r.push(n);else{var o=i[t.charAt(e)];"number"==typeof o?(255&o)==o?r.push(o):(r.push(o>>>8),r.push(255&o)):r.push(a)}}return r}};var r,t,a=1,u=2,o=4,f=8,y={L:1,M:0,Q:3,H:2},e=0,n=1,c=2,g=3,l=4,h=5,s=6,v=7,B=(r=[[],[6,18],[6,22],[6,26],[6,30],[6,34],[6,22,38],[6,24,42],[6,26,46],[6,28,50],[6,30,54],[6,32,58],[6,34,62],[6,26,46,66],[6,26,48,70],[6,26,50,74],[6,30,54,78],[6,30,56,82],[6,30,58,86],[6,34,62,90],[6,28,50,72,94],[6,26,50,74,98],[6,30,54,78,102],[6,28,54,80,106],[6,32,58,84,110],[6,30,58,86,114],[6,34,62,90,118],[6,26,50,74,98,122],[6,30,54,78,102,126],[6,26,52,78,104,130],[6,30,56,82,108,134],[6,34,60,86,112,138],[6,30,58,86,114,142],[6,34,62,90,118,146],[6,30,54,78,102,126,150],[6,24,50,76,102,128,154],[6,28,54,80,106,132,158],[6,32,58,84,110,136,162],[6,26,54,82,110,138,166],[6,30,58,86,114,142,170]],(t={}).getBCHTypeInfo=function(t){for(var r=t<<10;0<=d(r)-d(1335);)r^=1335<<d(r)-d(1335);return 21522^(t<<10|r)},t.getBCHTypeNumber=function(t){for(var r=t<<12;0<=d(r)-d(7973);)r^=7973<<d(r)-d(7973);return t<<12|r},t.getPatternPosition=function(t){return r[t-1]},t.getMaskFunction=function(t){switch(t){case e:return function(t,r){return(t+r)%2==0};case n:return function(t,r){return t%2==0};case c:return function(t,r){return r%3==0};case g:return function(t,r){return(t+r)%3==0};case l:return function(t,r){return(Math.floor(t/2)+Math.floor(r/3))%2==0};case h:return function(t,r){return t*r%2+t*r%3==0};case s:return function(t,r){return(t*r%2+t*r%3)%2==0};case v:return function(t,r){return(t*r%3+(t+r)%2)%2==0};default:throw"bad maskPattern:"+t}},t.getErrorCorrectPolynomial=function(t){for(var r=C([1],0),e=0;e<t;e+=1)r=r.multiply(C([1,w.gexp(e)],0));return r},t.getLengthInBits=function(t,r){if(1<=r&&r<10)switch(t){case a:return 10;case u:return 9;case o:case f:return 8;default:throw"mode:"+t}else if(r<27)switch(t){case a:return 12;case u:return 11;case o:return 16;case f:return 10;default:throw"mode:"+t}else{if(!(r<41))throw"type:"+r;switch(t){case a:return 14;case u:return 13;case o:return 16;case f:return 12;default:throw"mode:"+t}}},t.getLostPoint=function(t){for(var r=t.getModuleCount(),e=0,n=0;n<r;n+=1)for(var o=0;o<r;o+=1){for(var i=0,a=t.isDark(n,o),u=-1;u<=1;u+=1)if(!(n+u<0||r<=n+u))for(var f=-1;f<=1;f+=1)o+f<0||r<=o+f||0==u&&0==f||a==t.isDark(n+u,o+f)&&(i+=1);5<i&&(e+=3+i-5)}for(n=0;n<r-1;n+=1)for(o=0;o<r-1;o+=1){var c=0;t.isDark(n,o)&&(c+=1),t.isDark(n+1,o)&&(c+=1),t.isDark(n,o+1)&&(c+=1),t.isDark(n+1,o+1)&&(c+=1),0!=c&&4!=c||(e+=3)}for(n=0;n<r;n+=1)for(o=0;o<r-6;o+=1)t.isDark(n,o)&&!t.isDark(n,o+1)&&t.isDark(n,o+2)&&t.isDark(n,o+3)&&t.isDark(n,o+4)&&!t.isDark(n,o+5)&&t.isDark(n,o+6)&&(e+=40);for(o=0;o<r;o+=1)for(n=0;n<r-6;n+=1)t.isDark(n,o)&&!t.isDark(n+1,o)&&t.isDark(n+2,o)&&t.isDark(n+3,o)&&t.isDark(n+4,o)&&!t.isDark(n+5,o)&&t.isDark(n+6,o)&&(e+=40);var g=0;for(o=0;o<r;o+=1)for(n=0;n<r;n+=1)t.isDark(n,o)&&(g+=1);return e+=Math.abs(100*g/r/r-50)/5*10},t);function d(t){for(var r=0;0!=t;)r+=1,t>>>=1;return r}var w=function(){for(var r=new Array(256),e=new Array(256),t=0;t<8;t+=1)r[t]=1<<t;for(t=8;t<256;t+=1)r[t]=r[t-4]^r[t-5]^r[t-6]^r[t-8];for(t=0;t<255;t+=1)e[r[t]]=t;var n={glog:function(t){if(t<1)throw"glog("+t+")";return e[t]},gexp:function(t){for(;t<0;)t+=255;for(;256<=t;)t-=255;return r[t]}};return n}();function C(n,o){if(void 0===n.length)throw n.length+"/"+o;var r=function(){for(var t=0;t<n.length&&0==n[t];)t+=1;for(var r=new Array(n.length-t+o),e=0;e<n.length-t;e+=1)r[e]=n[e+t];return r}(),i={getAt:function(t){return r[t]},getLength:function(){return r.length},multiply:function(t){for(var r=new Array(i.getLength()+t.getLength()-1),e=0;e<i.getLength();e+=1)for(var n=0;n<t.getLength();n+=1)r[e+n]^=w.gexp(w.glog(i.getAt(e))+w.glog(t.getAt(n)));return C(r,0)},mod:function(t){if(i.getLength()-t.getLength()<0)return i;for(var r=w.glog(i.getAt(0))-w.glog(t.getAt(0)),e=new Array(i.getLength()),n=0;n<i.getLength();n+=1)e[n]=i.getAt(n);for(n=0;n<t.getLength();n+=1)e[n]^=w.gexp(w.glog(t.getAt(n))+r);return C(e,0).mod(t)}};return i}function p(){var e=[],o={writeByte:function(t){e.push(255&t)},writeShort:function(t){o.writeByte(t),o.writeByte(t>>>8)},writeBytes:function(t,r,e){r=r||0,e=e||t.length;for(var n=0;n<e;n+=1)o.writeByte(t[n+r])},writeString:function(t){for(var r=0;r<t.length;r+=1)o.writeByte(t.charCodeAt(r))},toByteArray:function(){return e},toString:function(){var t="";t+="[";for(var r=0;r<e.length;r+=1)0<r&&(t+=","),t+=e[r];return t+="]"}};return o}var k,A,b=(k=[[1,26,19],[1,26,16],[1,26,13],[1,26,9],[1,44,34],[1,44,28],[1,44,22],[1,44,16],[1,70,55],[1,70,44],[2,35,17],[2,35,13],[1,100,80],[2,50,32],[2,50,24],[4,25,9],[1,134,108],[2,67,43],[2,33,15,2,34,16],[2,33,11,2,34,12],[2,86,68],[4,43,27],[4,43,19],[4,43,15],[2,98,78],[4,49,31],[2,32,14,4,33,15],[4,39,13,1,40,14],[2,121,97],[2,60,38,2,61,39],[4,40,18,2,41,19],[4,40,14,2,41,15],[2,146,116],[3,58,36,2,59,37],[4,36,16,4,37,17],[4,36,12,4,37,13],[2,86,68,2,87,69],[4,69,43,1,70,44],[6,43,19,2,44,20],[6,43,15,2,44,16],[4,101,81],[1,80,50,4,81,51],[4,50,22,4,51,23],[3,36,12,8,37,13],[2,116,92,2,117,93],[6,58,36,2,59,37],[4,46,20,6,47,21],[7,42,14,4,43,15],[4,133,107],[8,59,37,1,60,38],[8,44,20,4,45,21],[12,33,11,4,34,12],[3,145,115,1,146,116],[4,64,40,5,65,41],[11,36,16,5,37,17],[11,36,12,5,37,13],[5,109,87,1,110,88],[5,65,41,5,66,42],[5,54,24,7,55,25],[11,36,12,7,37,13],[5,122,98,1,123,99],[7,73,45,3,74,46],[15,43,19,2,44,20],[3,45,15,13,46,16],[1,135,107,5,136,108],[10,74,46,1,75,47],[1,50,22,15,51,23],[2,42,14,17,43,15],[5,150,120,1,151,121],[9,69,43,4,70,44],[17,50,22,1,51,23],[2,42,14,19,43,15],[3,141,113,4,142,114],[3,70,44,11,71,45],[17,47,21,4,48,22],[9,39,13,16,40,14],[3,135,107,5,136,108],[3,67,41,13,68,42],[15,54,24,5,55,25],[15,43,15,10,44,16],[4,144,116,4,145,117],[17,68,42],[17,50,22,6,51,23],[19,46,16,6,47,17],[2,139,111,7,140,112],[17,74,46],[7,54,24,16,55,25],[34,37,13],[4,151,121,5,152,122],[4,75,47,14,76,48],[11,54,24,14,55,25],[16,45,15,14,46,16],[6,147,117,4,148,118],[6,73,45,14,74,46],[11,54,24,16,55,25],[30,46,16,2,47,17],[8,132,106,4,133,107],[8,75,47,13,76,48],[7,54,24,22,55,25],[22,45,15,13,46,16],[10,142,114,2,143,115],[19,74,46,4,75,47],[28,50,22,6,51,23],[33,46,16,4,47,17],[8,152,122,4,153,123],[22,73,45,3,74,46],[8,53,23,26,54,24],[12,45,15,28,46,16],[3,147,117,10,148,118],[3,73,45,23,74,46],[4,54,24,31,55,25],[11,45,15,31,46,16],[7,146,116,7,147,117],[21,73,45,7,74,46],[1,53,23,37,54,24],[19,45,15,26,46,16],[5,145,115,10,146,116],[19,75,47,10,76,48],[15,54,24,25,55,25],[23,45,15,25,46,16],[13,145,115,3,146,116],[2,74,46,29,75,47],[42,54,24,1,55,25],[23,45,15,28,46,16],[17,145,115],[10,74,46,23,75,47],[10,54,24,35,55,25],[19,45,15,35,46,16],[17,145,115,1,146,116],[14,74,46,21,75,47],[29,54,24,19,55,25],[11,45,15,46,46,16],[13,145,115,6,146,116],[14,74,46,23,75,47],[44,54,24,7,55,25],[59,46,16,1,47,17],[12,151,121,7,152,122],[12,75,47,26,76,48],[39,54,24,14,55,25],[22,45,15,41,46,16],[6,151,121,14,152,122],[6,75,47,34,76,48],[46,54,24,10,55,25],[2,45,15,64,46,16],[17,152,122,4,153,123],[29,74,46,14,75,47],[49,54,24,10,55,25],[24,45,15,46,46,16],[4,152,122,18,153,123],[13,74,46,32,75,47],[48,54,24,14,55,25],[42,45,15,32,46,16],[20,147,117,4,148,118],[40,75,47,7,76,48],[43,54,24,22,55,25],[10,45,15,67,46,16],[19,148,118,6,149,119],[18,75,47,31,76,48],[34,54,24,34,55,25],[20,45,15,61,46,16]],(A={}).getRSBlocks=function(t,r){var e=function(t,r){switch(r){case y.L:return k[4*(t-1)+0];case y.M:return k[4*(t-1)+1];case y.Q:return k[4*(t-1)+2];case y.H:return k[4*(t-1)+3];default:return}}(t,r);if(void 0===e)throw"bad rs block @ typeNumber:"+t+"/errorCorrectionLevel:"+r;for(var n,o,i=e.length/3,a=[],u=0;u<i;u+=1)for(var f=e[3*u+0],c=e[3*u+1],g=e[3*u+2],l=0;l<f;l+=1)a.push((n=g,o=void 0,(o={}).totalCount=c,o.dataCount=n,o));return a},A),M=function(){var e=[],n=0,o={getBuffer:function(){return e},getAt:function(t){var r=Math.floor(t/8);return 1==(e[r]>>>7-t%8&1)},put:function(t,r){for(var e=0;e<r;e+=1)o.putBit(1==(t>>>r-e-1&1))},getLengthInBits:function(){return n},putBit:function(t){var r=Math.floor(n/8);e.length<=r&&e.push(0),t&&(e[r]|=128>>>n%8),n+=1}};return o},x=function(t){var r=a,n=t,e={getMode:function(){return r},getLength:function(t){return n.length},write:function(t){for(var r=n,e=0;e+2<r.length;)t.put(o(r.substring(e,e+3)),10),e+=3;e<r.length&&(r.length-e==1?t.put(o(r.substring(e,e+1)),4):r.length-e==2&&t.put(o(r.substring(e,e+2)),7))}},o=function(t){for(var r=0,e=0;e<t.length;e+=1)r=10*r+i(t.charAt(e));return r},i=function(t){if("0"<=t&&t<="9")return t.charCodeAt(0)-"0".charCodeAt(0);throw"illegal char :"+t};return e},m=function(t){var r=u,n=t,e={getMode:function(){return r},getLength:function(t){return n.length},write:function(t){for(var r=n,e=0;e+1<r.length;)t.put(45*o(r.charAt(e))+o(r.charAt(e+1)),11),e+=2;e<r.length&&t.put(o(r.charAt(e)),6)}},o=function(t){if("0"<=t&&t<="9")return t.charCodeAt(0)-"0".charCodeAt(0);if("A"<=t&&t<="Z")return t.charCodeAt(0)-"A".charCodeAt(0)+10;switch(t){case" ":return 36;case"$":return 37;case"%":return 38;case"*":return 39;case"+":return 40;case"-":return 41;case".":return 42;case"/":return 43;case":":return 44;default:throw"illegal char :"+t}};return e},L=function(t){var r=o,e=i.stringToBytes(t),n={getMode:function(){return r},getLength:function(t){return e.length},write:function(t){for(var r=0;r<e.length;r+=1)t.put(e[r],8)}};return n},D=function(t){var r=f,e=i.stringToBytesFuncs.SJIS;if(!e)throw"sjis not supported.";!function(){var t=e("友");if(2!=t.length||38726!=(t[0]<<8|t[1]))throw"sjis not supported."}();var o=e(t),n={getMode:function(){return r},getLength:function(t){return~~(o.length/2)},write:function(t){for(var r=o,e=0;e+1<r.length;){var n=(255&r[e])<<8|255&r[e+1];if(33088<=n&&n<=40956)n-=33088;else{if(!(57408<=n&&n<=60351))throw"illegal char at "+(e+1)+"/"+n;n-=49472}n=192*(n>>>8&255)+(255&n),t.put(n,13),e+=2}if(e<r.length)throw"illegal char at "+(e+1)}};return n},S=function(t){var e=t,n=0,o=0,i=0,r={read:function(){for(;i<8;){if(n>=e.length){if(0==i)return-1;throw"unexpected end of file./"+i}var t=e.charAt(n);if(n+=1,"="==t)return i=0,-1;t.match(/^\s$/)||(o=o<<6|a(t.charCodeAt(0)),i+=6)}var r=o>>>i-8&255;return i-=8,r}},a=function(t){if(65<=t&&t<=90)return t-65;if(97<=t&&t<=122)return t-97+26;if(48<=t&&t<=57)return t-48+52;if(43==t)return 62;if(47==t)return 63;throw"c:"+t};return r},I=function(t,r,e){for(var n=function(t,r){var n=t,o=r,l=new Array(t*r),e={setPixel:function(t,r,e){l[r*n+t]=e},write:function(t){t.writeString("GIF87a"),t.writeShort(n),t.writeShort(o),t.writeByte(128),t.writeByte(0),t.writeByte(0),t.writeByte(0),t.writeByte(0),t.writeByte(0),t.writeByte(255),t.writeByte(255),t.writeByte(255),t.writeString(","),t.writeShort(0),t.writeShort(0),t.writeShort(n),t.writeShort(o),t.writeByte(0);var r=i(2);t.writeByte(2);for(var e=0;255<r.length-e;)t.writeByte(255),t.writeBytes(r,e,255),e+=255;t.writeByte(r.length-e),t.writeBytes(r,e,r.length-e),t.writeByte(0),t.writeString(";")}},i=function(t){for(var r=1<<t,e=1+(1<<t),n=t+1,o=h(),i=0;i<r;i+=1)o.add(String.fromCharCode(i));o.add(String.fromCharCode(r)),o.add(String.fromCharCode(e));var a=p(),u=function(t){var e=t,n=0,o=0,r={write:function(t,r){if(t>>>r!=0)throw"length over";for(;8<=n+r;)e.writeByte(255&(t<<n|o)),r-=8-n,t>>>=8-n,n=o=0;o|=t<<n,n+=r},flush:function(){0<n&&e.writeByte(o)}};return r}(a);u.write(r,n);var f=0,c=String.fromCharCode(l[f]);for(f+=1;f<l.length;){var g=String.fromCharCode(l[f]);f+=1,o.contains(c+g)?c+=g:(u.write(o.indexOf(c),n),o.size()<4095&&(o.size()==1<<n&&(n+=1),o.add(c+g)),c=g)}return u.write(o.indexOf(c),n),u.write(e,n),u.flush(),a.toByteArray()},h=function(){var r={},e=0,n={add:function(t){if(n.contains(t))throw"dup key:"+t;r[t]=e,e+=1},size:function(){return e},indexOf:function(t){return r[t]},contains:function(t){return void 0!==r[t]}};return n};return e}(t,r),o=0;o<r;o+=1)for(var i=0;i<t;i+=1)n.setPixel(i,o,e(i,o));var a=p();n.write(a);for(var u=function(){function e(t){a+=String.fromCharCode(r(63&t))}var n=0,o=0,i=0,a="",t={},r=function(t){if(t<0);else{if(t<26)return 65+t;if(t<52)return t-26+97;if(t<62)return t-52+48;if(62==t)return 43;if(63==t)return 47}throw"n:"+t};return t.writeByte=function(t){for(n=n<<8|255&t,o+=8,i+=1;6<=o;)e(n>>>o-6),o-=6},t.flush=function(){if(0<o&&(e(n<<6-o),o=n=0),i%3!=0)for(var t=3-i%3,r=0;r<t;r+=1)a+="="},t.toString=function(){return a},t}(),f=a.toByteArray(),c=0;c<f.length;c+=1)u.writeByte(f[c]);return u.flush(),"data:image/gif;base64,"+u};return i}();qrcode.stringToBytesFuncs["UTF-8"]=function(t){return function(t){for(var r=[],e=0;e<t.length;e++){var n=t.charCodeAt(e);n<128?r.push(n):n<2048?r.push(192|n>>6,128|63&n):n<55296||57344<=n?r.push(224|n>>12,128|n>>6&63,128|63&n):(e++,n=65536+((1023&n)<<10|1023&t.charCodeAt(e)),r.push(240|n>>18,128|n>>12&63,128|n>>6&63,128|63&n))}return r}(t)},function(t){"function"==typeof define&&define.amd?define([],t):"object"==typeof exports&&(module.exports=t())}(function(){return qrcode});</script>
<script>
const $=s=>document.querySelector(s);
function setHtml(el,html){if(el&&el._lastHtml!==html){el._lastHtml=html;el.innerHTML=html}}
let _toastTimer=null;
function toast(m,actionLabel,actionFn,ms){
  let t=$('#toast');t.innerHTML='';
  let sp=document.createElement('span');sp.textContent=m;t.appendChild(sp);
  if(actionLabel){let b=document.createElement('button');b.textContent=actionLabel;b.onclick=()=>{t.classList.remove('show');if(actionFn)actionFn()};t.appendChild(b)}
  t.classList.add('show');clearTimeout(_toastTimer);
  _toastTimer=setTimeout(()=>t.classList.remove('show'),ms||(actionLabel?5000:2600));
}
const EICONS={
 folder:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/></svg>',
 search:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" class="icn"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>',
 devices:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8"/><path d="M12 17v4"/></svg>',
 history:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/></svg>',
 alert:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>'};
function emptyState(icon,title,msg,actionHtml,err){
  return '<div class="empty-state'+(err?' err':'')+'"'+(err?' role="alert"':'')+'><div class="eicon" aria-hidden="true">'+EICONS[icon]+'</div><div class="etitle">'+title+'</div><div class="emsg">'+msg+'</div>'+(actionHtml?'<div class="eaction">'+actionHtml+'</div>':'')+'</div>';
}
function morphCopied(btn){
  if(!btn||btn.dataset.morphing)return;btn.dataset.morphing='1';
  let old=btn.innerHTML;btn.classList.add('copied');
  btn.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M20 6 9 17l-5-5"/></svg> Copied';
  setTimeout(()=>{btn.innerHTML=old;btn.classList.remove('copied');delete btn.dataset.morphing},1400);
}
/* Theme — default Auto */
const DEV_ICON_PC='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8"/><path d="M12 17v4"/></svg>';
const DEV_ICON_PHONE='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="14" height="20" x="5" y="2" rx="2"/><path d="M12 18h.01"/></svg>';
const THEME_ICONS={
auto:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><circle cx="12" cy="12" r="10"/><path d="M12 18a6 6 0 0 0 0-12v12z" fill="currentColor" stroke="none"/></svg>',
light:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>',
dark:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>'};
const THEME_NAMES={auto:'Auto',light:'Day',dark:'Night'};
function themeMode(){let m=localStorage.getItem('lsh-theme')||'auto';return THEME_ICONS[m]?m:'auto'}
function cycleTheme(){let order=['auto','light','dark'];let next=order[(order.indexOf(themeMode())+1)%order.length];localStorage.setItem('lsh-theme',next);applyTheme();toast('Theme: '+THEME_NAMES[next])}
function applyTheme(){let m=themeMode();let eff=m==='auto'?(window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):m;document.documentElement.dataset.theme=eff;let ic=$('#topThemeIcon');if(ic)ic.innerHTML=THEME_ICONS[m];let b=$('#topTheme');if(b){b.setAttribute('aria-label','Theme: '+THEME_NAMES[m]+'. Tap to change');b.title='Theme: '+THEME_NAMES[m]}}
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change',()=>{if((localStorage.getItem('lsh-theme')||'auto')==='auto')applyTheme()});
applyTheme();
/* Server info + QR + this-browser card */
let serverURL=location.origin;
async function loadInfo(){
  let d={};let infoOk=false;
  try{let r=await fetch('/api/info');d=await r.json();infoOk=true;
    if(d.url){serverURL=d.url}
    if(d.hostname)$('#serverName').textContent=d.hostname;
  }catch(e){}
  let ha=$('#heroAddr');if(ha)ha.textContent=serverURL.replace('http://','');
  let sa=$('#setAddr');if(sa)sa.textContent=serverURL.replace('http://','');
  window._info=d;
  let pill=$('#livePill');
  if(infoOk&&stopRequested){/* stop in flight: a late success must not resurrect Live state */}
  else{
    if(pill){pill.classList.toggle('off',!infoOk);$('#liveText').textContent=infoOk?'Live':(window._infoLoaded?'Stopped':'Reconnecting')}
    if(infoOk)setPowerState(true);else if(window._infoLoaded){stopRequested=false;setPowerState(false)}
  }
  let dl=$('#devList');
  if(dl){dl.removeAttribute('aria-busy');
    if(!infoOk&&!window._infoLoaded){dl.innerHTML=emptyState('alert','Could not load devices','Check that both devices are on the same Wi-Fi, then retry.','<button class="ghost" onclick="loadInfo()">Retry</button>',true)}
    else if(!infoOk){/* server stopped/unreachable: keep last known device list */}
    else{window._infoLoaded=true;
    let devs=d.devices||[];
    $('#devCount').textContent=devs.length?devs.length:'';
    if(!devs.length){setHtml(dl,emptyState('devices','No devices yet','Open the address above in a browser, or scan the QR code with another device.'))}
    else setHtml(dl,devs.map(dv=>{
      let ic=dv.kind==='PC'?DEV_ICON_PC:DEV_ICON_PHONE;
      let col='var(--accent-text)';
      let when=dv.online?'<span class="on">● Online</span>':'<span class="off">Last seen '+relTime(dv.last)+'</span>';
      return '<div class="devrow"><div class="ficon" style="background:var(--surface-2);color:'+col+'">'+ic+'</div><div class="dmeta"><div class="dname">'+esc(dv.name||dv.label)+'</div><div class="dsub">'+esc(dv.label)+' • '+esc(dv.ip)+'</div></div>'+when+'</div>';
    }).join(''));
    }
  }
  if(infoOk){
    let av=$('#aboutVer');if(av)av.textContent='v'+d.version;
    let st=$('#storageText');if(st)st.textContent=d.shared_size_h+' used';
    let sb=$('#storageBar');if(sb)sb.style.width=Math.min(100,Math.max(2,Math.round(d.shared_size/d.disk_total*100)))+'%';
    let sc=$('#storageCount');if(sc)sc.textContent=d.file_count+' files';
  }
  let _se=$('#serverAddr');if(_se)_se.textContent=serverURL;
  try{let qr=qrcode(0,'M');qr.addData(serverURL);qr.make();$('#qrBox').innerHTML=qr.createSvgTag({cellSize:3,margin:4})}catch(e){$('#qrBox').textContent=''}
}
function copyAddr(btn){if(!navigator.clipboard){toast('Copy not available in this browser',null,null,5000);return}navigator.clipboard.writeText(serverURL).then(()=>{morphCopied(btn);toast('Address copied ✓')}).catch(()=>toast('Copy failed',null,null,5000))}
/* Clipboard — Home aur Clipboard tab dono sync rehte hain */
let clipEls=[$('#clip'),$('#clip2')];
function updCount(){clipEls.forEach(el=>{let c=document.getElementById(el.id==='clip'?'charCount':'charCount2');if(c)c.textContent=el.value.length+' chars'})}
clipEls.forEach(el=>el.addEventListener('input',()=>{clipEls.forEach(o=>{if(o!==el&&document.activeElement===el)o.value=el.value});updCount()}));
function fmtHistTime(ts){let d=new Date(ts*1000),now=new Date();let y=new Date(now);y.setDate(now.getDate()-1);
  let time=d.toLocaleTimeString([], {hour:'numeric',minute:'2-digit'});
  if(d.toDateString()===now.toDateString())return 'Today '+time;
  if(d.toDateString()===y.toDateString())return 'Yesterday '+time;
  return d.toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})+' '+time}
function renderHistory(hist,current){
  let box=$('#histList');if(!box)return;
  $('#histCount').textContent=hist.length?hist.length:'';
  box.removeAttribute('aria-busy');
  if(!hist.length){setHtml(box,emptyState('history','No history yet','Text you send will appear here so you can restore it with one tap.','<button class="ghost" onclick="pasteClipTo(\'clip2\')">Paste text</button>'));return}
  setHtml(box,hist.map((h,i)=>`<div class="hist ${h.text===current?'current':''}" role="button" tabindex="0" aria-label="Restore clipboard item" onclick="useHistory(${i})" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();useHistory(${i})}"><div class="ficon" style="background:var(--surface-2);color:var(--accent-text)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="8" height="4" x="8" y="2" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/></svg></div><div class="prev"><div class="txt">${esc(h.text)}</div><div class="tm">${fmtHistTime(h.ts)} • Tap to restore${h.text===current?' • Current':''}</div></div><span style="color:var(--text-2);display:grid;place-items:center"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg></span></div>`).join(''));
  window._hist=hist;
}
function useHistory(i){let h=(window._hist||[])[i];if(!h)return;clipEls.forEach(el=>el.value=h.text);updCount();saveClipFrom('clip2')}
async function clearHistory(){if(!confirm('Clear all clipboard history? This cannot be undone.'))return;await fetch('/api/clipboard/clear-history',{method:'POST'});loadClip();toast('History cleared')}
async function loadClip(manual){
  try{let r=await fetch('/api/clipboard');let d=await r.json();
    clipEls.forEach(el=>{if(document.activeElement!==el||manual)el.value=d.text||''});
    updCount();
    let note=d.updated?('Synced '+relTime(d.updated)):'Synced';
    let n2=$('#syncNote2');if(n2)n2.textContent='✓ '+note;
    renderHistory(d.history||[], d.text||'');
    if(manual)toast('Clipboard refreshed');
  }catch(e){
    let n2=$('#syncNote2');if(n2)n2.textContent='Reconnecting…';
    let hb=$('#histList');if(hb&&hb.getAttribute('aria-busy')){hb.removeAttribute('aria-busy');hb.innerHTML=emptyState('alert','Could not load history','Check the connection, then retry.','<button class="ghost" onclick="loadClip(true)">Retry</button>',true)}
  }
}
async function saveClipFrom(id,btn){
  let el=document.getElementById(id);let text=el?el.value:'';
  let old=btn?btn.innerHTML:null;
  if(btn){btn.disabled=true;btn.textContent='Sending…'}
  try{
    let r=await fetch('/api/clipboard',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});
    if(r.ok){toast('Clipboard sent ✓');loadClip()}else toast('Could not send clipboard — try again',null,null,5000);
  }catch(e){toast('Could not send clipboard — check connection',null,null,5000)}
  if(btn){btn.disabled=false;btn.innerHTML=old}
}
async function copyClipFrom(id,btn){
  let el=document.getElementById(id);
  if(!el.value){toast('Nothing to copy');return}
  el.select();el.setSelectionRange(0,999999);
  try{await navigator.clipboard.writeText(el.value)}catch(e){document.execCommand('copy')}
  morphCopied(btn);toast('Copied ✓');
}
async function pasteClipTo(id){
  let el=document.getElementById(id);
  try{let t=await navigator.clipboard.readText();el.value=t;clipEls.forEach(o=>{if(o!==el)o.value=t});updCount();toast('Pasted — tap Send')}catch(e){el.focus();toast('Long-press the box and tap Paste')}
}
function clearClipFrom(id){let el=document.getElementById(id);el.value='';clipEls.forEach(o=>o.value='');updCount();saveClipFrom(id)}
/* Files */
function relTime(ts){let s=Math.max(0,Math.floor(Date.now()/1000-ts));if(s<60)return'just now';if(s<3600)return Math.floor(s/60)+' mins ago';if(s<86400)return Math.floor(s/3600)+' hours ago';return Math.floor(s/86400)+' days ago'}
function icon(n){let e=n.split('.').pop().toLowerCase();if(['jpg','jpeg','png','gif','webp'].includes(e))return['<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="18" height="18" x="3" y="3" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/></svg>','var(--tile-img-bg)','var(--tile-img)'];if(['mp4','mkv','mov'].includes(e))return['<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><circle cx="12" cy="12" r="10"/><path d="m10 8 6 4-6 4z"/></svg>','var(--tile-vid-bg)','var(--tile-vid)'];if(['mp3','wav','m4a'].includes(e))return['<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>','var(--tile-aud-bg)','var(--tile-aud)'];if(['pdf'].includes(e))return['<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/></svg>','var(--tile-doc-bg)','var(--tile-doc)'];if(['zip','rar','7z'].includes(e))return['<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect width="20" height="5" x="2" y="3" rx="1"/><path d="M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8"/><path d="M10 12h4"/></svg>','var(--tile-zip-bg)','var(--tile-zip)'];return['<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/></svg>','var(--tile-slate-bg)','var(--tile-slate)']}
function esc(s){let d=document.createElement('div');d.textContent=s;return d.innerHTML}
let allFiles=[],activeFilter='all';
function fileCat(n){let e=n.split('.').pop().toLowerCase();if(['jpg','jpeg','png','gif','webp','svg'].includes(e))return'images';if(['mp4','mkv','mov','webm'].includes(e))return'videos';if(['mp3','wav','m4a','ogg'].includes(e))return'audio';if(['zip','rar','7z','tar','gz'].includes(e))return'archives';return'docs'}
function setFilter(f){activeFilter=f;document.querySelectorAll('#filterChips .fchip').forEach(c=>{let on=c.dataset.filter===f;c.classList.toggle('active',on);c.setAttribute('aria-pressed',on)});renderFilesView()}
function fileRow(f){let[i,bg,col]=icon(f.name);return `<div class="file"><div class="ficon" style="background:${bg};color:${col}">${i}</div><div class="fmeta"><div class="fname" title="${esc(f.name)}">${esc(f.name)}</div><div class="fsize">${f.size_h} • ${new Date(f.mtime*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})}</div></div><a class="fbtn dl" href="/files/${encodeURIComponent(f.name)}" download title="Download" aria-label="Download ${esc(f.name)}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/></svg></a><button class="fbtn del" onclick="delFile('${encodeURIComponent(f.name)}')" title="Delete" aria-label="Delete ${esc(f.name)}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg></button></div>`}
function updateSearchClear(){$('#searchClear').classList.toggle('show',!!$('#searchBox').value)}
function clearSearch(){$('#searchBox').value='';updateSearchClear();renderFilesView();$('#searchBox').focus()}
function clearSearchAndFilter(){$('#searchBox').value='';updateSearchClear();setFilter('all')}
function renderFilesView(){
  let box=$('#groupList');if(!box)return;box.removeAttribute('aria-busy');
  let q=($('#searchBox').value||'').toLowerCase();
  let list=allFiles.filter(f=>(activeFilter==='all'||fileCat(f.name)===activeFilter)&&f.name.toLowerCase().includes(q));
  if(!list.length){
    if(!allFiles.length)setHtml(box,'<section class="card">'+emptyState('folder','No files yet','Files you send will appear here, grouped by day.','<button class="primary" onclick="document.getElementById(\'fileInput\').click()">Send files</button>')+'</section>');
    else setHtml(box,'<section class="card">'+emptyState('search',q?'No results for “'+esc(q)+'”':'No '+activeFilter+' files','Try a different search or filter.','<button class="ghost" onclick="clearSearchAndFilter()">Clear search & filters</button>')+'</section>');
    return}
  let groups={};let now=new Date();let y=new Date();y.setDate(now.getDate()-1);
  list.forEach(f=>{let d=new Date(f.mtime*1000);let k=d.toDateString()===now.toDateString()?'Today':(d.toDateString()===y.toDateString()?'Yesterday':d.toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'}));(groups[k]=groups[k]||[]).push(f)});
  setHtml(box,Object.keys(groups).map(k=>`<div class="ghead">${k}</div><section class="card">${groups[k].map(fileRow).join('')}</section>`).join(''));
}
async function loadFiles(){
  try{let r=await fetch('/api/files');let d=await r.json();allFiles=d.files;let box=$('#fileList');
  box.removeAttribute('aria-busy');window._filesLoaded=true;
  if(!d.files.length)setHtml(box,emptyState('folder','No transfers yet','Send a file and it will show up here for quick download.','<button class="primary" onclick="document.getElementById(\'fileInput\').click()">Send files</button>'));
  else setHtml(box,d.files.slice(0,5).map(fileRow).join(''));
  renderFilesView();
  }catch(e){
    if(!window._filesLoaded){
      let box=$('#fileList');box.removeAttribute('aria-busy');
      box.innerHTML=emptyState('alert','Could not load files','Check that both devices are on the same Wi-Fi, then retry.','<button class="ghost" onclick="loadFiles()">Retry</button>',true);
      let gb=$('#groupList');gb.removeAttribute('aria-busy');
      gb.innerHTML='<section class="card">'+emptyState('alert','Could not load files','Check the connection, then retry.','<button class="ghost" onclick="loadFiles()">Retry</button>',true)+'</section>';
    }
  }
}
async function delFile(name){let label=decodeURIComponent(name);if(!confirm('Delete “'+label+'”? This cannot be undone.'))return;try{let r=await fetch('/api/files/'+name,{method:'DELETE'});toast(r.ok?'Deleted “'+label+'”':'Could not delete “'+label+'”',null,null,r.ok?2600:5000)}catch(e){toast('Could not delete — check connection',null,null,5000)}loadFiles();loadInfo()}
/* Upload — one by one, per-file progress like the design */
let drop=$('#drop'),input=$('#fileInput');
drop.onclick=e=>{if(e.target.tagName!=='BUTTON'||e.target.closest('.drop'))input.click()};
drop.ondragover=e=>{e.preventDefault();drop.classList.add('over')};
drop.ondragleave=()=>drop.classList.remove('over');
drop.ondrop=e=>{e.preventDefault();drop.classList.remove('over');uploadAll(e.dataTransfer.files)};
input.onchange=()=>{uploadAll(input.files);input.value=''};
function fmtSize(n){let u=['B','KB','MB','GB'];let i=0;while(n>=1024&&i<3){n/=1024;i++}return n.toFixed(i?1:0)+' '+u[i]}
async function uploadAll(files){
  let failed=0,cancelled=0,sent=0;
  for(let f of files){let r=await uploadOne(f);if(r==='ok')sent++;else if(r==='cancelled')cancelled++;else failed++}
  if(sent&&!failed&&!cancelled)toast('All files sent ✓');
  else toast(sent+' sent'+(failed?', '+failed+' failed':'')+(cancelled?', '+cancelled+' cancelled':''),null,null,5000);
  loadFiles();loadInfo();
}
function uploadOne(f){
  return new Promise(res=>{
    let row=document.createElement('div');row.className='uprow';
    row.innerHTML=`<div class="top"><span class="nm">${esc(f.name)}</span><span class="acts"><span class="pc">0%</span><button class="ghost cancel" type="button">Cancel</button></span></div><div class="meta">${fmtSize(f.size)} • Sending…</div><div class="bar" role="progressbar" aria-label="Upload progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><i></i></div>`;
    $('#upList').prepend(row);
    let bar=row.querySelector('.bar'),fill=row.querySelector('i'),pc=row.querySelector('.pc'),meta=row.querySelector('.meta'),cancelBtn=row.querySelector('.cancel');
    let fd=new FormData();fd.append('files',f);
    let xhr=new XMLHttpRequest();xhr.open('POST','/api/upload');
    let t0=Date.now();
    cancelBtn.onclick=()=>xhr.abort();
    xhr.upload.onprogress=e=>{
      if(!e.lengthComputable)return;
      let p=Math.round(e.loaded/e.total*100);
      fill.style.width=p+'%';pc.textContent=p+'%';bar.setAttribute('aria-valuenow',p);
      let secs=Math.max(.1,(Date.now()-t0)/1000),speed=e.loaded/secs;
      let eta=speed>0?Math.ceil((e.total-e.loaded)/speed):0;
      meta.textContent=fmtSize(f.size)+' • '+fmtSize(speed)+'/s'+(eta>0?' • '+eta+'s left':'');
    };
    function fail(msg){
      pc.textContent='Failed';meta.textContent=msg;
      cancelBtn.textContent='Retry';cancelBtn.onclick=()=>{row.remove();uploadOne(f).then(r=>{if(r==='ok'){loadFiles();loadInfo()}})};
      res('failed');
    }
    xhr.onload=()=>{
      if(xhr.status==200){fill.style.width='100%';bar.setAttribute('aria-valuenow',100);pc.textContent='100% ✓';meta.textContent=fmtSize(f.size)+' • Sent';cancelBtn.remove();res('ok')}
      else fail('Upload failed — tap Retry');
    };
    xhr.onerror=()=>fail('Upload failed — check connection, then Retry');
    xhr.onabort=()=>{pc.textContent='Cancelled';meta.textContent=fmtSize(f.size)+' • Cancelled';cancelBtn.textContent='Retry';cancelBtn.onclick=()=>{row.remove();uploadOne(f).then(r=>{if(r==='ok'){loadFiles();loadInfo()}})};res('cancelled')};
    xhr.send(fd);
  });
}
const VIEW_ORDER=['home','files','clipboard','settings'];
function showView(v){
  if(!VIEW_ORDER.includes(v))v='home';
  let nav=document.querySelector('nav.bottom');
  if(nav){if(!window._navInit){nav.classList.add('no-anim');window._navInit=true;requestAnimationFrame(()=>requestAnimationFrame(()=>nav.classList.remove('no-anim')))}
    nav.style.setProperty('--nav-i',VIEW_ORDER.indexOf(v))}
  document.querySelectorAll('.view').forEach(m=>m.classList.toggle('active',m.id==='view-'+v));
  let viewEl=document.getElementById('view-'+v);
  window._seenViews=window._seenViews||{};
  if(viewEl&&!window._seenViews[v]){window._seenViews[v]=true;viewEl.classList.add('first');setTimeout(()=>viewEl.classList.remove('first'),900)}
  document.querySelectorAll('.navbtn').forEach(b=>{let on=b.dataset.view===v;b.classList.toggle('active',on);if(on)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});
  $('#fabUpload').classList.toggle('show',v==='files');
  try{history.replaceState(null,'','#'+v)}catch(e){}
  window.scrollTo({top:0});
  if(v==='files')renderFilesView();
}
async function serverAction(act){
  if(act==='restart'&&!confirm('Restart the server?'))return;
  try{await fetch('/api/server/'+act,{method:'POST'});toast('Server restarting...')}catch(e){}
  if(act==='restart')setTimeout(()=>location.reload(),2500);
}
/* Start/Stop lives in the top bar. This page is served by the server itself,
   so once stopped it cannot start the server again — only the phone app can. */
const ICON_STOP='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>';
const ICON_PLAY='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icn"><path d="m7 4 13 8-13 8z"/></svg>';
let serverUp=true;
let stopRequested=false;
function setPowerState(up){
  serverUp=up;
  let ic=$('#topPowerIcon');if(ic)ic.innerHTML=up?ICON_STOP:ICON_PLAY;
  let b=$('#topPower');
  if(b){let label=up?'Stop server':'Server stopped — start it from the LocalShare Hub app';b.setAttribute('aria-label',label);b.title=label}
  let bn=$('#stoppedBanner');if(bn)bn.hidden=up;
}
async function toggleServer(){
  if(!serverUp){toast('Server is stopped — start it from the LocalShare Hub app on your phone',null,null,5000);return}
  if(!confirm('Stop the server? This page will disconnect. Start it again from the LocalShare Hub app.'))return;
  stopRequested=true;
  try{await fetch('/api/server/stop',{method:'POST'})}catch(e){}
  setPowerState(false);
  let pill=$('#livePill');if(pill){pill.classList.add('off');$('#liveText').textContent='Stopped'}
  toast('Server stopped — start it from the app',null,null,5000);
}
setPowerState(true);
async function clearAllFiles(){
  if(!confirm('Delete ALL files in the shared folder? This cannot be undone.'))return;
  let r=await fetch('/api/files/clear',{method:'POST'});let d=await r.json();
  toast('Deleted '+d.removed+' files');loadFiles();loadInfo();
}
function goTop(e){e.preventDefault();window.scrollTo({top:0,behavior:'smooth'})}
document.addEventListener('keydown',e=>{
  let tag=(document.activeElement||{}).tagName;
  let typing=tag==='INPUT'||tag==='TEXTAREA';
  if(e.key==='/'&&!typing){e.preventDefault();showView('files');$('#searchBox').focus()}
  else if(e.key==='Escape'&&document.activeElement===$('#searchBox')){clearSearch()}
});
document.querySelectorAll('textarea,.searchbar').forEach(el=>el.addEventListener('focus',()=>setTimeout(()=>el.scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'}),300)));
loadInfo();loadClip();loadFiles();updCount();updateSearchClear();showView((location.hash||'#home').slice(1));
setInterval(()=>{if(!clipEls.includes(document.activeElement))loadClip()},4000);
setInterval(loadFiles,10000);
setInterval(loadInfo,10000);
</script></body></html>
"""

DEVICES={}
DEVICES_LOCK=threading.Lock()
HOSTNAME_CACHE={}
def fallback_name(kind,label):
    os_=label.split(" • ")[0].strip()
    if os_ and os_ not in ("Browser",): return os_+" "+kind
    return kind
def clean_hostname(host,ip):
    host=(host or "").strip().rstrip(".")
    if not host or host==ip: return ""
    host=host.split(".")[0].strip()
    if not host or host==ip: return ""
    return host[:48]
def resolve_hostname(ip):
    # Background thread: request kabhi block nahi hoti; result cache hota hai.
    name=""
    try: name=clean_hostname(socket.gethostbyaddr(ip)[0],ip)
    except Exception: name=""
    with DEVICES_LOCK:
        HOSTNAME_CACHE[ip]=name
        d=DEVICES.get(ip)
        if d is not None: d["hostname"]=name
def classify_ua(ua):
    ua=ua or ""
    if "iPad" in ua: kind="Tablet"
    elif "Android" in ua or "iPhone" in ua or "Mobile" in ua: kind="Phone"
    else: kind="PC"
    if "Windows" in ua: os_="Windows"
    elif "Android" in ua: os_="Android"
    elif "iPhone" in ua or "iPad" in ua: os_="iOS"
    elif "Mac OS" in ua or "Macintosh" in ua: os_="macOS"
    elif "Linux" in ua: os_="Linux"
    else: os_=""
    if "Edg/" in ua: br="Edge"
    elif "Firefox/" in ua: br="Firefox"
    elif "Chrome/" in ua: br="Chrome"
    elif "Safari/" in ua: br="Safari"
    else: br="Browser"
    label=" • ".join(x for x in [os_, br] if x) or br
    return kind, label
def note_device(handler):
    try:
        ip=handler.client_address[0]
        ua=handler.headers.get("User-Agent","")
        kind,label=classify_ua(ua)
        now=int(time.time())
        with DEVICES_LOCK:
            d=DEVICES.get(ip)
            if d is None:
                DEVICES[ip]={"ip":ip,"kind":kind,"label":label,"hostname":HOSTNAME_CACHE.get(ip,""),"first":now,"last":now,"hits":1}
                need_resolve=ip not in HOSTNAME_CACHE
            else:
                d["last"]=now; d["hits"]+=1; d["kind"]=kind; d["label"]=label
                need_resolve=ip not in HOSTNAME_CACHE
        if need_resolve:
            with DEVICES_LOCK: HOSTNAME_CACHE[ip]=""  # dobara thread na bane
            threading.Thread(target=resolve_hostname,args=(ip,),daemon=True).start()
    except Exception: pass
def devices_list():
    now=int(time.time())
    with DEVICES_LOCK:
        out=[]
        for d in sorted(DEVICES.values(), key=lambda x:-x["last"]):
            e=dict(d); e["online"]= (now-d["last"])<=120
            e["name"]=e.get("hostname") or fallback_name(e["kind"],e["label"])
            out.append(e)
        return out

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt%args))
    def send_json(self, data, code=200):
        body=json.dumps(data).encode()
        self.send_response(code); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        note_device(self)
        u=urllib.parse.urlparse(self.path); path=urllib.parse.unquote(u.path)
        if path=="/" or path=="/index.html":
            body=FRONTEND.encode(); self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if path=="/api/info":
            ips=local_ips(); lan=next((i for i in ips if i!="127.0.0.1"), "127.0.0.1")
            files=list_files(); shared_size=sum(f["size"] for f in files)
            import shutil; du=shutil.disk_usage(str(SHARED))
            self.send_json({"hostname":socket.gethostname(),"port":PORT,"ips":ips,"url":f"http://{lan}:{PORT}","file_count":len(files),"shared_size":shared_size,"shared_size_h":human_size(shared_size),"disk_total":du.total,"disk_total_h":human_size(du.total),"version":"1.9","devices":devices_list()}); return
        if path=="/api/clipboard":
            txt=get_clip(); mtime=int(CLIP_FILE.stat().st_mtime) if CLIP_FILE.exists() else 0
            self.send_json({"text":txt,"updated":mtime,"history":get_history()}); return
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
        note_device(self)
        u=urllib.parse.urlparse(self.path); path=u.path
        if path=="/api/clipboard":
            length=int(self.headers.get("Content-Length",0)); raw=self.rfile.read(length) if length else b"{}"
            try: data=json.loads(raw.decode() or "{}")
            except: data={}
            new_text=str(data.get("text",""))
            prev=get_clip()
            set_clip(new_text)
            if new_text.strip() and new_text!=prev: add_history(new_text)
            self.send_json({"ok":True}); return
        if path=="/api/clipboard/clear-history":
            HIST_FILE.write_text("[]", encoding="utf-8"); self.send_json({"ok":True}); return
        if path=="/api/files/clear":
            removed=0
            for f in SHARED.iterdir():
                if f.is_file() and not f.name.startswith("."): f.unlink(); removed+=1
            self.send_json({"ok":True,"removed":removed}); return
        if path=="/api/server/stop":
            self.send_json({"ok":True})
            import threading; threading.Timer(0.6, lambda: os._exit(0)).start(); return
        if path=="/api/server/restart":
            self.send_json({"ok":True})
            import threading
            def _restart():
                os.execv(sys.executable, [sys.executable]+sys.argv)
            threading.Timer(0.6, _restart).start(); return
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
