#!/usr/bin/env python3
"""NexPanel Classic UI v1.1.0 — XUI-style menus and uptime badge for the NexPanel web UI.

Four independent features, each patched into the panel's compiled JavaScript bundle:
  status  Live Streams Status badge: XUI-style uptime (02h 31m 42s) coloured by restart
          count, "!" flag when there were restarts, click opens the restart history.
  nav     Desktop top menu (Dashboard, Content, Business, Access, System, Account) in
          the same max-w-[1700px] box as the page, Quick Tools + Mass Edit at the right
          end of the menu bar, logo and header aligned with the page title.
  mobile  XUI-style accordion menu under the top bar with a large (48 px) hamburger
          button right after the logo.
  theme   "Theme" section on the My Account page: full look presets (Default, Midnight
          Neon, X Classic, Tron,
          Blade Runner) that restyle
          backgrounds, sidebar, header, cards, buttons, inputs, tables and borders with CSS
          only (no external images; animation off
          with prefers-reduced-motion). Stored per browser (localStorage), applied before
          the first render. Frontend only.

Run as root on the NexPanel host, after every NexPanel update:
    sudo python3 nexpanel-classic-ui.py
    sudo python3 nexpanel-classic-ui.py --web-dir /opt/nexpanel/web

How it finds its anchors: NexPanel's bundle is minified and every build renames
functions and variables (Q4, uS, wa ...). This script never relies on those names.
It matches stable things — property names, data-testid / CSS class strings, route
paths, React Router's error-message strings and the JSX structure — with regular
expressions that *capture* whatever the minified identifiers are in this build, and
builds the patch from the captured names.

Safe by design: idempotent; each feature is applied only if all of its anchors are
found (a feature that does not match is skipped with a clear message, the others are
still applied); nothing is written unless something changes; index.html and the
current bundle are backed up as *.bak-<timestamp> first.
"""
__version__ = "1.1.0"

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ID = r"[\w$]+"  # a minified JavaScript identifier

# Markers that tell us a feature is already in the bundle: the current ones, plus the
# ones written by v1.0.0 and earlier (bundles patched by older versions count as patched).
MARKS = {
    "status": ("/*np-classicui:status*/", "/*np-uptime-badge*/"),
    "nav": ("/*np-classicui:nav*/", "/*np-topnav*/"),
    "mobile": ("/*np-classicui:mobile*/", "/*np-mobile-menu*/"),
    "theme": ("/*np-classicui:theme10*/",),
}
LABELS = {"status": "status badge (uptime)", "nav": "desktop top menu", "mobile": "mobile menu", "theme": "account theme picker"}
ORDER = ("status", "nav", "mobile", "theme")


class PatchError(Exception):
    """An anchor was not found / not unique: the feature cannot be applied to this build."""


