#!/usr/bin/env python3
"""NexPanel Classic UI v1.0.0 — one patch for both customizations:
  1) Live Streams Status: XUI-style uptime (02h 31m 42s) + orange "!" when restarts > 0,
     click opens the existing restart history.
  2) Desktop top menu (Dashboard, Content, Business, Access, System, Account) in the
     same max-w-[1700px] container as the page content, so the first item lines up
     with the "Dashboard" title. Quick Tools and Mass Edit sit at the right end of
     the top nav. Mobile uses an XUI-style accordion menu with a large hamburger
     control next to the logo.

Run as root on the NexPanel host, after a NexPanel update:
    python3 nexpanel-classic-ui.py
    # or: python3 nexpanel-classic-ui.py --web-dir /opt/nexpanel/web

Idempotent. Backs up index.html and the current JS bundle as *.bak-<timestamp>.
Exits with an error (no files written) if the panel JS no longer matches the expected
anchors — the patch then needs adapting for that NexPanel version.
"""
__version__ = "1.0.0"

import argparse
import os
import re
import shutil
import sys
import time

W = "/opt/nexpanel/web"
MARK_UP = "/*np-uptime-badge*/"
MARK_NAV = "/*np-topnav*/"

UPTIME = MARK_UP + r'''function Q4({r:s,value:l,onOpen:o}){if(l!=="online")return t.jsx(Me,{value:l,testid:`stream-status-${s.id}`});const d=Y4(s),u=Math.max(0,Math.floor((s._st&&s._st.uptime)||0)),p=a=>String(a).padStart(2,"0"),tx=`${p(Math.floor(u/3600))}h ${p(Math.floor(u%3600/60))}m ${p(u%60)}s`,col=["#16a34a","#d97706","#dc2626"][d],bad=!!(s.restarts||s.failures);return t.jsxs("button",{type:"button",onClick:()=>o(s),"data-level":d,"data-testid":`stream-status-btn-${s.id}`,className:"hover:opacity-80 transition-opacity",style:{display:"inline-flex",alignItems:"stretch",overflow:"hidden",borderRadius:4,fontFamily:"JetBrains Mono,monospace",fontSize:11,fontWeight:600,color:"#fff",lineHeight:1.2},title:`Online for ${tx}. Last ${s.online_hours||3} h: ${s.recent_restarts||0} restarts, ${s.recent_failures||0} failed connection attempts (${s.restarts||0} and ${s.failures||0} over the Restarts window). Click for the restart history`,children:[bad?t.jsx("span",{"data-testid":`stream-restarts-flag-${s.id}`,style:{background:"#f97316",padding:"3px 7px",display:"flex",alignItems:"center"},children:"!"}):null,t.jsx("span",{"data-testid":`stream-status-${s.id}`,style:{background:col,padding:"3px 8px",whiteSpace:"nowrap"},children:tx})]})}'''

