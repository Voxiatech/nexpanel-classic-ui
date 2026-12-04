#!/usr/bin/env python3
"""NexPanel Classic UI v1.0.1 — XUI-style menus and uptime badge for the NexPanel web UI.

Three independent features, each patched into the panel's compiled JavaScript bundle:
  status  Live Streams Status badge: XUI-style uptime (02h 31m 42s) coloured by restart
          count, "!" flag when there were restarts, click opens the restart history.
  nav     Desktop top menu (Dashboard, Content, Business, Access, System, Account) in
          the same max-w-[1700px] box as the page, Quick Tools + Mass Edit at the right
          end of the menu bar, logo and header aligned with the page title.
  mobile  XUI-style accordion menu under the top bar with a large (48 px) hamburger
          button right after the logo.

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
__version__ = "1.0.1"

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
}
LABELS = {"status": "status badge (uptime)", "nav": "desktop top menu", "mobile": "mobile menu"}
ORDER = ("status", "nav", "mobile")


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
# Driver
# ---------------------------------------------------------------------------

def patched_bundle_name(js_name, web):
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
        if cand != js_name and not os.path.exists(f"{web}/assets/{cand}"):
            return cand
    return base.replace(".js", "-classicui-new.js")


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
    new_name = patched_bundle_name(js_name, web)
    write_bundle(web, html, js_name, new_src, new_name, ts)
    print("patched (" + ", ".join(LABELS[f] for f in changed) + ") ->", new_name, "backups suffix", ts)
    print(f"revert: cp {web}/index.html.bak-{ts} {web}/index.html")
    if skipped_any:
        print("WARNING: skipped: " + ", ".join(LABELS[f] for f in skipped_any) + " (see above). "
              "Everything else was applied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