def fail(msg):
    print("ERROR:", msg, file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------------------
# Small JavaScript helpers (no parser needed: we only match brackets)
# ---------------------------------------------------------------------------

_REGEX_PREV = set("(,=:[!&|?{};+-*%<>~^")


def match_close(src, i):
    """Index of the bracket closing the one at src[i], skipping strings, templates,
    comments and regex literals."""
    pairs = {"(": ")", "{": "}", "[": "]"}
    stack = []
    prev = ""
    n = len(src)
    while i < n:
        c = src[i]
        if c in "'\"":
            i += 1
            while src[i] != c:
                i += 2 if src[i] == "\\" else 1
            i += 1
            prev = c
            continue
        if c == "`":
            i += 1
            while src[i] != "`":
                if src[i] == "\\":
                    i += 2
                elif src[i] == "$" and src[i + 1] == "{":
                    i = match_close(src, i + 1) + 1
                else:
                    i += 1
            i += 1
            prev = c
            continue
        if c == "/" and src[i + 1:i + 2] == "/":
            i = src.find("\n", i)
            i = n if i < 0 else i
            continue
        if c == "/" and src[i + 1:i + 2] == "*":
            i = src.find("*/", i + 2) + 2
            continue
        if c == "/" and (prev == "" or prev in _REGEX_PREV):
            i += 1
            in_class = False
            while src[i] != "/" or in_class:
                if src[i] == "\\":
                    i += 1
                elif src[i] == "[":
                    in_class = True
                elif src[i] == "]":
                    in_class = False
                i += 1
            i += 1
            prev = "/"
            continue
        if c in pairs:
            stack.append(pairs[c])
        elif c in ")}]":
            if not stack or stack.pop() != c:
                raise PatchError("unbalanced brackets while scanning the bundle")
            if not stack:
                return i
        if not c.isspace():
            prev = c
        i += 1
    raise PatchError("unterminated bracket while scanning the bundle")


def sole(pattern, text, what, flags=0):
    """The one and only regex match of `pattern` in `text`, else PatchError."""
    ms = list(re.finditer(pattern, text, flags))
    if len(ms) != 1:
        raise PatchError(f"{what}: anchor not found or not unique (matches={len(ms)})")
    return ms[0]


def replace_once(text, old, new, what):
    if text.count(old) != 1:
        raise PatchError(f"{what}: anchor not found or not unique (count={text.count(old)})")
    return text.replace(old, new)


# ---------------------------------------------------------------------------
# Feature: status badge
# ---------------------------------------------------------------------------

# Rendering code. Everything it needs from the panel arrives through the NPc object, so
# none of its short local names can collide with the panel's minified names.
STATUS_JS = r'''/*np-classicui:status*/function NPStatusCtx(){return{j:@JSX@,badge:@BADGE@,level:@LEVEL@}}function NPStatusView(s,l,o,NPc){const NPj=NPc.j;if(l!=="online")return NPj.jsx(NPc.badge,{value:l,testid:`stream-status-${s.id}`});const d=NPc.level(s),u=Math.max(0,Math.floor((s._st&&s._st.uptime)||0)),p=a=>String(a).padStart(2,"0"),tx=`${p(Math.floor(u/3600))}h ${p(Math.floor(u%3600/60))}m ${p(u%60)}s`,col=["#16a34a","#d97706","#dc2626"][d],bad=!!(s.restarts||s.failures);return NPj.jsxs("button",{type:"button",onClick:()=>o(s),"data-level":d,"data-testid":`stream-status-btn-${s.id}`,className:"hover:opacity-80 transition-opacity",style:{display:"inline-flex",alignItems:"stretch",overflow:"hidden",borderRadius:4,fontFamily:"JetBrains Mono,monospace",fontSize:11,fontWeight:600,color:"#fff",lineHeight:1.2},title:`Online for ${tx}. Last ${s.online_hours||3} h: ${s.recent_restarts||0} restarts, ${s.recent_failures||0} failed connection attempts (${s.restarts||0} and ${s.failures||0} over the Restarts window). Click for the restart history`,children:[bad?NPj.jsx("span",{"data-testid":`stream-restarts-flag-${s.id}`,style:{background:"#f97316",padding:"3px 7px",display:"flex",alignItems:"center"},children:"!"}):null,NPj.jsx("span",{"data-testid":`stream-status-${s.id}`,style:{background:col,padding:"3px 8px",whiteSpace:"nowrap"},children:tx})]})}'''


def patch_status(src):
    """Replace the Live Streams "Status" cell renderer.

    Anchor: the only function that renders  data-testid=`stream-status-btn-${id}`  and
    takes the props {r, value, onOpen}. Captured: its name, the "online level" helper,
    the badge component and the JSX runtime object.
    """
    anchor = 'data-testid":`stream-status-btn-'
    if src.count(anchor) != 1:
        raise PatchError(f"anchor `stream-status-btn-` not found or not unique (count={src.count(anchor)})")
    pos = src.find(anchor)
    start = src.rfind("function ", 0, pos)
    head = re.compile(r"function (" + ID + r")\(\{r:(" + ID + r"),value:(" + ID + r"),onOpen:(" + ID + r")\}\)\{")
    m = head.match(src, start)
    if not m:
        raise PatchError("the cell renderer holding `stream-status-btn-` has an unexpected signature")
    name, r = m.group(1), m.group(2)
    end = match_close(src, m.end() - 1) + 1
    body = src[m.end():end]
    lv = re.search(r"\?(" + ID + r")\(" + re.escape(r) + r"\):0", body)
    bd = re.search(r"(" + ID + r")\.jsx\((" + ID + r"),\{value:", body)
    if not lv or not bd:
        raise PatchError("cannot find the online-level helper / badge component in the status cell")
    helpers = (STATUS_JS.replace("@JSX@", bd.group(1)).replace("@BADGE@", bd.group(2))
               .replace("@LEVEL@", lv.group(1)))
    new_fn = "function %s({r:NPr,value:NPv,onOpen:NPo}){return NPStatusView(NPr,NPv,NPo,NPStatusCtx())}" % name
    return src[:start] + helpers + new_fn + src[end:]


# ---------------------------------------------------------------------------
# Features: desktop top menu + mobile menu (both live in the layout component)
# ---------------------------------------------------------------------------

UI_HEAD_JS = r'''/*np-classicui:ui*/function NPCtx(){return{j:@JSX@,R:@REACT@,auth:@AUTH@,loc:@LOC@,nav:@NAVHOOK@,mods:@MODS@,adm:@ADM@,res:@RES@,modIcon:@MODICON@,logIcon:@LOGICON@,Link:@LINK@,perm:@PERM@,QT:@QT@,MASS:@MASS@}}function NPUI(P){return NPUI.c||(NPUI.c=NPUIMake(P))}function NPUIMake(P){const NPj=P.j,NPR=P.R,NPauth=P.auth,NPloc=P.loc,NPnav=P.nav,NPmods=P.mods,NPadm=P.adm,NPres=P.res,NPmodIcon=P.modIcon,NPlogIcon=P.logIcon,NPLink=P.Link,NPperm=P.perm,NPQT=P.QT,NPMASS=P.MASS,NPcx=(...a)=>a.filter(Boolean).join(" "),NPslug=v=>String(v).toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"");function NPmenu(u,mods){const base=u.role==="admin"?NPadm(u):NPres(u);let g=base.filter(e=>e[0]!=="Account");const acc=base.find(e=>e[0]==="Account");mods.length&&(g=[...g,["Modules",mods.map(d=>[`/m/${d.id}${d.path==="/"?"":d.path}`,d.label,NPmodIcon])]]);const ai=acc&&acc[1].length?acc[1].slice():[["/account","My Account",NPmodIcon]];ai.some(e=>e[0]==="#logout")||ai.push(["#logout","Log out",NPlogIcon]);return[...g,["Account",ai]]}'''

NAV_JS = r'''/*np-classicui:nav*/@NAV@'''
MOB_JS = r'''/*np-classicui:mobile*/@MOB@'''
UI_TAIL_JS = "return{Nav:@NAVREF@,Mob:@MOBREF@}}"

NAV_BODY = r'''function NPNav(){const{user:s,logout:lo}=NPauth(),loc=NPloc(),nv=NPnav(),[open,setOpen]=NPR.useState(null),[sb,setSb]=NPR.useState(null),ref=NPR.useRef(null),mods=NPmods(s),g=NPmenu(s,mods);NPR.useEffect(()=>{setOpen(null);setSb(null)},[loc.pathname,loc.search]);NPR.useEffect(()=>{const f=e=>{ref.current&&!ref.current.contains(e.target)&&(setOpen(null),setSb(null))},k=e=>{e.key==="Escape"&&(setOpen(null),setSb(null))};document.addEventListener("mousedown",f);document.addEventListener("keydown",k);return()=>{document.removeEventListener("mousedown",f);document.removeEventListener("keydown",k)}},[]);const isAct=p=>p==="#logout"?!1:p==="/"?loc.pathname==="/":loc.pathname===p||loc.pathname.startsWith(p+"/"),caret=NPj.jsx("svg",{width:10,height:10,viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:3,strokeLinecap:"round",strokeLinejoin:"round",style:{opacity:.7},children:NPj.jsx("path",{d:"m6 9 6 6 6-6"})}),right=NPj.jsx("svg",{width:12,height:12,viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:2.5,strokeLinecap:"round",strokeLinejoin:"round",children:NPj.jsx("path",{d:"m9 18 6-6-6-6"})}),row={display:"flex",alignItems:"center",gap:10,height:32,padding:"0 10px",borderRadius:6,fontSize:12.5,whiteSpace:"nowrap",width:"100%",textAlign:"left"},panel={position:"absolute",minWidth:230,padding:6,zIndex:60,boxShadow:"0 12px 32px rgba(0,0,0,.55)"};return NPj.jsx("div",{className:"hidden lg:block bg-side border-b border-white/10","data-testid":"topnav",style:{position:"relative",zIndex:45},children:NPj.jsxs("div",{ref,className:"max-w-[1700px] mx-auto p-3 sm:p-5 lg:p-6",style:{display:"flex",alignItems:"center",justifyContent:"space-between",gap:8,height:42,paddingTop:0,paddingBottom:0},children:[NPj.jsx("div",{style:{display:"flex",alignItems:"center",gap:2,minWidth:0},children:g.map(([nm,items],ni)=>{const Ic=items[0][2],isOpen=open===nm,act=items.some(i=>isAct(i[0])),label=nm==="Overview"?"Dashboard":nm,tid=NPslug(nm);return NPj.jsxs("div",{style:{position:"relative"},children:[NPj.jsxs("button",{type:"button","data-testid":`topnav-${tid}`,"aria-expanded":isOpen,onClick:()=>{setOpen(isOpen?null:nm);setSb(null)},onMouseEnter:()=>{open&&open!==nm&&(setOpen(nm),setSb(null))},className:NPcx("hover:bg-white/5",isOpen||act?"text-blue-300":"text-slate-300"),style:{display:"flex",alignItems:"center",gap:7,height:32,padding:ni===0?"0 12px 0 0":"0 12px",borderRadius:6,fontSize:13,fontWeight:500,background:isOpen?"rgba(255,255,255,.06)":void 0},children:[NPj.jsx(Ic,{className:"w-4 h-4"}),label,caret]}),isOpen&&NPj.jsx("div",{className:"bg-side border border-white/10 rounded-lg",style:{...panel,top:38,left:nm==="Account"?"auto":0,right:nm==="Account"?0:"auto"},"data-testid":`topnav-menu-${tid}`,children:items.map(([p,lb,I2,subs])=>{if(p==="#logout")return NPj.jsxs("button",{type:"button","data-testid":"topnav-logout",onClick:()=>{lo();nv("/")},className:"text-slate-300 hover:text-rose-300 hover:bg-rose-500/10",style:row,onMouseEnter:()=>setSb(null),children:[NPj.jsx(I2,{className:"w-4 h-4"}),lb]},p);const has=subs&&subs.length,a=isAct(p);return NPj.jsxs("div",{style:{position:"relative"},onMouseEnter:()=>setSb(has?p:null),children:[NPj.jsxs("div",{style:{display:"flex",alignItems:"center"},children:[NPj.jsxs(NPLink,{to:p,"data-testid":`topnav-item-${NPslug(lb)}`,className:NPcx("hover:bg-white/5",a?"text-blue-300":"text-slate-300"),style:{...row,flex:1,minWidth:0},children:[NPj.jsx(I2,{className:"w-4 h-4"}),lb]}),has?NPj.jsx("button",{type:"button","aria-label":"Show the options",onClick:()=>setSb(sb===p?null:p),className:"text-slate-500 hover:text-slate-100",style:{position:"absolute",right:6,top:0,height:32,width:22,display:"flex",alignItems:"center",justifyContent:"center"},children:right}):null]}),has&&sb===p?NPj.jsx("div",{className:"bg-side border border-white/10 rounded-lg",style:{...panel,top:-7,left:"100%",marginLeft:-2,minWidth:210},"data-testid":`topnav-sub-${NPslug(lb)}`,children:subs.map(([sl,sp])=>NPj.jsx(NPLink,{to:sp,className:"text-slate-300 hover:text-slate-100 hover:bg-white/5",style:{...row,height:30,fontSize:12},children:sl},sp))}):null]},p)})})]},nm)})}),NPj.jsxs("div",{"data-testid":"topnav-tools",style:{display:"flex",alignItems:"center",gap:8,flexShrink:0,marginLeft:"auto"},children:[NPj.jsx("style",{children:"@media (min-width:1024px){[data-testid=topnav-tools] [data-testid=quick-tools-menu]{left:auto!important;right:0!important}[data-testid=topnav-tools] [data-testid=topbar-quick-tools-btn],[data-testid=topnav-tools] [data-testid=topbar-mass-edit-link]{height:28px;padding-left:10px;padding-right:10px}}"}),s.role==="admin"&&NPperm(s,"quick_tools")&&NPj.jsx(NPQT,{}),s.role==="admin"&&NPperm(s,"mass_edit")&&NPj.jsx(NPMASS,{})]})]})})}'''
MOB_BODY = r'''function NPMobMenu({open:s,onClose:l}){const{user:o,logout:lo}=NPauth(),nv=NPnav(),loc=NPloc(),[sec,setSec]=NPR.useState(null),[sub,setSub]=NPR.useState(null),mods=NPmods(o),g=NPmenu(o,mods);NPR.useEffect(()=>{setSec(null);setSub(null)},[s,loc.pathname,loc.search]);NPR.useEffect(()=>{l()},[loc.pathname,loc.search]);if(!s)return null;const go=p=>{p==="#logout"?(lo(),nv("/")):null,l()},isAct=p=>p==="#logout"?!1:p==="/"?loc.pathname==="/":loc.pathname===p||loc.pathname.startsWith(p+"/"),chev=op=>NPj.jsx("svg",{width:14,height:14,viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:2.5,strokeLinecap:"round",strokeLinejoin:"round",style:{marginLeft:"auto",flexShrink:0,transition:"transform .15s",transform:op?"rotate(180deg)":void 0},children:NPj.jsx("path",{d:"m6 9 6 6 6-6"})}),st={display:"flex",alignItems:"center",gap:12,width:"100%",textAlign:"left",borderBottom:"1px solid rgba(255,255,255,.06)"};return NPj.jsxs("div",{className:"lg:hidden","data-testid":"mobile-menu",children:[NPj.jsx("div",{"data-testid":"mobile-menu-backdrop",onClick:l,style:{position:"fixed",top:56,left:0,right:0,bottom:0,background:"rgba(0,0,0,.55)",zIndex:44}}),NPj.jsx("div",{className:"bg-side border-b border-white/10",style:{position:"fixed",top:56,left:0,right:0,zIndex:45,maxHeight:"calc(100vh - 56px)",overflowY:"auto",WebkitOverflowScrolling:"touch",boxShadow:"0 16px 32px rgba(0,0,0,.45)"},children:g.flatMap(([nm,items])=>{if(nm==="Overview")return items.map(([p,lb,I2])=>NPj.jsxs(NPLink,{to:p,onClick:()=>go(p),"data-testid":`mobile-link-${NPslug(lb)}`,style:{...st,height:48,padding:"0 16px",color:isAct(p)?"#93c5fd":"#e2e8f0",fontSize:14,fontWeight:500},children:[NPj.jsx(I2,{className:"w-4 h-4"}),lb]},p));const label=nm,Ic=items[0][2],open=sec===nm;return[NPj.jsxs("div",{children:[NPj.jsxs("button",{type:"button",onClick:()=>setSec(open?null:nm),"data-testid":`mobile-sec-${NPslug(label)}`,"aria-expanded":!!open,style:{...st,height:48,padding:"0 16px",color:open||items.some(it=>isAct(it[0]))?"#93c5fd":"#e2e8f0",fontSize:14,fontWeight:500,background:open?"rgba(255,255,255,.04)":"transparent"},children:[NPj.jsx(Ic,{className:"w-4 h-4"}),label,chev(open)]}),open&&NPj.jsx("div",{"data-testid":`mobile-acc-${NPslug(label)}`,style:{background:"rgba(0,0,0,.22)"},children:items.map(([p,lb,I2,subs])=>{const has=subs&&subs.length,so=sub===p;if(p==="#logout")return NPj.jsxs("button",{type:"button",onClick:()=>go(p),"data-testid":"mobile-logout",style:{...st,height:42,padding:"0 16px 0 44px",color:"#fda4af",fontSize:13,borderBottom:"1px solid rgba(255,255,255,.04)"},children:[NPj.jsx(I2,{className:"w-4 h-4"}),lb]},p);if(!has)return NPj.jsxs(NPLink,{to:p,onClick:()=>go(p),"data-testid":`mobile-link-${NPslug(lb)}`,style:{...st,height:42,padding:"0 16px 0 44px",color:isAct(p)?"#93c5fd":"#cbd5e1",fontSize:13,borderBottom:"1px solid rgba(255,255,255,.04)"},children:[NPj.jsx(I2,{className:"w-4 h-4"}),lb]},p);return NPj.jsxs("div",{children:[NPj.jsxs("div",{style:{display:"flex",alignItems:"center",borderBottom:"1px solid rgba(255,255,255,.04)"},children:[NPj.jsxs(NPLink,{to:p,onClick:()=>go(p),"data-testid":`mobile-link-${NPslug(lb)}`,style:{display:"flex",alignItems:"center",gap:12,height:42,padding:"0 8px 0 44px",flex:1,color:isAct(p)?"#93c5fd":"#cbd5e1",fontSize:13},children:[NPj.jsx(I2,{className:"w-4 h-4"}),lb]}),NPj.jsx("button",{type:"button",onClick:()=>setSub(so?null:p),"aria-label":"Show the options","data-testid":`mobile-subtoggle-${NPslug(lb)}`,style:{height:42,width:44,display:"flex",alignItems:"center",justifyContent:"center",color:"#94a3b8"},children:chev(so)})]}),so&&NPj.jsx("div",{"data-testid":`mobile-sub-${NPslug(lb)}`,style:{background:"rgba(0,0,0,.18)",padding:"4px 0 8px"},children:subs.map(([sl,sp])=>NPj.jsx(NPLink,{to:sp,onClick:()=>go(sp),"data-testid":`mobile-sublink-${NPslug(sl)}`,style:{display:"block",padding:"8px 16px 8px 72px",color:"#94a3b8",fontSize:12.5},children:sl},sp))})]},p)})})]},nm)]})})]})}'''

CSS_DESKTOP = "@media (min-width:1024px){[data-testid=topbar]{padding-left:0;padding-right:0}[data-testid=topbar-inner]{max-width:1700px;margin:0 auto;padding-left:1.5rem;padding-right:1.5rem;box-sizing:border-box;width:100%}}"
CSS_MOBILE = "@media (max-width:1023px){[data-testid=topbar] [data-testid=topbar-quick-tools-btn],[data-testid=topbar] [data-testid=topbar-mass-edit-link]{height:32px;width:32px;padding:0;justify-content:center;font-size:0;gap:0}[data-testid=topbar] [data-testid=topbar-quick-tools-btn] svg:last-child{display:none}main{overflow-x:hidden}main>div{padding-left:16px;padding-right:16px;box-sizing:border-box}main table{display:block;overflow-x:auto;-webkit-overflow-scrolling:touch}}"
# The 48 px hamburger sets its own inline display, which beats Tailwind's lg:hidden: hide it explicitly on desktop.
CSS_HAM_DESKTOP = "@media (min-width:1024px){[data-testid=mobile-menu-btn]{display:none!important}}"


def find_layout(src):
    """Locate the app-layout component: the one rendering the sidebar
    (class string "hidden lg:flex w-60 shrink-0 ...") around the routed <Outlet/>."""
    anchor = 'className:"hidden lg:flex w-60 shrink-0 flex-col justify-between bg-side border-r border-white/10 py-4 px-3 overflow-y-auto"'
    if src.count(anchor) != 1:
        raise PatchError(f"layout: sidebar anchor not found or not unique (count={src.count(anchor)})")
    pos = src.find(anchor)
    start = src.rfind("function ", 0, pos)
    head = re.compile(
        r"function (" + ID + r")\(\)\{const\{user:(" + ID + r"),logout:(" + ID + r"),info:(" + ID + r")\}=(" + ID +
        r")\(\),\[(" + ID + r"),(" + ID + r")\]=(" + ID + r")\.useState\(!1\),(" + ID + r")=(" + ID +
        r")\(\);return (" + ID + r")\.jsxs\(\"div\",\{className:\"flex h-full\",children:\[")
    m = head.match(src, start)
    if not m:
        raise PatchError("layout: the component head (user/logout/info hooks, menu state) is not recognised")
    end = match_close(src, src.find("{", start + len("function " + m.group(1) + "()"))) + 1
    caps = dict(zip(("name", "S", "L", "O", "auth", "R", "D", "react", "C", "navhook", "J"), m.groups()))
    return start, end, m, caps


def collect_context(src, L, caps):
    """Identifiers the new components need from the rest of the bundle."""
    S, J = caps["S"], caps["J"]
    c = dict(caps)
    # React Router's useLocation, found through its (stable) error message.
    m = sole(r"function (" + ID + r")\(\)\{return " + ID + r"\(" + ID +
             r"\(\),\"useLocation\(\) may be used only in the context of a <Router> component\.\"\)", src,
             "useLocation")
    c["loc"] = m.group(1)
    # Menu data: the sidebar <nav> builds its groups from the user's role.
    m = sole(r"const\{user:(" + ID + r")\}=(" + ID + r")\(\),(" + ID + r")=(" + ID + r")\(\1\),(" + ID + r")=\1\.role===\"admin\"\?(" + ID +
             r")\(\1\):(" + ID + r")\(\1\);return \3\.length&&\5\.push\(\[\"Modules\",\3\.map\((" + ID +
             r")=>\[`/m/\$\{\8\.id\}\$\{\8\.path===\"/\"\?\"\":\8\.path\}`,\8\.label,(" + ID + r")\]\)\]\),", src,
             "sidebar menu data")
    c["mods"], c["adm"], c["res"], c["modIcon"] = m.group(4), m.group(6), m.group(7), m.group(9)
    # <Link> used by NavLink (anchor: the "aria-current" prop it receives).
    m = sole(r"\.createElement\((" + ID + r"),\{\.\.\." + ID + r",\"aria-current\":" + ID + r",className:" + ID + r",ref:", src,
             "router <Link>")
    c["Link"] = m.group(1)
    # Header: logout icon, Quick Tools / Mass Edit components, permission helper, menu icons.
    m = sole(r'"data-testid":"logout-btn",children:' + re.escape(J) + r"\.jsx\((" + ID + r'),\{className:"w-4 h-4"\}\)', L,
             "logout icon")
    c["logIcon"] = m.group(1)
    qs = re.escape(S)
    m = sole(re.escape(S) + r'\.role==="admin"&&(' + ID + r")\(" + qs + r',"quick_tools"\)&&' + re.escape(J) +
             r"\.jsx\((" + ID + r"),\{\}\),(" + qs + r'\.role==="admin"&&' + ID + r"\(" + qs + r',"mass_edit"\)&&' +
             re.escape(J) + r"\.jsx\((" + ID + r"),\{\}\))", L, "Quick Tools / Mass Edit buttons")
    c["perm"], c["QT"], c["MASS"] = m.group(1), m.group(2), m.group(4)
    return c


def build_layout(L, caps, nav, mobile):
    """Return the patched layout text for the requested features. Raises PatchError."""
    S, L_, O, R, D, J = caps["S"], caps["L"], caps["O"], caps["R"], caps["D"], caps["J"]
    qS = re.escape(S)
    qJ = re.escape(J)

    # -- header wrapper (shared) -------------------------------------------------------
    old_open = J + '.jsxs("header",{className:"sticky top-0 z-40 h-14 bg-base/90 backdrop-blur-md border-b border-white/10 px-3 sm:px-4 flex items-center justify-between gap-2",children:['
    css = (CSS_DESKTOP if nav else "") + (CSS_MOBILE + CSS_HAM_DESKTOP if mobile else "")
    new_open = (J + '.jsxs("header",{className:"sticky top-0 z-40 h-14 bg-base/90 backdrop-blur-md border-b border-white/10 px-3 sm:px-4","data-testid":"topbar",children:[' +
                J + '.jsx("style",{children:' + _js_str(css) + '}),' + J +
                '.jsxs("div",{"data-testid":"topbar-inner",style:{display:"flex",alignItems:"center",justifyContent:"space-between",gap:8,height:"100%",width:"100%",minWidth:0},children:[')
    L = replace_once(L, old_open, new_open, "header")

    m = sole(r'("data-testid":"logout-btn",children:' + qJ + r"\.jsx\(" + ID + r',\{className:"w-4 h-4"\}\)\}\)\]\}\)\]\}\)),(' +
             qJ + r"\.jsx\(" + ID + r",\{info:" + re.escape(O) + r"\}\))", L, "header end / info bar")
    mount = (J + ".jsx(NPK.Nav,{}),") if nav else ""
    L = L[:m.start()] + m.group(1) + "]})," + mount + m.group(2) + L[m.end():]

    # -- left part of the header: logo, hamburger, tools ----------------------------------
    left = re.compile(
        r"(" + qJ + r'\.jsxs\("div",\{className:"flex items-center gap-2 sm:gap-3 min-w-0",children:\[)'
        r"(" + qJ + r'\.jsx\("button",\{className:"lg:hidden p-1\.5 rounded text-slate-300 hover:bg-white/10",onClick:\(\)=>' + re.escape(D) +
        r'\(!0\),"data-testid":"mobile-menu-btn",children:' + qJ + r"\.jsx\((" + ID + r'),\{className:"w-5 h-5"\}\)\}\)),'
        r"(" + qS + r'\.role==="admin"&&' + ID + r"\(" + qS + r',"quick_tools"\)&&' + qJ + r"\.jsx\(" + ID + r",\{\}\),"
        + qS + r'\.role==="admin"&&' + ID + r"\(" + qS + r',"mass_edit"\)&&' + qJ + r"\.jsx\(" + ID + r",\{\}\)),"
        r"(" + qJ + r'\.jsx\("span",\{className:"text-xs text-slate-500 hidden xl:block font-mono")')
    m = sole(left.pattern, L, "header left part (menu button, Quick Tools, Mass Edit)")
    opener, ham_old, ham_icon, tools, tail = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
    if mobile:
        logo_cls = "flex items-center gap-2 mr-1 min-w-0" if nav else "lg:hidden flex items-center gap-2 mr-1 min-w-0"
    else:
        logo_cls = "hidden lg:flex items-center gap-2 mr-3"
    logo = (J + '.jsxs("div",{className:"' + logo_cls + '","data-testid":"topbar-logo",children:[' + J +
            '.jsx("img",{src:"/favicon.svg",alt:"",className:"w-7 h-7"}),' + J +
            '.jsx("span",{className:"font-mono font-bold text-sm text-slate-100 tracking-tight truncate",children:' + O + '.service_name||"NexPanel"})]})')
    if mobile:
        x_icon = caps.get("xIcon")
        if not x_icon:
            raise PatchError("mobile menu: close (X) icon not found")
        ham = (J + '.jsx("button",{className:"lg:hidden shrink-0 rounded-md text-slate-100 hover:bg-white/10",onClick:()=>' + D + '(!' + R +
               '),"aria-expanded":!!' + R + ',"aria-label":"Menu","data-testid":"mobile-menu-btn",style:{width:48,height:48,minWidth:48,minHeight:48,display:"inline-flex",alignItems:"center",justifyContent:"center"},children:' +
               J + ".jsx(" + R + "?" + x_icon + ":" + ham_icon + ",{style:{width:28,height:28}})})")
    else:
        ham = ham_old
    if nav and not mobile:
        tools_new = J + '.jsxs("div",{className:"lg:hidden flex items-center gap-2",children:[' + tools + "]}),"
    elif mobile:
        tools_new = ""
    else:
        tools_new = tools + ","
    L = L[:m.start()] + opener + (logo + "," if (nav or mobile) else "") + ham + "," + tools_new + tail + L[m.end():]

    if mobile:
        old = J + '.jsx("button",{title:"Log out",'
        cls = "lg:hidden flex items-center gap-1" if nav else "flex items-center gap-1"
        actions = (J + '.jsxs("div",{className:"' + cls + '","data-testid":"topbar-mobile-actions",children:[' + tools + "]}),")
        L = replace_once(L, old, actions + old, "header right part (log out button)")

    # -- desktop: hide the sidebar ----------------------------------------------------------
    if nav:
        L = replace_once(L, 'className:"hidden lg:flex w-60 shrink-0 flex-col justify-between bg-side border-r border-white/10 py-4 px-3 overflow-y-auto"',
                         'className:"hidden"', "sidebar")

    # -- mobile: the slide-in drawer becomes the accordion menu --------------------------------
    if mobile:
        m = sole(re.escape(R) + r"&&" + qJ + r'\.jsx\("div",\{className:"lg:hidden fixed inset-0 z-50 bg-black/70 backdrop-blur-md"', L,
                 "mobile drawer")
        p = L.find("(", m.start())
        e = match_close(L, p) + 1
        if L[e:e + 1] != ",":
            raise PatchError("mobile drawer: unexpected end of the drawer element")
        L = L[:m.start()] + J + ".jsx(NPK.Mob,{open:" + R + ",onClose:()=>" + D + "(!1)})" + L[e:]

    # -- make the helpers reachable inside the component ----------------------------------------
    ret = ";return " + J + '.jsxs("div",{className:"flex h-full",children:['
    L = replace_once(L, ret, ";const NPK=NPUI(NPCtx())" + ret, "layout body")
    return L


def _js_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def patch_layout(src, want):
    """Apply `want` ⊆ {nav, mobile} to the layout. Returns (new_src, applied, skipped{feature: reason})."""
    start, end, m, caps = find_layout(src)
    L = src[start:end]
    caps = collect_context(src, L, caps)
    # the (X) icon of the existing drawer's close button, reused by the new hamburger
    mx = re.search(r'"data-testid":"drawer-close-btn",children:' + re.escape(caps["J"]) + r"\.jsx\((" + ID + r'),\{className:"w-4 h-4"\}\)', L)
    caps["xIcon"] = mx.group(1) if mx else None

    ok, skipped = [], {}
    for f in want:  # test each feature alone first, to report precisely what is broken
        try:
            build_layout(L, dict(caps), f == "nav", f == "mobile")
            ok.append(f)
        except PatchError as e:
            skipped[f] = str(e)
    if not ok:
        return src, [], skipped
    use_nav, use_mob = "nav" in ok, "mobile" in ok
    try:
        newL = build_layout(L, dict(caps), use_nav, use_mob)
    except PatchError as e:  # features worked alone but not together
        for f in ok:
            skipped[f] = "conflict between features: " + str(e)
        return src, [], skipped

    parts = [UI_HEAD_JS]
    parts.append(NAV_JS.replace("@NAV@", NAV_BODY) if use_nav else "")
    parts.append(MOB_JS.replace("@MOB@", MOB_BODY) if use_mob else "")
    parts.append(UI_TAIL_JS.replace("@NAVREF@", "NPNav" if use_nav else "null").replace("@MOBREF@", "NPMobMenu" if use_mob else "null"))
    block = "".join(parts)
    for k, key in (("JSX", "J"), ("REACT", "react"), ("AUTH", "auth"), ("LOC", "loc"), ("NAVHOOK", "navhook"), ("MODS", "mods"), ("ADM", "adm"),
                   ("RES", "res"), ("MODICON", "modIcon"), ("LOGICON", "logIcon"), ("LINK", "Link"), ("PERM", "perm"), ("QT", "QT"), ("MASS", "MASS")):
        block = block.replace("@" + k + "@", caps[key])
    return src[:start] + block + newL + src[end:], ok, skipped


# ---------------------------------------------------------------------------
# Theme picker (My Account page)
# ---------------------------------------------------------------------------

THEME_JS = r"""/*np-classicui:theme10*/(function(){try{var K="np-theme",D=document,R=D.documentElement,T=[["default", "Default", "#0f172a", "#3b82f6"], ["neon", "Midnight Neon", "#05060f", "#22d3ee"], ["xui", "X Classic", "#2b3a4a", "#1abc9c"], ["tron", "Tron", "#02060a", "#5ef2ff"], ["bladerunner", "Blade Runner", "#1a0f14", "#ff3fa4"]],css=":root[data-theme=\"neon\"]{--color-base:#05060f;--color-side:#070915e6;--color-surface:#0a0d1fcc;--color-blue-300:oklch(80.9% 0.102 200);--color-blue-400:oklch(70.7% 0.136 200);--color-blue-500:oklch(62.3% 0.170 200);--color-blue-600:oklch(54.6% 0.187 200);--color-blue-700:oklch(48.8% 0.187 200);--color-slate-50:oklch(98.4% 0.03 265);--color-slate-100:oklch(96.8% 0.03 265);--color-slate-200:oklch(92.9% 0.03 265);--color-slate-300:oklch(86.9% 0.03 265);--color-slate-400:oklch(70.4% 0.03 265);--color-slate-500:oklch(55.4% 0.03 265);--color-slate-600:oklch(44.6% 0.03 265);--color-slate-700:oklch(37.2% 0.03 265);--color-slate-800:oklch(27.9% 0.03 265);--color-slate-900:oklch(20.8% 0.03 265);}:root[data-theme=\"neon\"] body{background:radial-gradient(ellipse at center,transparent 50%,rgba(0,0,0,.6)) fixed,url(\"data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20width%3D%22700%22%20height%3D%22700%22%3E%3Ccircle%20cx%3D%22317%22%20cy%3D%22392%22%20r%3D%220.8%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.41%22/%3E%3Ccircle%20cx%3D%22599%22%20cy%3D%22133%22%20r%3D%221.1%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.42%22/%3E%3Ccircle%20cx%3D%22430%22%20cy%3D%22130%22%20r%3D%220.8%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.36%22/%3E%3Ccircle%20cx%3D%2263%22%20cy%3D%22567%22%20r%3D%221.1%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.47%22/%3E%3Ccircle%20cx%3D%22417%22%20cy%3D%22277%22%20r%3D%220.8%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.48%22/%3E%3Ccircle%20cx%3D%22431%22%20cy%3D%22110%22%20r%3D%220.6%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.54%22/%3E%3Ccircle%20cx%3D%2244%22%20cy%3D%2225%22%20r%3D%220.6%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.46%22/%3E%3Ccircle%20cx%3D%22545%22%20cy%3D%22228%22%20r%3D%221.1%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.54%22/%3E%3Ccircle%20cx%3D%22363%22%20cy%3D%22448%22%20r%3D%220.8%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.25%22/%3E%3Ccircle%20cx%3D%2259%22%20cy%3D%22458%22%20r%3D%220.8%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.60%22/%3E%3Ccircle%20cx%3D%22697%22%20cy%3D%22588%22%20r%3D%221.1%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.34%22/%3E%3Ccircle%20cx%3D%22531%22%20cy%3D%22359%22%20r%3D%220.6%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.27%22/%3E%3Ccircle%20cx%3D%22536%22%20cy%3D%22280%22%20r%3D%220.8%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.39%22/%3E%3Ccircle%20cx%3D%22671%22%20cy%3D%22593%22%20r%3D%220.6%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.32%22/%3E%3Ccircle%20cx%3D%22649%22%20cy%3D%2237%22%20r%3D%220.8%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.59%22/%3E%3Ccircle%20cx%3D%22278%22%20cy%3D%2251%22%20r%3D%221.1%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.32%22/%3E%3Ccircle%20cx%3D%22472%22%20cy%3D%22236%22%20r%3D%220.8%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.37%22/%3E%3Ccircle%20cx%3D%22675%22%20cy%3D%22531%22%20r%3D%220.6%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.30%22/%3E%3Ccircle%20cx%3D%22495%22%20cy%3D%228%22%20r%3D%220.8%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.53%22/%3E%3Ccircle%20cx%3D%22124%22%20cy%3D%22392%22%20r%3D%220.8%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.43%22/%3E%3Ccircle%20cx%3D%22690%22%20cy%3D%22539%22%20r%3D%220.8%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.48%22/%3E%3Ccircle%20cx%3D%2282%22%20cy%3D%22295%22%20r%3D%220.6%22%20fill%3D%22%23dbeafe%22%20fill-opacity%3D%220.25%22/%3E%3C/svg%3E\") 0 0/700px 700px fixed,radial-gradient(ellipse at 50% -10%,#0d1640 0,transparent 60%) fixed,linear-gradient(to bottom,#03040c,#060a1e 60%,#02030a) fixed;color:#cbd5e1}:root[data-theme=\"neon\"] header.sticky{background:#070915e6!important;border-color:rgba(34,211,238,.22)!important;backdrop-filter:blur(8px)}:root[data-theme=\"neon\"] aside{background:#070915e6!important;border-color:rgba(34,211,238,.22)!important}:root[data-theme=\"neon\"] .bg-surface,:root[data-theme=\"neon\"] [class*='rounded-xl'][class*='border']{background:rgba(10,13,31,.82)!important;border-color:rgba(34,211,238,.22)!important;border-radius:14px!important;box-shadow:0 0 0 1px rgba(232,121,249,.10),0 0 24px rgba(34,211,238,.08);}:root[data-theme=\"neon\"] [class*='border-white'],:root[data-theme=\"neon\"] [class*='border-slate']{border-color:rgba(34,211,238,.22)!important}:root[data-theme=\"neon\"] button[class*='bg-blue-'],:root[data-theme=\"neon\"] a[class*='bg-blue-']{background:linear-gradient(90deg,#06b6d4,#d946ef)!important;border-radius:10px!important;box-shadow:0 0 14px rgba(34,211,238,.55),0 0 22px rgba(217,70,239,.35);color:#fff!important;border:0}:root[data-theme=\"neon\"] button[class*='bg-blue-']:hover{filter:brightness(1.15)}:root[data-theme=\"neon\"] input,:root[data-theme=\"neon\"] select,:root[data-theme=\"neon\"] textarea{background:rgba(3,5,14,.85)!important;border-color:rgba(34,211,238,.22)!important;border-radius:10px!important;color:#e2e8f0!important}:root[data-theme=\"neon\"] thead{background:rgba(34,211,238,.06)!important}:root[data-theme=\"neon\"] tbody tr:hover{background:rgba(217,70,239,.08)!important}:root[data-theme=\"neon\"] body::before,:root[data-theme=\"neon\"] body::after{content:'';position:fixed;inset:-25%;z-index:-1;pointer-events:none;will-change:transform,opacity;filter:blur(40px)}:root[data-theme=\"neon\"] body::before{background:radial-gradient(45% 9% at 35% 30%,rgba(34,211,238,.55),transparent 70%),radial-gradient(38% 8% at 68% 38%,rgba(139,92,246,.45),transparent 70%),radial-gradient(30% 6% at 50% 62%,rgba(34,211,238,.25),transparent 70%);transform:rotate(-12deg) translate3d(-4%,0,0);animation:npAuroraA 48s ease-in-out infinite alternate}:root[data-theme=\"neon\"] body::after{background:radial-gradient(40% 7% at 55% 44%,rgba(217,70,239,.45),transparent 70%),radial-gradient(32% 6% at 30% 52%,rgba(167,139,250,.30),transparent 70%);transform:rotate(8deg) translate3d(3%,0,0);opacity:.7;animation:npAuroraB 36s ease-in-out infinite alternate}@keyframes npAuroraA{to{transform:rotate(-6deg) translate3d(5%,-3%,0)}}@keyframes npAuroraB{to{transform:rotate(3deg) translate3d(-4%,2%,0);opacity:1}}:root[data-theme=\"xui\"]{--color-base:#212c37;--color-side:#1a232c;--color-surface:#2b3846;--color-blue-300:oklch(80.9% 0.078 175);--color-blue-400:oklch(70.7% 0.104 175);--color-blue-500:oklch(62.3% 0.130 175);--color-blue-600:oklch(54.6% 0.143 175);--color-blue-700:oklch(48.8% 0.143 175);--color-slate-50:oklch(98.4% 0.03 235);--color-slate-100:oklch(96.8% 0.03 235);--color-slate-200:oklch(92.9% 0.03 235);--color-slate-300:oklch(86.9% 0.03 235);--color-slate-400:oklch(70.4% 0.03 235);--color-slate-500:oklch(55.4% 0.03 235);--color-slate-600:oklch(44.6% 0.03 235);--color-slate-700:oklch(37.2% 0.03 235);--color-slate-800:oklch(27.9% 0.03 235);--color-slate-900:oklch(20.8% 0.03 235);}:root[data-theme=\"xui\"] body{background:#212c37;color:#cbd5e1}:root[data-theme=\"xui\"] header.sticky{background:#1a232c!important;border-color:#3a4a5a!important;backdrop-filter:blur(8px)}:root[data-theme=\"xui\"] aside{background:#1a232c!important;border-color:#3a4a5a!important}:root[data-theme=\"xui\"] .bg-surface,:root[data-theme=\"xui\"] [class*='rounded-xl'][class*='border']{background:#2b3846!important;border-color:#3a4a5a!important;border-radius:3px!important;box-shadow:0 1px 2px rgba(0,0,0,.3);}:root[data-theme=\"xui\"] [class*='border-white'],:root[data-theme=\"xui\"] [class*='border-slate']{border-color:#3a4a5a!important}:root[data-theme=\"xui\"] button[class*='bg-blue-'],:root[data-theme=\"xui\"] a[class*='bg-blue-']{background:#1abc9c!important;border-radius:3px!important;box-shadow:none;color:#fff!important;border:0}:root[data-theme=\"xui\"] button[class*='bg-blue-']:hover{filter:brightness(1.15)}:root[data-theme=\"xui\"] input,:root[data-theme=\"xui\"] select,:root[data-theme=\"xui\"] textarea{background:#222d38!important;border-color:#3a4a5a!important;border-radius:3px!important;color:#e2e8f0!important}:root[data-theme=\"xui\"] thead{background:#33424f!important}:root[data-theme=\"xui\"] tbody tr:hover{background:#324150!important}:root[data-theme=\"tron\"]{--color-base:#010307;--color-side:rgba(2,8,14,.92);--color-surface:rgba(4,12,20,.78);--color-blue-300:oklch(80.9% 0.090 205);--color-blue-400:oklch(70.7% 0.120 205);--color-blue-500:oklch(62.3% 0.150 205);--color-blue-600:oklch(54.6% 0.165 205);--color-blue-700:oklch(48.8% 0.165 205);--color-slate-50:oklch(98.4% 0.03 220);--color-slate-100:oklch(96.8% 0.03 220);--color-slate-200:oklch(92.9% 0.03 220);--color-slate-300:oklch(86.9% 0.03 220);--color-slate-400:oklch(70.4% 0.03 220);--color-slate-500:oklch(55.4% 0.03 220);--color-slate-600:oklch(44.6% 0.03 220);--color-slate-700:oklch(37.2% 0.03 220);--color-slate-800:oklch(27.9% 0.03 220);--color-slate-900:oklch(20.8% 0.03 220);}:root[data-theme=\"tron\"] body{background:radial-gradient(ellipse at 50% 62%,rgba(94,242,255,.10),transparent 55%),#010307;color:#cfefff}:root[data-theme=\"tron\"] header.sticky{background:rgba(2,8,14,.92)!important;border-color:rgba(94,242,255,.30)!important;backdrop-filter:blur(8px)}:root[data-theme=\"tron\"] aside{background:rgba(2,8,14,.92)!important;border-color:rgba(94,242,255,.30)!important}:root[data-theme=\"tron\"] .bg-surface,:root[data-theme=\"tron\"] [class*='rounded-xl'][class*='border']{background:linear-gradient(#5ef2ff,#5ef2ff) top left/16px 2px no-repeat,linear-gradient(#5ef2ff,#5ef2ff) top left/2px 16px no-repeat,linear-gradient(#5ef2ff,#5ef2ff) top right/16px 2px no-repeat,linear-gradient(#5ef2ff,#5ef2ff) top right/2px 16px no-repeat,linear-gradient(#5ef2ff,#5ef2ff) bottom left/16px 2px no-repeat,linear-gradient(#5ef2ff,#5ef2ff) bottom left/2px 16px no-repeat,linear-gradient(#5ef2ff,#5ef2ff) bottom right/16px 2px no-repeat,linear-gradient(#5ef2ff,#5ef2ff) bottom right/2px 16px no-repeat,rgba(4,12,20,.80)!important;border-color:rgba(94,242,255,.30)!important;border-radius:6px!important;box-shadow:0 0 0 1px rgba(94,242,255,.18),0 0 22px rgba(94,242,255,.10),inset 0 0 30px rgba(94,242,255,.04);backdrop-filter:blur(6px);}:root[data-theme=\"tron\"] [class*='border-white'],:root[data-theme=\"tron\"] [class*='border-slate']{border-color:rgba(94,242,255,.30)!important}:root[data-theme=\"tron\"] button[class*='bg-blue-'],:root[data-theme=\"tron\"] a[class*='bg-blue-']{background:rgba(94,242,255,.04)!important;border-radius:4px!important;box-shadow:inset 0 0 0 1px #5ef2ff,0 0 10px rgba(94,242,255,.35);color:#bff8ff!important;border:0}:root[data-theme=\"tron\"] button[class*='bg-blue-']:hover{filter:brightness(1.15)}:root[data-theme=\"tron\"] input,:root[data-theme=\"tron\"] select,:root[data-theme=\"tron\"] textarea{background:rgba(1,6,12,.85)!important;border-color:rgba(94,242,255,.30)!important;border-radius:4px!important;color:#cfefff!important}:root[data-theme=\"tron\"] thead{background:rgba(94,242,255,.06)!important}:root[data-theme=\"tron\"] tbody tr:hover{background:rgba(94,242,255,.07)!important}:root[data-theme=\"tron\"] body::before{content:'';position:fixed;left:-60%;right:-60%;bottom:0;height:44vh;z-index:-1;pointer-events:none;background:linear-gradient(to bottom,rgba(94,242,255,.9) 0,rgba(94,242,255,.9) 2px,rgba(94,242,255,.18) 3px,transparent 40%),repeating-linear-gradient(90deg,rgba(94,242,255,.55) 0 1px,transparent 1px 70px),repeating-linear-gradient(0deg,rgba(94,242,255,.45) 0 1px,transparent 1px 46px);transform:perspective(320px) rotateX(62deg);transform-origin:bottom;opacity:.45;mask-image:linear-gradient(to top,#000 30%,transparent);animation:npTronPulse 6s ease-in-out infinite}:root[data-theme=\"tron\"] body::after{content:'';position:fixed;inset:0;z-index:-1;pointer-events:none;background:linear-gradient(90deg,transparent,rgba(255,154,31,.0) 40%,rgba(255,154,31,.75) 50%,transparent 52%) 0 56vh/40% 2px no-repeat,linear-gradient(90deg,transparent,rgba(94,242,255,.8) 50%,transparent 52%) 0 59vh/30% 2px no-repeat,radial-gradient(ellipse at center,transparent 55%,rgba(0,0,0,.65)),repeating-linear-gradient(0deg,rgba(94,242,255,.025) 0 1px,transparent 1px 3px);animation:npTronCycle 14s linear infinite}@keyframes npTronPulse{50%{opacity:.6}}@keyframes npTronCycle{from{background-position:-40% 56vh,140% 59vh,0 0,0 0}}:root[data-theme=\"tron\"] to{background-position:140% 56vh,-40% 59vh,0 0,0 0}:root[data-theme=\"tron\"] h1,:root[data-theme=\"tron\"] h2{text-transform:uppercase;letter-spacing:.12em;color:#e6fdff!important;text-shadow:0 0 12px rgba(94,242,255,.45)}:root[data-theme=\"tron\"] header.sticky,:root[data-theme=\"tron\"] aside{box-shadow:0 1px 0 rgba(94,242,255,.5),0 0 18px rgba(94,242,255,.12)}:root[data-theme=\"tron\"] [class*='text-blue-']{text-shadow:0 0 8px rgba(94,242,255,.6)}:root[data-theme=\"tron\"] button[class*='bg-blue-']:hover{box-shadow:inset 0 0 0 1px #5ef2ff,0 0 18px rgba(94,242,255,.7),inset 0 0 14px rgba(94,242,255,.25)!important;filter:none}:root[data-theme=\"tron\"] button:focus-visible,:root[data-theme=\"tron\"] input:focus,:root[data-theme=\"tron\"] select:focus{outline:none!important;box-shadow:0 0 0 1px #5ef2ff,0 0 12px rgba(94,242,255,.6)!important}:root[data-theme=\"tron\"] tbody tr{border-color:rgba(94,242,255,.14)!important}:root[data-theme=\"tron\"] tbody tr:hover{box-shadow:inset 2px 0 0 #ff9a1f,0 0 14px rgba(94,242,255,.12)}:root[data-theme=\"tron\"] [class*='text-amber-'],:root[data-theme=\"tron\"] [class*='text-orange-'],:root[data-theme=\"tron\"] [class*='text-yellow-']{color:#ff9a1f!important;text-shadow:0 0 8px rgba(255,154,31,.45)}:root[data-theme=\"bladerunner\"]{--color-base:#06090c;--color-side:rgba(8,10,14,.9);--color-surface:rgba(14,14,20,.72);--color-blue-300:oklch(80.9% 0.120 350);--color-blue-400:oklch(70.7% 0.160 350);--color-blue-500:oklch(62.3% 0.200 350);--color-blue-600:oklch(54.6% 0.220 350);--color-blue-700:oklch(48.8% 0.220 350);--color-slate-50:oklch(98.4% 0.03 210);--color-slate-100:oklch(96.8% 0.03 210);--color-slate-200:oklch(92.9% 0.03 210);--color-slate-300:oklch(86.9% 0.03 210);--color-slate-400:oklch(70.4% 0.03 210);--color-slate-500:oklch(55.4% 0.03 210);--color-slate-600:oklch(44.6% 0.03 210);--color-slate-700:oklch(37.2% 0.03 210);--color-slate-800:oklch(27.9% 0.03 210);--color-slate-900:oklch(20.8% 0.03 210);}:root[data-theme=\"bladerunner\"] body{background:url(\"data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20width%3D%22160%22%20height%3D%22160%22%3E%3Cfilter%20id%3D%22n%22%3E%3CfeTurbulence%20type%3D%22fractalNoise%22%20baseFrequency%3D%22.9%22%20numOctaves%3D%222%22%20stitchTiles%3D%22stitch%22/%3E%3CfeColorMatrix%20values%3D%220%200%200%200%201%20%200%200%200%200%201%20%200%200%200%200%201%20%200%200%200%20.05%200%22/%3E%3C/filter%3E%3Crect%20width%3D%22100%25%22%20height%3D%22100%25%22%20filter%3D%22url%28%23n%29%22/%3E%3C/svg%3E\") fixed,linear-gradient(to top,rgba(5,8,11,.55) 0,transparent 25%,rgba(255,140,70,.10) 38%,transparent 55%) fixed,url(\"data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20width%3D%221600%22%20height%3D%22500%22%20viewBox%3D%220%200%201600%20500%22%20preserveAspectRatio%3D%22none%22%3E%3Cg%20fill%3D%22%231b1414%22%20fill-opacity%3D%220.6%22%3E%3Crect%20x%3D%220%22%20y%3D%22262%22%20width%3D%2281%22%20height%3D%22238%22/%3E%3Crect%20x%3D%2287%22%20y%3D%22244%22%20width%3D%2246%22%20height%3D%22256%22/%3E%3Crect%20x%3D%22137%22%20y%3D%22274%22%20width%3D%2263%22%20height%3D%22226%22/%3E%3Crect%20x%3D%22209%22%20y%3D%22270%22%20width%3D%2249%22%20height%3D%22230%22/%3E%3Crect%20x%3D%22272%22%20y%3D%22295%22%20width%3D%2284%22%20height%3D%22205%22/%3E%3Crect%20x%3D%22358%22%20y%3D%22241%22%20width%3D%2259%22%20height%3D%22259%22/%3E%3Crect%20x%3D%22426%22%20y%3D%22184%22%20width%3D%2246%22%20height%3D%22316%22/%3E%3Crect%20x%3D%22473%22%20y%3D%22176%22%20width%3D%2254%22%20height%3D%22324%22/%3E%3Crect%20x%3D%22535%22%20y%3D%22216%22%20width%3D%22104%22%20height%3D%22284%22/%3E%3Crect%20x%3D%22651%22%20y%3D%22207%22%20width%3D%2284%22%20height%3D%22293%22/%3E%3Crect%20x%3D%22747%22%20y%3D%22131%22%20width%3D%2250%22%20height%3D%22369%22/%3E%3Crect%20x%3D%22799%22%20y%3D%22293%22%20width%3D%2256%22%20height%3D%22207%22/%3E%3Crect%20x%3D%22863%22%20y%3D%22189%22%20width%3D%2257%22%20height%3D%22311%22/%3E%3Crect%20x%3D%22926%22%20y%3D%22267%22%20width%3D%22104%22%20height%3D%22233%22/%3E%3Crect%20x%3D%221038%22%20y%3D%22106%22%20width%3D%2243%22%20height%3D%22394%22/%3E%3Crect%20x%3D%221093%22%20y%3D%22171%22%20width%3D%22101%22%20height%3D%22329%22/%3E%3Crect%20x%3D%221206%22%20y%3D%22102%22%20width%3D%2255%22%20height%3D%22398%22/%3E%3Crect%20x%3D%221272%22%20y%3D%22169%22%20width%3D%2295%22%20height%3D%22331%22/%3E%3Crect%20x%3D%221381%22%20y%3D%22231%22%20width%3D%2263%22%20height%3D%22269%22/%3E%3Crect%20x%3D%221458%22%20y%3D%22232%22%20width%3D%2249%22%20height%3D%22268%22/%3E%3Crect%20x%3D%221507%22%20y%3D%22159%22%20width%3D%2283%22%20height%3D%22341%22/%3E%3Crect%20x%3D%221590%22%20y%3D%22159%22%20width%3D%22104%22%20height%3D%22341%22/%3E%3C/g%3E%3Cg%20opacity%3D%220.35%22%3E%3Crect%20x%3D%2210%22%20y%3D%22286%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%2216%22%20y%3D%22361%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%2211%22%20y%3D%22397%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%228%22%20y%3D%22290%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%2257%22%20y%3D%22285%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%2215%22%20y%3D%22409%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%2211%22%20y%3D%22479%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%2219%22%20y%3D%22325%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%2211%22%20y%3D%22415%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22126%22%20y%3D%22469%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22109%22%20y%3D%22357%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22125%22%20y%3D%22280%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22177%22%20y%3D%22443%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22164%22%20y%3D%22304%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22186%22%20y%3D%22296%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22144%22%20y%3D%22438%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22172%22%20y%3D%22454%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22168%22%20y%3D%22478%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22170%22%20y%3D%22429%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22164%22%20y%3D%22356%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22191%22%20y%3D%22326%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22146%22%20y%3D%22427%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22174%22%20y%3D%22406%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22187%22%20y%3D%22394%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22239%22%20y%3D%22318%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22222%22%20y%3D%22401%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22215%22%20y%3D%22447%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22248%22%20y%3D%22422%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22234%22%20y%3D%22453%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22251%22%20y%3D%22403%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22242%22%20y%3D%22293%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22230%22%20y%3D%22397%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22216%22%20y%3D%22463%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22249%22%20y%3D%22450%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22231%22%20y%3D%22459%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22321%22%20y%3D%22344%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22290%22%20y%3D%22427%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22303%22%20y%3D%22374%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22307%22%20y%3D%22402%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22339%22%20y%3D%22321%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22333%22%20y%3D%22403%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22311%22%20y%3D%22336%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22346%22%20y%3D%22372%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22321%22%20y%3D%22475%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22305%22%20y%3D%22339%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22362%22%20y%3D%22371%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22373%22%20y%3D%22314%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22362%22%20y%3D%22284%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22396%22%20y%3D%22341%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22398%22%20y%3D%22328%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22406%22%20y%3D%22466%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22455%22%20y%3D%22393%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22455%22%20y%3D%22243%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22455%22%20y%3D%22221%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22434%22%20y%3D%22296%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22440%22%20y%3D%22246%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22433%22%20y%3D%22242%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22466%22%20y%3D%22267%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22436%22%20y%3D%22376%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22431%22%20y%3D%22226%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22454%22%20y%3D%22266%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22452%22%20y%3D%22376%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22507%22%20y%3D%22429%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22482%22%20y%3D%22255%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22498%22%20y%3D%22317%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22521%22%20y%3D%22264%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22478%22%20y%3D%22287%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22500%22%20y%3D%22257%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22478%22%20y%3D%22452%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22518%22%20y%3D%22228%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22510%22%20y%3D%22369%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22499%22%20y%3D%22296%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22617%22%20y%3D%22321%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22590%22%20y%3D%22338%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22605%22%20y%3D%22474%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22632%22%20y%3D%22236%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22574%22%20y%3D%22463%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22563%22%20y%3D%22398%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22683%22%20y%3D%22265%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22715%22%20y%3D%22313%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22681%22%20y%3D%22460%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22655%22%20y%3D%22458%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22775%22%20y%3D%22239%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22762%22%20y%3D%22359%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22756%22%20y%3D%22339%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22776%22%20y%3D%22180%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22840%22%20y%3D%22418%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22842%22%20y%3D%22451%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22845%22%20y%3D%22388%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22838%22%20y%3D%22439%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22804%22%20y%3D%22302%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22880%22%20y%3D%22209%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22880%22%20y%3D%22344%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22882%22%20y%3D%22361%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22901%22%20y%3D%22409%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22870%22%20y%3D%22376%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22909%22%20y%3D%22493%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22949%22%20y%3D%22407%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22932%22%20y%3D%22385%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221007%22%20y%3D%22274%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22952%22%20y%3D%22309%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221009%22%20y%3D%22458%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221001%22%20y%3D%22288%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221017%22%20y%3D%22405%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221001%22%20y%3D%22396%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221001%22%20y%3D%22287%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22954%22%20y%3D%22343%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22942%22%20y%3D%22402%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221070%22%20y%3D%22278%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221074%22%20y%3D%22422%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221054%22%20y%3D%22466%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221070%22%20y%3D%22372%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221186%22%20y%3D%22444%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221168%22%20y%3D%22280%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221114%22%20y%3D%22390%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221147%22%20y%3D%22403%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221106%22%20y%3D%22300%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221106%22%20y%3D%22285%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221255%22%20y%3D%22437%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221219%22%20y%3D%22237%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221239%22%20y%3D%22220%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221235%22%20y%3D%22357%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221252%22%20y%3D%22222%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221319%22%20y%3D%22390%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221321%22%20y%3D%22338%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221322%22%20y%3D%22184%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221346%22%20y%3D%22409%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221278%22%20y%3D%22371%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221342%22%20y%3D%22494%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221341%22%20y%3D%22207%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221305%22%20y%3D%22228%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221309%22%20y%3D%22314%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221437%22%20y%3D%22453%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221410%22%20y%3D%22313%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221417%22%20y%3D%22490%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221390%22%20y%3D%22379%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221436%22%20y%3D%22330%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221467%22%20y%3D%22371%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221500%22%20y%3D%22351%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221478%22%20y%3D%22300%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221545%22%20y%3D%22483%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221516%22%20y%3D%22434%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221525%22%20y%3D%22247%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221517%22%20y%3D%22257%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221550%22%20y%3D%22486%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221578%22%20y%3D%22270%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221568%22%20y%3D%22421%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221545%22%20y%3D%22342%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221543%22%20y%3D%22183%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221659%22%20y%3D%22408%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221651%22%20y%3D%22219%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221678%22%20y%3D%22418%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221644%22%20y%3D%22424%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221682%22%20y%3D%22275%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221637%22%20y%3D%22266%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3C/g%3E%3Cg%20fill%3D%22%230a0d11%22%20fill-opacity%3D%220.9%22%3E%3Crect%20x%3D%220%22%20y%3D%22357%22%20width%3D%2284%22%20height%3D%22143%22/%3E%3Crect%20x%3D%2286%22%20y%3D%22256%22%20width%3D%2274%22%20height%3D%22244%22/%3E%3Crect%20x%3D%22162%22%20y%3D%22285%22%20width%3D%2240%22%20height%3D%22215%22/%3E%3Crect%20x%3D%22212%22%20y%3D%22287%22%20width%3D%2289%22%20height%3D%22213%22/%3E%3Crect%20x%3D%22308%22%20y%3D%22370%22%20width%3D%2273%22%20height%3D%22130%22/%3E%3Crect%20x%3D%22386%22%20y%3D%22204%22%20width%3D%2272%22%20height%3D%22296%22/%3E%3Crect%20x%3D%22461%22%20y%3D%22349%22%20width%3D%2279%22%20height%3D%22151%22/%3E%3Crect%20x%3D%22550%22%20y%3D%22267%22%20width%3D%2297%22%20height%3D%22233%22/%3E%3Crect%20x%3D%22660%22%20y%3D%22278%22%20width%3D%2249%22%20height%3D%22222%22/%3E%3Crect%20x%3D%22719%22%20y%3D%22246%22%20width%3D%2276%22%20height%3D%22254%22/%3E%3Crect%20x%3D%22801%22%20y%3D%22293%22%20width%3D%2270%22%20height%3D%22207%22/%3E%3Crect%20x%3D%22875%22%20y%3D%22365%22%20width%3D%2265%22%20height%3D%22135%22/%3E%3Crect%20x%3D%22953%22%20y%3D%22338%22%20width%3D%2242%22%20height%3D%22162%22/%3E%3Crect%20x%3D%221002%22%20y%3D%22343%22%20width%3D%2271%22%20height%3D%22157%22/%3E%3Crect%20x%3D%221081%22%20y%3D%22342%22%20width%3D%2295%22%20height%3D%22158%22/%3E%3Crect%20x%3D%221180%22%20y%3D%22299%22%20width%3D%2298%22%20height%3D%22201%22/%3E%3Crect%20x%3D%221281%22%20y%3D%22362%22%20width%3D%22103%22%20height%3D%22138%22/%3E%3Crect%20x%3D%221385%22%20y%3D%22214%22%20width%3D%22103%22%20height%3D%22286%22/%3E%3Crect%20x%3D%221499%22%20y%3D%22323%22%20width%3D%2247%22%20height%3D%22177%22/%3E%3Crect%20x%3D%221552%22%20y%3D%22291%22%20width%3D%2285%22%20height%3D%22209%22/%3E%3C/g%3E%3Cg%20opacity%3D%220.55%22%3E%3Crect%20x%3D%225%22%20y%3D%22381%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%2259%22%20y%3D%22404%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%2214%22%20y%3D%22460%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%2240%22%20y%3D%22425%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%229%22%20y%3D%22480%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22123%22%20y%3D%22355%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22131%22%20y%3D%22324%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22129%22%20y%3D%22317%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22168%22%20y%3D%22412%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22182%22%20y%3D%22458%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22173%22%20y%3D%22420%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22168%22%20y%3D%22358%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22170%22%20y%3D%22393%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22167%22%20y%3D%22391%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22175%22%20y%3D%22368%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22168%22%20y%3D%22440%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22193%22%20y%3D%22483%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22235%22%20y%3D%22365%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22234%22%20y%3D%22304%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22270%22%20y%3D%22480%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22233%22%20y%3D%22427%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22288%22%20y%3D%22297%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22245%22%20y%3D%22314%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22221%22%20y%3D%22327%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22229%22%20y%3D%22389%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22287%22%20y%3D%22305%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22284%22%20y%3D%22467%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22320%22%20y%3D%22471%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22323%22%20y%3D%22460%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22320%22%20y%3D%22471%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22344%22%20y%3D%22479%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22345%22%20y%3D%22406%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22341%22%20y%3D%22470%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22375%22%20y%3D%22484%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22321%22%20y%3D%22437%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22317%22%20y%3D%22454%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22321%22%20y%3D%22452%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22429%22%20y%3D%22278%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22420%22%20y%3D%22241%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22407%22%20y%3D%22260%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22433%22%20y%3D%22460%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22435%22%20y%3D%22474%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22419%22%20y%3D%22448%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22439%22%20y%3D%22270%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22467%22%20y%3D%22429%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22474%22%20y%3D%22484%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22499%22%20y%3D%22454%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22491%22%20y%3D%22374%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22476%22%20y%3D%22391%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22498%22%20y%3D%22447%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22530%22%20y%3D%22426%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22511%22%20y%3D%22414%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22527%22%20y%3D%22455%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22485%22%20y%3D%22355%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22572%22%20y%3D%22379%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22602%22%20y%3D%22353%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22596%22%20y%3D%22273%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22597%22%20y%3D%22487%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22569%22%20y%3D%22323%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22591%22%20y%3D%22337%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22562%22%20y%3D%22373%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22681%22%20y%3D%22296%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22670%22%20y%3D%22297%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22673%22%20y%3D%22347%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22691%22%20y%3D%22414%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22676%22%20y%3D%22481%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22691%22%20y%3D%22291%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22699%22%20y%3D%22424%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22669%22%20y%3D%22296%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22692%22%20y%3D%22441%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22739%22%20y%3D%22295%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22776%22%20y%3D%22339%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22761%22%20y%3D%22317%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22840%22%20y%3D%22470%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22812%22%20y%3D%22341%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22809%22%20y%3D%22352%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22862%22%20y%3D%22426%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22819%22%20y%3D%22414%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22853%22%20y%3D%22414%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22813%22%20y%3D%22439%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22820%22%20y%3D%22322%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22826%22%20y%3D%22441%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22825%22%20y%3D%22360%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22903%22%20y%3D%22423%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22892%22%20y%3D%22419%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22900%22%20y%3D%22467%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22910%22%20y%3D%22406%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22902%22%20y%3D%22387%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22912%22%20y%3D%22451%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22884%22%20y%3D%22405%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22903%22%20y%3D%22422%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22906%22%20y%3D%22493%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22984%22%20y%3D%22465%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22988%22%20y%3D%22344%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22982%22%20y%3D%22479%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221015%22%20y%3D%22387%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221049%22%20y%3D%22376%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221011%22%20y%3D%22490%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221006%22%20y%3D%22381%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221042%22%20y%3D%22358%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221067%22%20y%3D%22381%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221094%22%20y%3D%22424%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221159%22%20y%3D%22397%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221118%22%20y%3D%22405%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221085%22%20y%3D%22350%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221266%22%20y%3D%22367%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221251%22%20y%3D%22365%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221215%22%20y%3D%22312%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221267%22%20y%3D%22383%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221186%22%20y%3D%22354%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221270%22%20y%3D%22470%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221194%22%20y%3D%22370%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221269%22%20y%3D%22413%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221376%22%20y%3D%22421%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221372%22%20y%3D%22418%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221285%22%20y%3D%22470%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221349%22%20y%3D%22376%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221348%22%20y%3D%22492%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221324%22%20y%3D%22466%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221314%22%20y%3D%22427%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221318%22%20y%3D%22465%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221417%22%20y%3D%22468%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221474%22%20y%3D%22248%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221407%22%20y%3D%22421%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221416%22%20y%3D%22232%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221407%22%20y%3D%22432%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221531%22%20y%3D%22409%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221508%22%20y%3D%22371%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221515%22%20y%3D%22376%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221532%22%20y%3D%22337%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221527%22%20y%3D%22424%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221531%22%20y%3D%22372%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221503%22%20y%3D%22349%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221508%22%20y%3D%22418%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221510%22%20y%3D%22472%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221567%22%20y%3D%22309%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221581%22%20y%3D%22392%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221613%22%20y%3D%22346%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221602%22%20y%3D%22485%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221559%22%20y%3D%22458%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221587%22%20y%3D%22457%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221561%22%20y%3D%22393%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221615%22%20y%3D%22313%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221588%22%20y%3D%22346%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3C/g%3E%3Cg%20fill%3D%22%23020305%22%20fill-opacity%3D%221%22%3E%3Crect%20x%3D%220%22%20y%3D%22348%22%20width%3D%2283%22%20height%3D%22152%22/%3E%3Crect%20x%3D%2295%22%20y%3D%22402%22%20width%3D%2278%22%20height%3D%2298%22/%3E%3Crect%20x%3D%22187%22%20y%3D%22409%22%20width%3D%2270%22%20height%3D%2291%22/%3E%3Crect%20x%3D%22261%22%20y%3D%22311%22%20width%3D%2271%22%20height%3D%22189%22/%3E%3Crect%20x%3D%22333%22%20y%3D%22385%22%20width%3D%2284%22%20height%3D%22115%22/%3E%3Crect%20x%3D%22430%22%20y%3D%22357%22%20width%3D%2241%22%20height%3D%22143%22/%3E%3Crect%20x%3D%22485%22%20y%3D%22334%22%20width%3D%2285%22%20height%3D%22166%22/%3E%3Crect%20x%3D%22572%22%20y%3D%22351%22%20width%3D%2258%22%20height%3D%22149%22/%3E%3Crect%20x%3D%22639%22%20y%3D%22390%22%20width%3D%2291%22%20height%3D%22110%22/%3E%3Crect%20x%3D%22740%22%20y%3D%22326%22%20width%3D%2287%22%20height%3D%22174%22/%3E%3Crect%20x%3D%22841%22%20y%3D%22406%22%20width%3D%2288%22%20height%3D%2294%22/%3E%3Crect%20x%3D%22930%22%20y%3D%22376%22%20width%3D%2284%22%20height%3D%22124%22/%3E%3Crect%20x%3D%221014%22%20y%3D%22394%22%20width%3D%2265%22%20height%3D%22106%22/%3E%3Crect%20x%3D%221085%22%20y%3D%22403%22%20width%3D%2287%22%20height%3D%2297%22/%3E%3Crect%20x%3D%221179%22%20y%3D%22429%22%20width%3D%2269%22%20height%3D%2271%22/%3E%3Crect%20x%3D%221251%22%20y%3D%22363%22%20width%3D%2292%22%20height%3D%22137%22/%3E%3Crect%20x%3D%221351%22%20y%3D%22337%22%20width%3D%2243%22%20height%3D%22163%22/%3E%3Crect%20x%3D%221396%22%20y%3D%22361%22%20width%3D%22105%22%20height%3D%22139%22/%3E%3Crect%20x%3D%221504%22%20y%3D%22374%22%20width%3D%2253%22%20height%3D%22126%22/%3E%3Crect%20x%3D%221557%22%20y%3D%22374%22%20width%3D%2261%22%20height%3D%22126%22/%3E%3C/g%3E%3Cg%20opacity%3D%220.8%22%3E%3Crect%20x%3D%2246%22%20y%3D%22365%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%2244%22%20y%3D%22424%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%224%22%20y%3D%22370%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%2233%22%20y%3D%22381%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%2263%22%20y%3D%22452%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%2259%22%20y%3D%22480%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%2267%22%20y%3D%22400%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22129%22%20y%3D%22449%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22157%22%20y%3D%22454%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22109%22%20y%3D%22473%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22149%22%20y%3D%22428%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22151%22%20y%3D%22416%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22160%22%20y%3D%22478%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22140%22%20y%3D%22428%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22112%22%20y%3D%22417%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22109%22%20y%3D%22434%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22152%22%20y%3D%22471%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22121%22%20y%3D%22437%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22152%22%20y%3D%22466%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22209%22%20y%3D%22450%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22208%22%20y%3D%22462%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22238%22%20y%3D%22448%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22219%22%20y%3D%22446%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22206%22%20y%3D%22445%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22209%22%20y%3D%22489%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22211%22%20y%3D%22423%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22279%22%20y%3D%22483%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22306%22%20y%3D%22435%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22271%22%20y%3D%22318%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22321%22%20y%3D%22376%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22323%22%20y%3D%22412%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22321%22%20y%3D%22392%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22272%22%20y%3D%22329%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22303%22%20y%3D%22466%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22324%22%20y%3D%22336%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22297%22%20y%3D%22362%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22303%22%20y%3D%22383%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22384%22%20y%3D%22434%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22342%22%20y%3D%22417%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22341%22%20y%3D%22467%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22457%22%20y%3D%22410%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22453%22%20y%3D%22382%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22436%22%20y%3D%22489%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22464%22%20y%3D%22379%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22440%22%20y%3D%22464%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22443%22%20y%3D%22386%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22459%22%20y%3D%22432%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22452%22%20y%3D%22441%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22437%22%20y%3D%22442%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22491%22%20y%3D%22433%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22539%22%20y%3D%22443%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22489%22%20y%3D%22451%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22543%22%20y%3D%22369%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22540%22%20y%3D%22487%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22547%22%20y%3D%22381%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22490%22%20y%3D%22353%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22507%22%20y%3D%22441%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22562%22%20y%3D%22434%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22586%22%20y%3D%22490%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22580%22%20y%3D%22384%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22607%22%20y%3D%22407%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22584%22%20y%3D%22368%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22596%22%20y%3D%22370%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22616%22%20y%3D%22456%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22621%22%20y%3D%22398%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22666%22%20y%3D%22468%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22648%22%20y%3D%22447%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22663%22%20y%3D%22445%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22658%22%20y%3D%22415%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22667%22%20y%3D%22401%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22647%22%20y%3D%22481%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22658%22%20y%3D%22445%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22701%22%20y%3D%22466%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22696%22%20y%3D%22435%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22674%22%20y%3D%22450%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22800%22%20y%3D%22377%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22744%22%20y%3D%22490%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22803%22%20y%3D%22392%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22802%22%20y%3D%22377%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22795%22%20y%3D%22359%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22760%22%20y%3D%22423%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22790%22%20y%3D%22355%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22808%22%20y%3D%22462%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22749%22%20y%3D%22494%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22754%22%20y%3D%22412%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22754%22%20y%3D%22345%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22853%22%20y%3D%22490%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22869%22%20y%3D%22428%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%22881%22%20y%3D%22433%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22975%22%20y%3D%22460%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22992%22%20y%3D%22400%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%22998%22%20y%3D%22443%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%22967%22%20y%3D%22460%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%22964%22%20y%3D%22422%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221028%22%20y%3D%22481%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221061%22%20y%3D%22441%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221028%22%20y%3D%22433%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221067%22%20y%3D%22467%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221058%22%20y%3D%22446%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221053%22%20y%3D%22466%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221062%22%20y%3D%22413%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221052%22%20y%3D%22480%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221065%22%20y%3D%22447%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221131%22%20y%3D%22419%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221118%22%20y%3D%22431%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221095%22%20y%3D%22446%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221121%22%20y%3D%22448%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221129%22%20y%3D%22409%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221117%22%20y%3D%22428%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221144%22%20y%3D%22462%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221135%22%20y%3D%22415%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221186%22%20y%3D%22435%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221205%22%20y%3D%22454%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221216%22%20y%3D%22457%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221272%22%20y%3D%22395%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221334%22%20y%3D%22475%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221275%22%20y%3D%22386%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221286%22%20y%3D%22459%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221312%22%20y%3D%22381%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221336%22%20y%3D%22387%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221306%22%20y%3D%22472%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221256%22%20y%3D%22376%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221299%22%20y%3D%22445%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221311%22%20y%3D%22446%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221318%22%20y%3D%22400%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221255%22%20y%3D%22374%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221370%22%20y%3D%22383%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221361%22%20y%3D%22346%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221367%22%20y%3D%22379%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221367%22%20y%3D%22475%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221387%22%20y%3D%22449%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221438%22%20y%3D%22379%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221491%22%20y%3D%22368%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%2340e0ff%22/%3E%3Crect%20x%3D%221455%22%20y%3D%22486%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221494%22%20y%3D%22482%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221549%22%20y%3D%22384%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221529%22%20y%3D%22494%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ff3fa4%22/%3E%3Crect%20x%3D%221511%22%20y%3D%22414%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221551%22%20y%3D%22435%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221524%22%20y%3D%22417%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221513%22%20y%3D%22492%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221608%22%20y%3D%22405%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221608%22%20y%3D%22421%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffd08a%22/%3E%3Crect%20x%3D%221585%22%20y%3D%22422%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221576%22%20y%3D%22428%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221591%22%20y%3D%22440%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3Crect%20x%3D%221605%22%20y%3D%22380%22%20width%3D%222%22%20height%3D%223%22%20fill%3D%22%23ffb347%22/%3E%3C/g%3E%3C/svg%3E\") bottom/1600px 46vh repeat-x fixed,radial-gradient(ellipse at 30% 70%,rgba(255,63,164,.18),transparent 45%) fixed,radial-gradient(ellipse at 75% 65%,rgba(64,224,255,.12),transparent 40%) fixed,linear-gradient(to bottom,#05080b 0,#0b1a1f 25%,#3a2416 55%,#b8621f 72%,#2a160c 82%,#05080b 100%) fixed;color:#f1dfd6}:root[data-theme=\"bladerunner\"] header.sticky{background:rgba(8,10,14,.9)!important;border-color:rgba(255,63,164,.32)!important;backdrop-filter:blur(8px)}:root[data-theme=\"bladerunner\"] aside{background:rgba(8,10,14,.9)!important;border-color:rgba(255,63,164,.32)!important}:root[data-theme=\"bladerunner\"] .bg-surface,:root[data-theme=\"bladerunner\"] [class*='rounded-xl'][class*='border']{background:linear-gradient(180deg,rgba(255,170,90,.05),transparent 40%),rgba(11,12,17,.90)!important;border-color:rgba(255,63,164,.32)!important;border-radius:8px!important;box-shadow:0 0 0 1px rgba(255,63,164,.14),0 0 26px rgba(255,63,164,.10),0 10px 30px rgba(0,0,0,.5);backdrop-filter:blur(8px) saturate(1.2);}:root[data-theme=\"bladerunner\"] [class*='border-white'],:root[data-theme=\"bladerunner\"] [class*='border-slate']{border-color:rgba(255,63,164,.32)!important}:root[data-theme=\"bladerunner\"] button[class*='bg-blue-'],:root[data-theme=\"bladerunner\"] a[class*='bg-blue-']{background:rgba(255,63,164,.06)!important;border-radius:6px!important;box-shadow:inset 0 0 0 1px #ff3fa4,0 0 12px rgba(255,63,164,.45);color:#ffd1ea!important;border:0}:root[data-theme=\"bladerunner\"] button[class*='bg-blue-']:hover{filter:brightness(1.15)}:root[data-theme=\"bladerunner\"] input,:root[data-theme=\"bladerunner\"] select,:root[data-theme=\"bladerunner\"] textarea{background:rgba(6,8,12,.85)!important;border-color:rgba(255,63,164,.32)!important;border-radius:6px!important;color:#f1dfd6!important}:root[data-theme=\"bladerunner\"] thead{background:rgba(255,176,64,.06)!important}:root[data-theme=\"bladerunner\"] tbody tr:hover{background:rgba(255,63,164,.07)!important}:root[data-theme=\"bladerunner\"] body::before,:root[data-theme=\"bladerunner\"] body::after{content:'';position:fixed;top:-900px;left:0;right:-300px;bottom:0;z-index:-1;pointer-events:none;will-change:transform}:root[data-theme=\"bladerunner\"] body::before{background:url(\"data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20width%3D%22200%22%20height%3D%22200%22%3E%3Cg%20stroke%3D%22%23cfe3ff%22%20stroke-opacity%3D%220.16%22%20stroke-width%3D%220.7%22%20stroke-linecap%3D%22round%22%3E%3Cline%20x1%3D%22116.3%22%20y1%3D%22145.2%22%20x2%3D%22110.3%22%20y2%3D%22163.2%22/%3E%3Cline%20x1%3D%2255.5%22%20y1%3D%2290.7%22%20x2%3D%2250.1%22%20y2%3D%22106.7%22/%3E%3Cline%20x1%3D%2299.4%22%20y1%3D%2264.9%22%20x2%3D%2290.1%22%20y2%3D%2292.9%22/%3E%3Cline%20x1%3D%2225.6%22%20y1%3D%225.1%22%20x2%3D%2219.0%22%20y2%3D%2225.1%22/%3E%3Cline%20x1%3D%2291.6%22%20y1%3D%22131.9%22%20x2%3D%2282.9%22%20y2%3D%22157.9%22/%3E%3Cline%20x1%3D%22140.2%22%20y1%3D%2249.3%22%20x2%3D%22135.5%22%20y2%3D%2263.3%22/%3E%3Cline%20x1%3D%22120.9%22%20y1%3D%2218.2%22%20x2%3D%22113.9%22%20y2%3D%2239.2%22/%3E%3Cline%20x1%3D%2214.8%22%20y1%3D%224.5%22%20x2%3D%226.8%22%20y2%3D%2228.5%22/%3E%3Cline%20x1%3D%22187.2%22%20y1%3D%2270.5%22%20x2%3D%22182.6%22%20y2%3D%2284.5%22/%3E%3Cline%20x1%3D%22193.1%22%20y1%3D%22129.9%22%20x2%3D%22186.4%22%20y2%3D%22149.9%22/%3E%3Cline%20x1%3D%2252.7%22%20y1%3D%2274.0%22%20x2%3D%2242.7%22%20y2%3D%22104.0%22/%3E%3Cline%20x1%3D%22114.8%22%20y1%3D%2258.8%22%20x2%3D%22105.1%22%20y2%3D%2287.8%22/%3E%3Cline%20x1%3D%22153.3%22%20y1%3D%22169.5%22%20x2%3D%22146.3%22%20y2%3D%22190.5%22/%3E%3Cline%20x1%3D%2286.1%22%20y1%3D%22169.5%22%20x2%3D%2281.5%22%20y2%3D%22183.5%22/%3E%3C/g%3E%3C/svg%3E\") 0 0/200px 200px;animation:npRainFar 3.6s linear infinite}:root[data-theme=\"bladerunner\"] body::after{background:url(\"data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20width%3D%22300%22%20height%3D%22300%22%3E%3Cg%20stroke%3D%22%23cfe3ff%22%20stroke-opacity%3D%220.22%22%20stroke-width%3D%221%22%20stroke-linecap%3D%22round%22%3E%3Cline%20x1%3D%2232.8%22%20y1%3D%22102.5%22%20x2%3D%2227.8%22%20y2%3D%22117.5%22/%3E%3Cline%20x1%3D%22222.0%22%20y1%3D%22187.5%22%20x2%3D%22215.7%22%20y2%3D%22206.5%22/%3E%3Cline%20x1%3D%2281.7%22%20y1%3D%2258.6%22%20x2%3D%2274.0%22%20y2%3D%2281.6%22/%3E%3Cline%20x1%3D%22176.3%22%20y1%3D%2245.0%22%20x2%3D%22171.3%22%20y2%3D%2260.0%22/%3E%3Cline%20x1%3D%22194.5%22%20y1%3D%22218.6%22%20x2%3D%22185.5%22%20y2%3D%22245.6%22/%3E%3Cline%20x1%3D%22284.4%22%20y1%3D%22146.4%22%20x2%3D%22274.4%22%20y2%3D%22176.4%22/%3E%3Cline%20x1%3D%22155.3%22%20y1%3D%22244.2%22%20x2%3D%22145.9%22%20y2%3D%22272.2%22/%3E%3Cline%20x1%3D%22112.4%22%20y1%3D%22265.6%22%20x2%3D%22107.8%22%20y2%3D%22279.6%22/%3E%3Cline%20x1%3D%22132.2%22%20y1%3D%22241.3%22%20x2%3D%22123.6%22%20y2%3D%22267.3%22/%3E%3C/g%3E%3C/svg%3E\") 0 0/300px 300px;animation:npRainNear 1.8s linear infinite}@keyframes npRainFar{to{transform:translate3d(-200px,600px,0)}}@keyframes npRainNear{to{transform:translate3d(-300px,900px,0)}}:root[data-theme=\"bladerunner\"] h1,:root[data-theme=\"bladerunner\"] h2{letter-spacing:.08em;text-transform:uppercase;color:#ffe3c2!important;text-shadow:0 0 10px rgba(255,150,60,.45),0 0 2px rgba(255,63,164,.6)}:root[data-theme=\"bladerunner\"] header.sticky,:root[data-theme=\"bladerunner\"] aside{box-shadow:0 1px 0 rgba(255,63,164,.55),0 0 22px rgba(255,63,164,.14)}:root[data-theme=\"bladerunner\"] [class*='text-blue-']{color:#ff6fbd!important;text-shadow:0 0 8px rgba(255,63,164,.6)}:root[data-theme=\"bladerunner\"] button[class*='bg-blue-']:hover{box-shadow:inset 0 0 0 1px #ffb347,0 0 18px rgba(255,160,60,.65),inset 0 0 14px rgba(255,120,60,.25)!important;color:#ffe6c7!important;filter:none}:root[data-theme=\"bladerunner\"] button:focus-visible,:root[data-theme=\"bladerunner\"] input:focus,:root[data-theme=\"bladerunner\"] select:focus{outline:none!important;box-shadow:0 0 0 1px #40e0ff,0 0 12px rgba(64,224,255,.55)!important}:root[data-theme=\"bladerunner\"] tbody tr:hover{box-shadow:inset 2px 0 0 #ffb347,0 0 14px rgba(255,63,164,.10)}:root[data-theme=\"bladerunner\"] [class*='text-amber-'],:root[data-theme=\"bladerunner\"] [class*='text-orange-'],:root[data-theme=\"bladerunner\"] [class*='text-yellow-']{color:#ffb347!important}@media (prefers-reduced-motion:reduce){body::before,body::after{animation:none!important}}#np-theme-card button{transition:transform .1s}#np-theme-card button:hover{transform:translateY(-1px)}";
function cur(){try{var v=localStorage.getItem(K)||"default";for(var i=0;i<T.length;i++)if(T[i][0]===v)return v}catch(e){}return"default"}
function apply(id){if(id==="default")R.removeAttribute("data-theme");else R.setAttribute("data-theme",id);}
function NPThemeMark(){var b=D.querySelectorAll("#np-theme-card [data-np-theme]");for(var i=0;i<b.length;i++){var on=b[i].getAttribute("data-np-theme")===cur();b[i].style.outline=on?"2px solid var(--color-blue-500)":"1px solid var(--color-slate-700)";b[i].setAttribute("aria-pressed",on);}}
window.NPThemeSet=function(id){try{localStorage.setItem(K,id)}catch(e){}apply(id);NPThemeMark();};
apply(cur());var st=D.createElement("style");st.id="np-theme-style";st.textContent=css;(D.head||R).appendChild(st);
function NPThemeCard(){var p=D.querySelector('[data-testid="my-account-page"]');if(!p||p.querySelector("#np-theme-card"))return;
var c=D.createElement("div");c.id="np-theme-card";c.setAttribute("data-testid","np-theme-section");c.className="rounded-xl border border-slate-800 bg-surface p-5";
var h='<div class="text-sm font-semibold text-slate-100 mb-1">Theme</div><div class="text-xs text-slate-400 mb-4">Panel look for this browser. Applied instantly.</div><div style="display:flex;flex-wrap:wrap;gap:10px">';
T.forEach(function(t){h+='<button type="button" data-np-theme="'+t[0]+'" style="display:flex;align-items:center;gap:8px;padding:8px 12px;border-radius:10px;background:rgba(127,127,127,.08)" class="text-sm text-slate-200"><span style="display:inline-flex;border-radius:6px;overflow:hidden;border:1px solid #0004"><span style="width:14px;height:22px;background:'+t[2]+'"></span><span style="width:14px;height:22px;background:'+t[3]+'"></span></span>'+t[1]+'</button>';});
c.innerHTML=h+"</div>";c.addEventListener("click",function(e){var b=e.target.closest("[data-np-theme]");if(b)NPThemeSet(b.getAttribute("data-np-theme"));});p.appendChild(c);NPThemeMark();}
new MutationObserver(NPThemeCard).observe(R,{childList:true,subtree:true});}catch(e){}})();"""


def patch_theme(src):
    """Prepend the self-contained theme script (NPTheme* helpers).

    Anchors: the My Account page test id (where the section is mounted) and the
    panel's Tailwind colour variables in use (bg-surface / blue accent classes).
    """
    if '"data-testid":"my-account-page"' not in src:
        raise PatchError("anchor not found: my-account-page test id")
    if "bg-surface" not in src or "blue-" not in src:
        raise PatchError("anchor not found: panel colour classes (bg-surface / blue-*)")
    # an earlier build of this feature (first line of the bundle) is replaced, not stacked
    if src.startswith("/*np-classicui:theme"):
        end = src.find("}catch(e){}})();")
        if end < 0:
            raise PatchError("found an earlier theme build but could not locate its end")
        src = src[end + len("}catch(e){}})();"):].lstrip("\n")
    return THEME_JS + "\n" + src


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

def patched_bundle_name(js_name, web, ts):
    """Pick a new, unique patched bundle filename (never the live one).

    Strips known patch suffixes (including legacy ones from earlier builds) so a
    re-run never stacks suffixes, then appends -classicui-<timestamp>.
    """
    base = re.sub(r"-classicui(?:\d|-new|-\d{14})?\.js$", ".js", js_name)
    for suffix in ("-jeff-new.js", "-jeff4.js", "-jeff3.js", "-jeff2.js", "-jeff.js",
                   "-up-nav-c2.js", "-up-nav-c.js", "-up-nav.js", "-up.js"):
        if base.endswith(suffix):
            base = base[: -len(suffix)] + ".js"
            break
    stamp = ts.replace("-", "")
    cand = base[:-3] + f"-classicui-{stamp}.js"
    n = 2
    while cand == js_name or os.path.exists(f"{web}/assets/{cand}"):
        cand = base[:-3] + f"-classicui-{stamp}-{n}.js"
        n += 1
    return cand


def write_bundle(web, html, js_name, src, new_name, ts):
    shutil.copy2(f"{web}/index.html", f"{web}/index.html.bak-{ts}")
    shutil.copy2(f"{web}/assets/{js_name}", f"{web}/assets/{js_name}.bak-{ts}")
    dest = f"{web}/assets/{new_name}"
    with open(dest, "w") as fh:
        fh.write(src)
    with open(f"{web}/index.html", "w") as fh:
        fh.write(html.replace(js_name, new_name))
    st = os.stat(f"{web}/assets/{js_name}")
    for f in (dest, f"{web}/index.html"):
        try:
            os.chown(f, st.st_uid, st.st_gid)
        except PermissionError:
            pass
        os.chmod(f, 0o644)


def node_syntax_ok(src):
    """If node is installed, make sure the patched bundle still parses (as an ES module)."""
    node = shutil.which("node")
    if not node:
        return True, "node not available, syntax check skipped"
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False) as fh:
        fh.write(src)
        path = fh.name
    try:
        r = subprocess.run([node, "--check", path], capture_output=True, text=True)
        return r.returncode == 0, (r.stderr.strip().splitlines() or [""])[0]
    finally:
        os.unlink(path)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Apply the NexPanel Classic UI frontend patch.")
    p.add_argument("--web-dir", default="/opt/nexpanel/web", help="NexPanel web root (default: /opt/nexpanel/web)")
    p.add_argument("--dry-run", action="store_true", help="report what would be patched, write nothing")
    p.add_argument("--version", action="version", version="NexPanel Classic UI " + __version__)
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    web = args.web_dir
    html_path = f"{web}/index.html"
    if not os.path.isfile(html_path):
        fail(f"no index.html in {web}")
    with open(html_path) as fh:
        html = fh.read()
    m = re.search(r"/assets/(index-[^\"]+?\.js)", html)
    if not m:
        fail("could not find the JS bundle in index.html")
    js_name = m.group(1)
    with open(f"{web}/assets/{js_name}") as fh:
        src = fh.read()
    version_file = os.path.join(os.path.dirname(os.path.abspath(web)), "VERSION")
    if os.path.isfile(version_file):
        with open(version_file) as fh:
            print("NexPanel version:", fh.read().strip())

    state, notes = {}, {}
    new_src = src
    for f in ORDER:
        if any(mk in src for mk in MARKS[f]):
            state[f] = "already"
    if "nav" in state and "mobile" not in state:
        notes["mobile"] = "bundle was patched by an older version without the mobile menu; restore the stock bundle to get it"
        state["mobile"] = "skipped"

    # status badge
    if "status" not in state:
        try:
            new_src = patch_status(new_src)
            state["status"] = "patched"
        except PatchError as e:
            state["status"], notes["status"] = "skipped", str(e)
    # layout: top menu + mobile menu
    want = [f for f in ("nav", "mobile") if f not in state]
    if want:
        try:
            new_src, ok, skipped = patch_layout(new_src, want)
        except PatchError as e:
            ok, skipped = [], {f: str(e) for f in want}
        for f in ok:
            state[f] = "patched"
        for f, why in skipped.items():
            state[f], notes[f] = "skipped", why

    # theme picker
    if "theme" not in state:
        try:
            new_src = patch_theme(new_src)
            state["theme"] = "patched"
        except PatchError as e:
            state["theme"], notes["theme"] = "skipped", str(e)

    changed = [f for f in ORDER if state.get(f) == "patched"]
    print(f"bundle: {js_name}")
    for f in ORDER:
        line = f"  {LABELS[f]:<24} {state[f].upper()}"
        if f in notes:
            line += f" — {notes[f]}"
        print(line)

    if not changed:
        if all(state[f] == "already" for f in ORDER):
            print("already patched:", js_name)
            return 0
        print("ERROR: nothing could be applied, no file written. NexPanel's JS no longer matches the expected "
              "anchors — the patch needs adapting for this NexPanel version.", file=sys.stderr)
        return 1

    good, why = node_syntax_ok(new_src)
    if not good:
        print("ERROR: the patched bundle does not pass the JavaScript syntax check, no file written:", why, file=sys.stderr)
        return 1
    skipped_any = [f for f in ORDER if state[f] == "skipped"]
    if args.dry_run:
        print("dry run: would patch (" + ", ".join(LABELS[f] for f in changed) + "), nothing written")
        return 0

    ts = time.strftime("%Y%m%d-%H%M%S")
    new_name = patched_bundle_name(js_name, web, ts)
    write_bundle(web, html, js_name, new_src, new_name, ts)
    print("patched (" + ", ".join(LABELS[f] for f in changed) + ") ->", new_name, "backups suffix", ts)
    print(f"revert: cp {web}/index.html.bak-{ts} {web}/index.html")
    if skipped_any:
        print("WARNING: skipped: " + ", ".join(LABELS[f] for f in skipped_any) + " (see above). "
              "Everything else was applied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