NAV = MARK_NAV + r'''function NPNav(){const{user:s,logout:lo}=gt(),loc=_a(),nv=di(),[open,setOpen]=x.useState(null),[sb,setSb]=x.useState(null),ref=x.useRef(null),mods=xS(s);let g=(s.role==="admin"?uS(s):mS(s)).filter(e=>e[0]!=="Account");mods.length&&(g=[...g,["Modules",mods.map(d=>[`/m/${d.id}${d.path==="/"?"":d.path}`,d.label,ai])]]);g=[...g,["Account",[["/account","My Account",o3],["#logout","Log out",b3]]]];x.useEffect(()=>{setOpen(null);setSb(null)},[loc.pathname,loc.search]);x.useEffect(()=>{const f=e=>{ref.current&&!ref.current.contains(e.target)&&(setOpen(null),setSb(null))},k=e=>{e.key==="Escape"&&(setOpen(null),setSb(null))};document.addEventListener("mousedown",f);document.addEventListener("keydown",k);return()=>{document.removeEventListener("mousedown",f);document.removeEventListener("keydown",k)}},[]);const isAct=p=>p==="#logout"?!1:p==="/"?loc.pathname==="/":loc.pathname===p||loc.pathname.startsWith(p+"/"),caret=t.jsx("svg",{width:10,height:10,viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:3,strokeLinecap:"round",strokeLinejoin:"round",style:{opacity:.7},children:t.jsx("path",{d:"m6 9 6 6 6-6"})}),right=t.jsx("svg",{width:12,height:12,viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:2.5,strokeLinecap:"round",strokeLinejoin:"round",children:t.jsx("path",{d:"m9 18 6-6-6-6"})}),row={display:"flex",alignItems:"center",gap:10,height:32,padding:"0 10px",borderRadius:6,fontSize:12.5,whiteSpace:"nowrap",width:"100%",textAlign:"left"},panel={position:"absolute",minWidth:230,padding:6,zIndex:60,boxShadow:"0 12px 32px rgba(0,0,0,.55)"};return t.jsx("div",{className:"hidden lg:block bg-side border-b border-white/10","data-testid":"topnav",style:{position:"relative",zIndex:45},children:t.jsxs("div",{ref,className:"max-w-[1700px] mx-auto p-3 sm:p-5 lg:p-6",style:{display:"flex",alignItems:"center",justifyContent:"space-between",gap:8,height:42,paddingTop:0,paddingBottom:0},children:[t.jsx("div",{style:{display:"flex",alignItems:"center",gap:2,minWidth:0},children:g.map(([nm,items],ni)=>{const Ic=items[0][2],isOpen=open===nm,act=items.some(i=>isAct(i[0])),label=nm==="Overview"?"Dashboard":nm,tid=cg(nm);return t.jsxs("div",{style:{position:"relative"},children:[t.jsxs("button",{type:"button","data-testid":`topnav-${tid}`,"aria-expanded":isOpen,onClick:()=>{setOpen(isOpen?null:nm);setSb(null)},onMouseEnter:()=>{open&&open!==nm&&(setOpen(nm),setSb(null))},className:K("hover:bg-white/5",isOpen||act?"text-blue-300":"text-slate-300"),style:{display:"flex",alignItems:"center",gap:7,height:32,padding:ni===0?"0 12px 0 0":"0 12px",borderRadius:6,fontSize:13,fontWeight:500,background:isOpen?"rgba(255,255,255,.06)":void 0},children:[t.jsx(Ic,{className:"w-4 h-4"}),label,caret]}),isOpen&&t.jsx("div",{className:"bg-side border border-white/10 rounded-lg",style:{...panel,top:38,left:nm==="Account"?"auto":0,right:nm==="Account"?0:"auto"},"data-testid":`topnav-menu-${tid}`,children:items.map(([p,lb,I2,subs])=>{if(p==="#logout")return t.jsxs("button",{type:"button","data-testid":"topnav-logout",onClick:()=>{lo();nv("/")},className:"text-slate-300 hover:text-rose-300 hover:bg-rose-500/10",style:row,onMouseEnter:()=>setSb(null),children:[t.jsx(I2,{className:"w-4 h-4"}),lb]},p);const has=subs&&subs.length,a=isAct(p);return t.jsxs("div",{style:{position:"relative"},onMouseEnter:()=>setSb(has?p:null),children:[t.jsxs("div",{style:{display:"flex",alignItems:"center"},children:[t.jsxs(wa,{to:p,"data-testid":`topnav-item-${cg(lb)}`,className:K("hover:bg-white/5",a?"text-blue-300":"text-slate-300"),style:{...row,flex:1,minWidth:0},children:[t.jsx(I2,{className:"w-4 h-4"}),lb]}),has?t.jsx("button",{type:"button","aria-label":"Show the options",onClick:()=>setSb(sb===p?null:p),className:"text-slate-500 hover:text-slate-100",style:{position:"absolute",right:6,top:0,height:32,width:22,display:"flex",alignItems:"center",justifyContent:"center"},children:right}):null]}),has&&sb===p?t.jsx("div",{className:"bg-side border border-white/10 rounded-lg",style:{...panel,top:-7,left:"100%",marginLeft:-2,minWidth:210},"data-testid":`topnav-sub-${cg(lb)}`,children:subs.map(([sl,sp])=>t.jsx(wa,{to:sp,className:"text-slate-300 hover:text-slate-100 hover:bg-white/5",style:{...row,height:30,fontSize:12},children:sl},sp))}):null]},p)})})]},nm)})}),t.jsxs("div",{"data-testid":"topnav-tools",style:{display:"flex",alignItems:"center",gap:8,flexShrink:0,marginLeft:"auto"},children:[t.jsx("style",{children:"@media (min-width:1024px){[data-testid=topnav-tools] [data-testid=quick-tools-menu]{left:auto!important;right:0!important}[data-testid=topnav-tools] [data-testid=topbar-quick-tools-btn],[data-testid=topnav-tools] [data-testid=topbar-mass-edit-link]{height:28px;padding-left:10px;padding-right:10px}}"}),s.role==="admin"&&Le(s,"quick_tools")&&t.jsx(Z3,{}),s.role==="admin"&&Le(s,"mass_edit")&&t.jsx(I3,{})]})]})})}'''

NAV_BOX = 'className:"max-w-[1700px] mx-auto p-3 sm:p-5 lg:p-6",style:{display:"flex",alignItems:"center",gap:2,height:42,paddingTop:0,paddingBottom:0}'

UPGRADES = [
    ('style:{display:"flex",alignItems:"center",gap:2,padding:"0 16px",height:42}', NAV_BOX),
    ('className:"max-w-[1700px] mx-auto px-3 sm:px-5 lg:px-6",style:{display:"flex",alignItems:"center",gap:2,height:42}', NAV_BOX),
    ('children:g.map(([nm,items])=>{const Ic=items[0][2]', 'children:g.map(([nm,items],ni)=>{const Ic=items[0][2]'),
    ('style:{display:"flex",alignItems:"center",gap:7,height:32,padding:"0 12px",borderRadius:6,fontSize:13,fontWeight:500,background:isOpen?"rgba(255,255,255,.06)":void 0}',
     'style:{display:"flex",alignItems:"center",gap:7,height:32,padding:ni===0?"0 12px 0 0":"0 12px",borderRadius:6,fontSize:13,fontWeight:500,background:isOpen?"rgba(255,255,255,.06)":void 0}'),
]


def fail(msg):
    print("ERROR:", msg, file=sys.stderr)
    sys.exit(1)


def must_replace(s, old, new, label):
    n = s.count(old)
    if n != 1:
        fail(f"anchor not found or not unique ({label}, count={n}). NexPanel JS changed — adapt the patch.")
    return s.replace(old, new)


def write_bundle(html, js_name, src, new_name, ts):
    shutil.copy2(f"{W}/index.html", f"{W}/index.html.bak-{ts}")
    shutil.copy2(f"{W}/assets/{js_name}", f"{W}/assets/{js_name}.bak-{ts}")
    dest = f"{W}/assets/{new_name}"
    open(dest, "w").write(src)
    open(f"{W}/index.html", "w").write(html.replace(js_name, new_name))
    st = os.stat(f"{W}/assets/{js_name}")
    for f in (dest, f"{W}/index.html"):
        os.chown(f, st.st_uid, st.st_gid)
        os.chmod(f, 0o644)


def patched_bundle_name(js_name):
    """Pick a free patched bundle filename.

    Strips known patch suffixes (including legacy ones from earlier builds) so a
    re-run never stacks suffixes, then uses a neutral -classicui name.
    """
    base = js_name
    suffixes = (
        *[f"-classicui{n}.js" for n in range(9, 1, -1)],
        "-classicui-new.js",
        "-classicui.js",
        "-jeff-new.js",
        "-jeff4.js",
        "-jeff3.js",
        "-jeff2.js",
        "-jeff.js",
        "-up-nav-c2.js",
        "-up-nav-c.js",
        "-up-nav.js",
        "-up.js",
    )
    for suffix in suffixes:
        if base.endswith(suffix):
            base = base[: -len(suffix)] + ".js"
            break
    for n in range(1, 10):
        cand = base.replace(".js", "-classicui.js" if n == 1 else f"-classicui{n}.js")
        if cand != js_name and not os.path.exists(f"{W}/assets/{cand}"):
            return cand
    return base.replace(".js", "-classicui-new.js")


def apply_uptime(src):
    if MARK_UP in src:
        return src, False
    a = src.find("function Q4({r:s,value:l,onOpen:o}){")
    b = src.find("function Z4(", a)
    if a < 0 or b <= a:
        fail("uptime badge: function Q4/Z4 not found. NexPanel JS changed — adapt the patch.")
    return src[:a] + UPTIME + src[b:], True



HEADER_OPEN_OLD = 't.jsxs("header",{className:"sticky top-0 z-40 h-14 bg-base/90 backdrop-blur-md border-b border-white/10 px-3 sm:px-4 flex items-center justify-between gap-2",children:['
HEADER_OPEN_NEW = 't.jsxs("header",{className:"sticky top-0 z-40 h-14 bg-base/90 backdrop-blur-md border-b border-white/10 px-3 sm:px-4","data-testid":"topbar",children:[t.jsx("style",{children:"@media (min-width:1024px){[data-testid=topbar]{padding-left:0;padding-right:0}[data-testid=topbar-inner]{max-width:1700px;margin:0 auto;padding-left:1.5rem;padding-right:1.5rem;box-sizing:border-box;width:100%}}"}),t.jsxs("div",{"data-testid":"topbar-inner",style:{display:"flex",alignItems:"center",justifyContent:"space-between",gap:8,height:"100%",width:"100%",minWidth:0},children:['
HEADER_CLOSE_OLD = 't.jsx(b3,{className:"w-4 h-4"})})]})]}),t.jsx(NPNav,{}),t.jsx(K3,{info:o})'
HEADER_CLOSE_NEW = 't.jsx(b3,{className:"w-4 h-4"})})]})]})]}),t.jsx(NPNav,{}),t.jsx(K3,{info:o})'
LOGO_OLD = 't.jsx("div",{className:"hidden lg:block mr-3",children:t.jsx(mg,{name:o.service_name})})'
LOGO_NEW = 't.jsxs("div",{className:"hidden lg:flex items-center gap-2 mr-3","data-testid":"topbar-logo",children:[t.jsx("img",{src:"/favicon.svg",alt:"",className:"w-7 h-7"}),t.jsx("span",{className:"font-mono font-bold text-sm text-slate-100 tracking-tight truncate",children:o.service_name||"NexPanel"})]})'


def wrap_header(src):
    """Put the header row in the same centered 1700px box as the nav/content (desktop only)."""
    if 'data-testid":"topbar-inner"' in src:
        return src
    src = must_replace(src, HEADER_OPEN_OLD, HEADER_OPEN_NEW, "header open")
    src = must_replace(src, HEADER_CLOSE_OLD, HEADER_CLOSE_NEW, "header close")
    return src



TOOLS_IN_HEADER = 's.role==="admin"&&Le(s,"quick_tools")&&t.jsx(Z3,{}),s.role==="admin"&&Le(s,"mass_edit")&&t.jsx(I3,{}),t.jsx("span",{className:"text-xs text-slate-500 hidden xl:block font-mono"'
TOOLS_IN_HEADER_NEW = 't.jsxs("div",{className:"lg:hidden flex items-center gap-2",children:[s.role==="admin"&&Le(s,"quick_tools")&&t.jsx(Z3,{}),s.role==="admin"&&Le(s,"mass_edit")&&t.jsx(I3,{})]}),t.jsx("span",{className:"text-xs text-slate-500 hidden xl:block font-mono"'
NAV_TOOLS_OPEN_OLD = 'children:t.jsx("div",{ref,className:"max-w-[1700px] mx-auto p-3 sm:p-5 lg:p-6",style:{display:"flex",alignItems:"center",gap:2,height:42,paddingTop:0,paddingBottom:0},children:g.map(([nm,items],ni)=>{'
NAV_TOOLS_OPEN_NEW = 'children:t.jsxs("div",{ref,className:"max-w-[1700px] mx-auto p-3 sm:p-5 lg:p-6",style:{display:"flex",alignItems:"center",justifyContent:"space-between",gap:8,height:42,paddingTop:0,paddingBottom:0},children:[t.jsx("div",{style:{display:"flex",alignItems:"center",gap:2,minWidth:0},children:g.map(([nm,items],ni)=>{'
NAV_TOOLS_CLOSE_OLD = ']},nm)})})})}'
NAV_TOOLS_CLOSE_NEW = ']},nm)})}),t.jsxs("div",{"data-testid":"topnav-tools",style:{display:"flex",alignItems:"center",gap:8,flexShrink:0,marginLeft:"auto"},children:[t.jsx("style",{children:"@media (min-width:1024px){[data-testid=topnav-tools] [data-testid=quick-tools-menu]{left:auto!important;right:0!important}[data-testid=topnav-tools] [data-testid=topbar-quick-tools-btn],[data-testid=topnav-tools] [data-testid=topbar-mass-edit-link]{height:28px;padding-left:10px;padding-right:10px}}"}),s.role==="admin"&&Le(s,"quick_tools")&&t.jsx(Z3,{}),s.role==="admin"&&Le(s,"mass_edit")&&t.jsx(I3,{})]})]})})}'


def move_tools(src):
    """Desktop: Quick Tools + Mass Edit go to the right of the top nav. Mobile header unchanged."""
    changed=False
    if 'data-testid":"topnav-tools"' not in src and NAV_TOOLS_OPEN_OLD in src:
        src = must_replace(src, NAV_TOOLS_OPEN_OLD, NAV_TOOLS_OPEN_NEW, "nav tools open")
        src = must_replace(src, NAV_TOOLS_CLOSE_OLD, NAV_TOOLS_CLOSE_NEW, "nav tools close")
        changed=True
    if TOOLS_IN_HEADER in src:
        src = must_replace(src, TOOLS_IN_HEADER, TOOLS_IN_HEADER_NEW, "hide header tools on desktop")
        changed=True
    return src, changed


MOB_MARK = "/*np-mobile-menu*/"
MOB_FN = r"""/*np-mobile-menu*/function NPMobMenu({open:s,onClose:l}){const{user:o,logout:lo}=gt(),nv=di(),loc=_a(),[sec,setSec]=x.useState(null),[sub,setSub]=x.useState(null),mods=xS(o);let g=(o.role==="admin"?uS(o):mS(o)).filter(e=>e[0]!=="Account");mods.length&&(g=[...g,["Modules",mods.map(d=>[`/m/${d.id}${d.path==="/"?"":d.path}`,d.label,ai])]]);g=[...g,["Account",[["/account","My Account",o3],["#logout","Log out",b3]]]];x.useEffect(()=>{setSec(null);setSub(null)},[s,loc.pathname,loc.search]);x.useEffect(()=>{l()},[loc.pathname,loc.search]);if(!s)return null;const go=p=>{p==="#logout"?(lo(),nv("/")):null,l()},isAct=p=>p==="#logout"?!1:p==="/"?loc.pathname==="/":loc.pathname===p||loc.pathname.startsWith(p+"/"),chev=op=>t.jsx("svg",{width:14,height:14,viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:2.5,strokeLinecap:"round",strokeLinejoin:"round",style:{marginLeft:"auto",flexShrink:0,transition:"transform .15s",transform:op?"rotate(180deg)":void 0},children:t.jsx("path",{d:"m6 9 6 6 6-6"})}),st={display:"flex",alignItems:"center",gap:12,width:"100%",textAlign:"left",borderBottom:"1px solid rgba(255,255,255,.06)"};return t.jsxs("div",{className:"lg:hidden","data-testid":"mobile-menu",children:[t.jsx("div",{"data-testid":"mobile-menu-backdrop",onClick:l,style:{position:"fixed",top:56,left:0,right:0,bottom:0,background:"rgba(0,0,0,.55)",zIndex:44}}),t.jsx("div",{className:"bg-side border-b border-white/10",style:{position:"fixed",top:56,left:0,right:0,zIndex:45,maxHeight:"calc(100vh - 56px)",overflowY:"auto",WebkitOverflowScrolling:"touch",boxShadow:"0 16px 32px rgba(0,0,0,.45)"},children:g.flatMap(([nm,items])=>{if(nm==="Overview")return items.map(([p,lb,I2])=>t.jsxs(wa,{to:p,onClick:()=>go(p),"data-testid":`mobile-link-${cg(lb)}`,style:{...st,height:48,padding:"0 16px",color:isAct(p)?"#93c5fd":"#e2e8f0",fontSize:14,fontWeight:500},children:[t.jsx(I2,{className:"w-4 h-4"}),lb]},p));const label=nm,Ic=items[0][2],open=sec===nm;return[t.jsxs("div",{children:[t.jsxs("button",{type:"button",onClick:()=>setSec(open?null:nm),"data-testid":`mobile-sec-${cg(label)}`,"aria-expanded":!!open,style:{...st,height:48,padding:"0 16px",color:open||items.some(it=>isAct(it[0]))?"#93c5fd":"#e2e8f0",fontSize:14,fontWeight:500,background:open?"rgba(255,255,255,.04)":"transparent"},children:[t.jsx(Ic,{className:"w-4 h-4"}),label,chev(open)]}),open&&t.jsx("div",{"data-testid":`mobile-acc-${cg(label)}`,style:{background:"rgba(0,0,0,.22)"},children:items.map(([p,lb,I2,subs])=>{const has=subs&&subs.length,so=sub===p;if(p==="#logout")return t.jsxs("button",{type:"button",onClick:()=>go(p),"data-testid":"mobile-logout",style:{...st,height:42,padding:"0 16px 0 44px",color:"#fda4af",fontSize:13,borderBottom:"1px solid rgba(255,255,255,.04)"},children:[t.jsx(I2,{className:"w-4 h-4"}),lb]},p);if(!has)return t.jsxs(wa,{to:p,onClick:()=>go(p),"data-testid":`mobile-link-${cg(lb)}`,style:{...st,height:42,padding:"0 16px 0 44px",color:isAct(p)?"#93c5fd":"#cbd5e1",fontSize:13,borderBottom:"1px solid rgba(255,255,255,.04)"},children:[t.jsx(I2,{className:"w-4 h-4"}),lb]},p);return t.jsxs("div",{children:[t.jsxs("div",{style:{display:"flex",alignItems:"center",borderBottom:"1px solid rgba(255,255,255,.04)"},children:[t.jsxs(wa,{to:p,onClick:()=>go(p),"data-testid":`mobile-link-${cg(lb)}`,style:{display:"flex",alignItems:"center",gap:12,height:42,padding:"0 8px 0 44px",flex:1,color:isAct(p)?"#93c5fd":"#cbd5e1",fontSize:13},children:[t.jsx(I2,{className:"w-4 h-4"}),lb]}),t.jsx("button",{type:"button",onClick:()=>setSub(so?null:p),"aria-label":"Show the options","data-testid":`mobile-subtoggle-${cg(lb)}`,style:{height:42,width:44,display:"flex",alignItems:"center",justifyContent:"center",color:"#94a3b8"},children:chev(so)})]}),so&&t.jsx("div",{"data-testid":`mobile-sub-${cg(lb)}`,style:{background:"rgba(0,0,0,.18)",padding:"4px 0 8px"},children:subs.map(([sl,sp])=>t.jsx(wa,{to:sp,onClick:()=>go(sp),"data-testid":`mobile-sublink-${cg(sl)}`,style:{display:"block",padding:"8px 16px 8px 72px",color:"#94a3b8",fontSize:12.5},children:sl},sp))})]},p)})})]},nm)]})})]})}"""

DRAWER_OLD = 'r&&t.jsx("div",{className:"lg:hidden fixed inset-0 z-50 bg-black/70 backdrop-blur-md",onClick:()=>d(!1),children:t.jsxs("aside",{className:"rise w-72 h-full bg-side border-r border-white/10 py-4 px-3 space-y-6 overflow-y-auto",onClick:m=>m.stopPropagation(),children:[t.jsxs("div",{className:"flex items-center justify-between",children:[t.jsx(mg,{name:o.service_name}),t.jsx("button",{onClick:()=>d(!1),className:"p-1 text-slate-400","data-testid":"drawer-close-btn",children:t.jsx(kt,{className:"w-4 h-4"})})]}),t.jsx(ug,{onNav:()=>d(!1)}),t.jsxs("div",{className:"px-3 text-[10px] font-mono text-slate-600",children:["NexPanel v",o.version||"…"]})]})}),'
DRAWER_NEW = 't.jsx(NPMobMenu,{open:r,onClose:()=>d(!1)}),'
HAM_LEFT = 't.jsx("button",{className:"lg:hidden p-1.5 rounded text-slate-300 hover:bg-white/10",onClick:()=>d(!0),"data-testid":"mobile-menu-btn",children:t.jsx(g3,{className:"w-5 h-5"})}),t.jsxs("div",{className:"lg:hidden flex items-center gap-2",children:[s.role==="admin"&&Le(s,"quick_tools")&&t.jsx(Z3,{}),s.role==="admin"&&Le(s,"mass_edit")&&t.jsx(I3,{})]}),'
LOGO_MOBILE_OLD = 'className:"hidden lg:flex items-center gap-2 mr-3","data-testid":"topbar-logo"'
LOGO_MOBILE_NEW = 'className:"flex items-center gap-2 mr-3 min-w-0","data-testid":"topbar-logo"'
LOGOUT_BTN = 't.jsx("button",{title:"Log out",onClick:()=>{l(),c("/")},className:"p-2 rounded text-slate-400 hover:text-rose-300 hover:bg-rose-500/10","data-testid":"logout-btn",children:t.jsx(b3,{className:"w-4 h-4"})})'

HAM_BTN = 't.jsx("button",{className:"lg:hidden shrink-0 rounded-md text-slate-100 hover:bg-white/10",onClick:()=>d(!r),"aria-expanded":!!r,"aria-label":"Menu","data-testid":"mobile-menu-btn",style:{width:48,height:48,minWidth:48,minHeight:48,display:"inline-flex",alignItems:"center",justifyContent:"center"},children:t.jsx(r?kt:g3,{style:{width:28,height:28}})})'
MOBILE_ACTIONS_WITH_HAM = 't.jsxs("div",{className:"lg:hidden flex items-center gap-1","data-testid":"topbar-mobile-actions",children:[s.role==="admin"&&Le(s,"quick_tools")&&t.jsx(Z3,{}),s.role==="admin"&&Le(s,"mass_edit")&&t.jsx(I3,{}),t.jsx("button",{className:"p-1.5 rounded text-slate-300 hover:bg-white/10",onClick:()=>d(!r),"aria-expanded":!!r,"data-testid":"mobile-menu-btn",children:t.jsx(r?kt:g3,{className:"w-5 h-5"})})]}),'
MOBILE_ACTIONS = 't.jsxs("div",{className:"lg:hidden flex items-center gap-1","data-testid":"topbar-mobile-actions",children:[s.role==="admin"&&Le(s,"quick_tools")&&t.jsx(Z3,{}),s.role==="admin"&&Le(s,"mass_edit")&&t.jsx(I3,{})]}),'
LOGO_THEN_URL = '"data-testid":"topbar-logo",children:[t.jsx("img",{src:"/favicon.svg",alt:"",className:"w-7 h-7"}),t.jsx("span",{className:"font-mono font-bold text-sm text-slate-100 tracking-tight truncate",children:o.service_name||"NexPanel"})]}),t.jsx("span",{className:"text-xs text-slate-500 hidden xl:block font-mono"'
LOGO_THEN_HAM = '"data-testid":"topbar-logo",children:[t.jsx("img",{src:"/favicon.svg",alt:"",className:"w-7 h-7"}),t.jsx("span",{className:"font-mono font-bold text-sm text-slate-100 tracking-tight truncate",children:o.service_name||"NexPanel"})]}),' + HAM_BTN + ',t.jsx("span",{className:"text-xs text-slate-500 hidden xl:block font-mono"'
STYLE_OLD = 'children:"@media (min-width:1024px){[data-testid=topbar]{padding-left:0;padding-right:0}[data-testid=topbar-inner]{max-width:1700px;margin:0 auto;padding-left:1.5rem;padding-right:1.5rem;box-sizing:border-box;width:100%}}"'
STYLE_MOBILE1 = 'children:"@media (min-width:1024px){[data-testid=topbar]{padding-left:0;padding-right:0}[data-testid=topbar-inner]{max-width:1700px;margin:0 auto;padding-left:1.5rem;padding-right:1.5rem;box-sizing:border-box;width:100%}}@media (max-width:1023px){[data-testid=topbar] [data-testid=topbar-quick-tools-btn],[data-testid=topbar] [data-testid=topbar-mass-edit-link]{height:32px;width:32px;padding:0;justify-content:center;font-size:0;gap:0}[data-testid=topbar] [data-testid=topbar-quick-tools-btn] svg:last-child{display:none}}"'
STYLE_NEW = 'children:"@media (min-width:1024px){[data-testid=topbar]{padding-left:0;padding-right:0}[data-testid=topbar-inner]{max-width:1700px;margin:0 auto;padding-left:1.5rem;padding-right:1.5rem;box-sizing:border-box;width:100%}}@media (max-width:1023px){[data-testid=topbar] [data-testid=topbar-quick-tools-btn],[data-testid=topbar] [data-testid=topbar-mass-edit-link]{height:32px;width:32px;padding:0;justify-content:center;font-size:0;gap:0}[data-testid=topbar] [data-testid=topbar-quick-tools-btn] svg:last-child{display:none}main{overflow-x:hidden}main>div{padding-left:16px;padding-right:16px;box-sizing:border-box}main table{display:block;overflow-x:auto;-webkit-overflow-scrolling:touch}}"'


def apply_mobile(src):
    """XUI-style mobile dropdown under the top bar, replacing the side drawer."""
    if MOB_MARK in src and 'aria-label":"Menu"' in src and "main{overflow-x:hidden}" in src:
        return src, False
    if MOB_MARK not in src:
        src = must_replace(src, "function $j(){", MOB_FN + "function $j(){", "mobile menu fn")
    if DRAWER_OLD in src:
        src = must_replace(src, DRAWER_OLD, DRAWER_NEW, "replace drawer")
    if LOGO_MOBILE_OLD in src:
        src = src.replace(LOGO_MOBILE_OLD, LOGO_MOBILE_NEW, 1)
    if 'className:"flex items-center gap-2 mr-3 min-w-0","data-testid":"topbar-logo"' in src:
        src = src.replace('className:"flex items-center gap-2 mr-3 min-w-0","data-testid":"topbar-logo"', 'className:"flex items-center gap-2 mr-1 min-w-0","data-testid":"topbar-logo"', 1)
    if HAM_LEFT in src:
        src = src.replace(HAM_LEFT, "", 1)
    if MOBILE_ACTIONS_WITH_HAM in src:
        src = src.replace(MOBILE_ACTIONS_WITH_HAM, MOBILE_ACTIONS, 1)
    if 'data-testid":"topbar-mobile-actions"' not in src and LOGOUT_BTN in src:
        src = must_replace(src, LOGOUT_BTN, MOBILE_ACTIONS + LOGOUT_BTN, "mobile actions")
    if LOGO_THEN_URL in src:
        src = must_replace(src, LOGO_THEN_URL, LOGO_THEN_HAM, "hamburger after logo")
    if STYLE_OLD in src:
        src = src.replace(STYLE_OLD, STYLE_NEW, 1)
    elif STYLE_MOBILE1 in src:
        src = src.replace(STYLE_MOBILE1, STYLE_NEW, 1)
    return src, True


def apply_nav(src):
    if MARK_NAV in src:
        return src, False
    src = must_replace(src, "function $j(){", NAV + "function $j(){", "layout fn")
    src = must_replace(src, '"hidden lg:flex w-60 shrink-0 flex-col justify-between bg-side border-r border-white/10 py-4 px-3 overflow-y-auto"', '"hidden"', "sidebar")
    src = must_replace(
        src,
        'children:[t.jsx("button",{className:"lg:hidden p-1.5 rounded text-slate-300 hover:bg-white/10",onClick:()=>d(!0)',
        'children:[t.jsxs("div",{className:"hidden lg:flex items-center gap-2 mr-3","data-testid":"topbar-logo",children:[t.jsx("img",{src:"/favicon.svg",alt:"",className:"w-7 h-7"}),t.jsx("span",{className:"font-mono font-bold text-sm text-slate-100 tracking-tight truncate",children:o.service_name||"NexPanel"})]}),t.jsx("button",{className:"lg:hidden p-1.5 rounded text-slate-300 hover:bg-white/10",onClick:()=>d(!0)',
        "logo",
    )
    src = must_replace(
        src,
        't.jsx(K3,{info:o}),s.role==="admin"&&Le(s,"updates")&&t.jsx(F3,{})',
        't.jsx(NPNav,{}),t.jsx(K3,{info:o}),s.role==="admin"&&Le(s,"updates")&&t.jsx(F3,{})',
        "mount",
    )
    src = wrap_header(src)
    src, _ = move_tools(src)
    src, _ = apply_mobile(src)
    return src, True


def apply_upgrades(src):
    changed = False
    for old, new in UPGRADES:
        if old in src:
            src = src.replace(old, new, 1)
            changed = True
    if LOGO_OLD in src:
        src = src.replace(LOGO_OLD, LOGO_NEW, 1)
        changed = True
    if 'data-testid":"topbar-inner"' not in src and HEADER_OPEN_OLD in src:
        src = wrap_header(src)
        changed = True
    src, tch = move_tools(src)
    changed = changed or tch
    src, mch = apply_mobile(src)
    changed = changed or mch
    return src, changed


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Apply the NexPanel Classic UI frontend patch.")
    p.add_argument("--version", action="version", version="NexPanel Classic UI " + __version__)
    p.add_argument(
        "--web-dir",
        default="/opt/nexpanel/web",
        help="NexPanel web root (default: /opt/nexpanel/web)",
    )
    return p.parse_args(argv)


def main(argv=None):
    global W
    W = parse_args(argv).web_dir
    html_path = f"{W}/index.html"
    if not os.path.isfile(html_path):
        fail(f"no index.html in {W}")
    html = open(html_path).read()
    m = re.search(r'/assets/(index-[^"]+?\.js)', html)
    if not m:
        fail("could not find the JS bundle in index.html")
    js_name = m.group(1)
    src = open(f"{W}/assets/{js_name}").read()

    src, up_new = apply_uptime(src)
    src, nav_new = apply_nav(src)
    src, upg = apply_upgrades(src)

    if not (up_new or nav_new or upg):
        print("already patched:", js_name)
        return

    ts = time.strftime("%Y%m%d-%H%M%S")
    new_name = patched_bundle_name(js_name)
    write_bundle(html, js_name, src, new_name, ts)
    bits = []
    if up_new:
        bits.append("uptime badge")
    if nav_new:
        bits.append("top nav")
    if upg:
        bits.append("header/nav/tools/mobile")
    print("patched (" + ", ".join(bits) + ") ->", new_name, "backups suffix", ts)


if __name__ == "__main__":
    main()
