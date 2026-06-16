#!/usr/bin/env python3
"""Generate a self-contained interactive HTML dashboard for the FreeRealms packet catalog."""
import sqlite3, json, os, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "catalog.db")
OUT = os.path.join(HERE, "packet_dashboard.html")

c = sqlite3.connect(DB)
c.row_factory = sqlite3.Row
packets = [dict(r) for r in c.execute(
    "SELECT direction,opcode,sub_opcode,name,category,handler_addr,deser_addr,"
    "rtti_addr,fields,status,notes FROM packets ORDER BY opcode, sub_opcode")]
families = [dict(r) for r in c.execute(
    "SELECT family,opcode,ctor_addr,handler_addr,status,notes FROM base_families ORDER BY family")]
c.close()

# Normalize Nones to empty strings for cleaner display; keep opcode numeric.
for p in packets:
    for k in ("name","category","handler_addr","deser_addr","rtti_addr","fields","status","notes"):
        if p[k] is None:
            p[k] = ""
    if not p["name"]:
        sub = "" if p["sub_opcode"] is None else f"/{p['sub_opcode']}"
        p["name"] = f"(unnamed op{p['opcode']}{sub})"

generated = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

html = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FreeRealms Packet Catalog</title>
<style>
  :root{
    --bg:#0d1117; --panel:#161b22; --panel2:#1c2330; --border:#30363d;
    --txt:#c9d1d9; --muted:#8b949e; --accent:#58a6ff;
    --c2s:#3fb950; --s2c:#d29922; --both:#bc8cff;
  }
  *{box-sizing:border-box}
  body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
       background:var(--bg);color:var(--txt);font-size:13px}
  header{padding:16px 20px;border-bottom:1px solid var(--border);background:var(--panel);
         position:sticky;top:0;z-index:20}
  h1{margin:0;font-size:18px;font-weight:600}
  .sub{color:var(--muted);font-size:12px;margin-top:3px}
  .wrap{padding:16px 20px;max-width:1500px;margin:0 auto}
  .cards{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px}
  .card{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:12px 16px;min-width:120px}
  .card .n{font-size:24px;font-weight:700}
  .card .l{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.5px}
  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:16px}
  @media(max-width:900px){.grid2{grid-template-columns:1fr}}
  .panel{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:14px}
  .panel h2{margin:0 0 10px;font-size:13px;text-transform:uppercase;letter-spacing:.5px;color:var(--muted)}
  .bar{display:flex;align-items:center;gap:8px;margin:3px 0;cursor:pointer}
  .bar:hover .blabel{color:var(--accent)}
  .blabel{width:130px;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .btrack{flex:1;background:var(--panel2);border-radius:3px;overflow:hidden;height:16px}
  .bfill{height:100%;background:var(--accent);border-radius:3px}
  .bnum{width:36px;text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}
  /* opcode grid */
  #opgrid{display:grid;grid-template-columns:repeat(16,1fr);gap:3px}
  .op{aspect-ratio:1;border-radius:3px;display:flex;align-items:center;justify-content:center;
      font-size:10px;font-variant-numeric:tabular-nums;cursor:pointer;border:1px solid transparent;
      background:var(--panel2);color:#444c56;user-select:none}
  .op.used{color:#fff}
  .op.c2s{background:var(--c2s)}.op.s2c{background:var(--s2c)}.op.both{background:var(--both)}
  .op:hover{border-color:#fff}
  .op.sel{outline:2px solid #fff;outline-offset:1px}
  .legend{display:flex;gap:14px;margin-top:10px;font-size:11px;color:var(--muted);flex-wrap:wrap}
  .dot{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:middle}
  /* controls */
  .controls{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
  input[type=search],select{background:var(--panel2);border:1px solid var(--border);color:var(--txt);
      border-radius:6px;padding:7px 10px;font-size:13px}
  input[type=search]{flex:1;min-width:200px}
  .chip{background:var(--panel2);border:1px solid var(--border);color:var(--muted);border-radius:14px;
        padding:4px 11px;cursor:pointer;font-size:12px}
  .chip.active{background:var(--accent);color:#0d1117;border-color:var(--accent);font-weight:600}
  /* table */
  table{width:100%;border-collapse:collapse;font-size:12.5px}
  th,td{text-align:left;padding:7px 9px;border-bottom:1px solid var(--border);vertical-align:top}
  th{position:sticky;top:0;background:var(--panel);cursor:pointer;white-space:nowrap;user-select:none;color:var(--muted)}
  th:hover{color:var(--accent)}
  tr:hover td{background:#11151c}
  .tag{display:inline-block;padding:1px 7px;border-radius:10px;font-size:11px;font-weight:600}
  .t-c2s{background:rgba(63,185,80,.18);color:var(--c2s)}
  .t-s2c{background:rgba(210,153,34,.18);color:var(--s2c)}
  .t-both{background:rgba(188,140,255,.18);color:var(--both)}
  .mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--muted)}
  .nm{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--txt)}
  .muted{color:var(--muted)}
  .count{color:var(--muted);font-size:12px;margin-left:6px}
  .fields{font-family:ui-monospace,monospace;font-size:11px;color:var(--muted);max-width:340px}
  footer{padding:14px 20px;color:var(--muted);font-size:11px;text-align:center;border-top:1px solid var(--border)}
  .tabs{display:flex;gap:4px;margin-bottom:12px}
  .tab{padding:8px 16px;border:1px solid var(--border);border-bottom:none;border-radius:8px 8px 0 0;
       background:var(--panel2);cursor:pointer;color:var(--muted)}
  .tab.active{background:var(--panel);color:var(--txt);font-weight:600}
  .view{display:none}.view.active{display:block}
  details.fam{background:var(--panel);border:1px solid var(--border);border-radius:8px;margin-bottom:8px;padding:6px 12px}
  details.fam summary{cursor:pointer;font-weight:600;font-size:13px;display:flex;gap:10px;align-items:center}
  details.fam summary .meta{color:var(--muted);font-weight:400;font-size:12px}
</style>
</head>
<body>
<header>
  <h1>FreeRealms Packet Catalog</h1>
  <div class="sub">Reverse-engineered from FreeRealms.exe &middot; __GEN__</div>
</header>
<div class="wrap">
  <div class="cards" id="cards"></div>

  <div class="tabs">
    <div class="tab active" data-view="explorer">Packet Explorer</div>
    <div class="tab" data-view="opmap">Opcode Map</div>
    <div class="tab" data-view="families">Families</div>
  </div>

  <!-- EXPLORER -->
  <div class="view active" id="view-explorer">
    <div class="grid2">
      <div class="panel"><h2>By Direction</h2><div id="byDir"></div></div>
      <div class="panel"><h2>By Status</h2><div id="byStatus"></div></div>
    </div>
    <div class="panel" style="margin-bottom:16px"><h2>By Category</h2><div id="byCat"></div></div>

    <div class="panel">
      <div class="controls">
        <input type="search" id="q" placeholder="Search name, opcode, category, fields, notes...">
        <div class="chip dirchip active" data-dir="">All</div>
        <div class="chip dirchip" data-dir="c2s">c2s</div>
        <div class="chip dirchip" data-dir="s2c">s2c</div>
        <div class="chip dirchip" data-dir="both">both</div>
        <select id="catSel"></select>
        <span class="count" id="rowCount"></span>
      </div>
      <div style="overflow:auto;max-height:70vh">
        <table id="tbl">
          <thead><tr>
            <th data-k="opcode">Op</th>
            <th data-k="sub_opcode">Sub</th>
            <th data-k="direction">Dir</th>
            <th data-k="name">Name</th>
            <th data-k="category">Category</th>
            <th data-k="status">Status</th>
            <th data-k="handler_addr">Addr</th>
            <th data-k="fields">Fields / Notes</th>
          </tr></thead>
          <tbody id="tbody"></tbody>
        </table>
      </div>
    </div>
  </div>

  <!-- OPCODE MAP -->
  <div class="view" id="view-opmap">
    <div class="panel">
      <h2>Opcode space 0&ndash;255 &middot; click a cell to filter the explorer</h2>
      <div id="opgrid"></div>
      <div class="legend">
        <span><span class="dot" style="background:var(--c2s)"></span>c2s (client&rarr;server)</span>
        <span><span class="dot" style="background:var(--s2c)"></span>s2c (server&rarr;client)</span>
        <span><span class="dot" style="background:var(--both)"></span>both / bidirectional</span>
        <span><span class="dot" style="background:var(--panel2)"></span>unused</span>
        <span class="muted">cell number = decimal opcode; hover for details</span>
      </div>
      <div id="opdetail" style="margin-top:14px"></div>
    </div>
  </div>

  <!-- FAMILIES -->
  <div class="view" id="view-families">
    <div class="panel">
      <h2>Base*Packet families (63) &middot; inheritance &amp; architecture</h2>
      <div id="famtree"></div>
    </div>
  </div>
</div>
<footer>Self-contained dashboard &middot; data baked in &middot; no server required</footer>

<script>
const PACKETS = __PACKETS__;
const FAMILIES = __FAMILIES__;

const $ = s=>document.querySelector(s);
const el=(t,c,h)=>{const e=document.createElement(t);if(c)e.className=c;if(h!=null)e.innerHTML=h;return e;};
const dirClass=d=>d==='c2s'?'c2s':d==='s2c'?'s2c':'both';

/* ---- summary cards ---- */
function cards(){
  const c2s=PACKETS.filter(p=>p.direction==='c2s').length;
  const s2c=PACKETS.filter(p=>p.direction==='s2c').length;
  const both=PACKETS.filter(p=>p.direction==='both').length;
  const named=PACKETS.filter(p=>!p.name.startsWith('(unnamed')).length;
  const ops=new Set(PACKETS.map(p=>p.opcode)).size;
  const data=[['Total packets',PACKETS.length],['c2s',c2s],['s2c',s2c],['both',both],
              ['Distinct opcodes',ops],['Named (RTTI)',named],['Families',FAMILIES.length]];
  const w=$('#cards');
  data.forEach(([l,n])=>{const d=el('div','card');d.append(el('div','n',n),el('div','l',l));w.append(d);});
}

/* ---- horizontal bar lists ---- */
function barlist(target,counts,onClick){
  const box=$(target);box.innerHTML='';
  const max=Math.max(...counts.map(c=>c[1]),1);
  counts.forEach(([label,n])=>{
    const b=el('div','bar');
    b.append(el('div','blabel',label||'(none)'));
    const tr=el('div','btrack');const f=el('div','bfill');f.style.width=(n/max*100)+'%';tr.append(f);
    b.append(tr,el('div','bnum',n));
    if(onClick)b.onclick=()=>onClick(label);
    box.append(b);
  });
}
function groupCount(key){
  const m={};PACKETS.forEach(p=>{const k=p[key]||'';m[k]=(m[k]||0)+1;});
  return Object.entries(m).sort((a,b)=>b[1]-a[1]);
}

/* ---- table state ---- */
let state={q:'',dir:'',cat:'',sortK:'opcode',sortAsc:true};
function filtered(){
  let r=PACKETS.slice();
  if(state.dir)r=r.filter(p=>p.direction===state.dir);
  if(state.cat)r=r.filter(p=>(p.category||'')===state.cat);
  if(state.q){const q=state.q.toLowerCase();
    r=r.filter(p=>['name','category','status','fields','notes','handler_addr','rtti_addr']
      .some(k=>(p[k]||'').toLowerCase().includes(q))
      || String(p.opcode).includes(q) || ('op'+p.opcode)===q
      || (p.opcode!=null && '0x'+p.opcode.toString(16)===q));
  }
  const k=state.sortK,a=state.sortAsc?1:-1;
  r.sort((x,y)=>{let xv=x[k],yv=y[k];
    if(k==='opcode'||k==='sub_opcode'){xv=xv==null?-1:xv;yv=yv==null?-1:yv;return (xv-yv)*a;}
    return String(xv).localeCompare(String(yv))*a;});
  return r;
}
function hx(p){return p.opcode==null?'':'0x'+p.opcode.toString(16);}
function renderTable(){
  const rows=filtered();
  $('#rowCount').textContent=rows.length+' / '+PACKETS.length+' packets';
  const tb=$('#tbody');tb.innerHTML='';
  const frag=document.createDocumentFragment();
  rows.forEach(p=>{
    const tr=document.createElement('tr');
    const sub=p.sub_opcode==null?'':p.sub_opcode;
    const fn=p.fields||'';const nt=p.notes||'';
    const extra=fn+(fn&&nt?' &middot; ':'')+(nt?'<span class="muted">'+esc(nt)+'</span>':'');
    tr.innerHTML=
      `<td class="mono" title="${hx(p)}">${p.opcode==null?'':p.opcode}</td>`+
      `<td class="mono">${sub}</td>`+
      `<td><span class="tag t-${dirClass(p.direction)}">${p.direction}</span></td>`+
      `<td class="nm">${esc(p.name)}</td>`+
      `<td>${esc(p.category||'')}</td>`+
      `<td class="muted">${esc(p.status||'')}</td>`+
      `<td class="mono">${esc(p.handler_addr||'')}</td>`+
      `<td class="fields">${extra}</td>`;
    frag.append(tr);
  });
  tb.append(frag);
}
function esc(s){return String(s).replace(/[&<>]/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[m]));}

/* ---- category select ---- */
function fillCat(){
  const cats=[...new Set(PACKETS.map(p=>p.category||''))].filter(Boolean).sort();
  const s=$('#catSel');s.innerHTML='<option value="">All categories</option>'+
    cats.map(c=>`<option value="${c}">${c}</option>`).join('');
}

/* ---- opcode grid ---- */
function opgrid(){
  const map={};
  PACKETS.forEach(p=>{if(p.opcode==null)return;
    if(!map[p.opcode])map[p.opcode]={dirs:new Set(),items:[]};
    map[p.opcode].dirs.add(p.direction);map[p.opcode].items.push(p);});
  const g=$('#opgrid');g.innerHTML='';
  for(let i=0;i<256;i++){
    const cell=el('div','op',i);
    const m=map[i];
    if(m){
      const d=m.dirs;const cls=d.size>1?'both':[...d][0];
      cell.classList.add('used',cls==='c2s'?'c2s':cls==='s2c'?'s2c':'both');
      cell.title=`op ${i} (0x${i.toString(16)}) — ${m.items.length} packet(s)\\n`+
                 m.items.slice(0,12).map(p=>'  '+p.name).join('\\n')+(m.items.length>12?'\\n  ...':'');
      cell.onclick=()=>showOp(i,m,cell);
    }else{cell.title=`op ${i} (0x${i.toString(16)}) — unused`;}
    g.append(cell);
  }
}
function showOp(i,m,cell){
  document.querySelectorAll('.op.sel').forEach(e=>e.classList.remove('sel'));
  cell.classList.add('sel');
  const d=$('#opdetail');
  d.innerHTML=`<h2 style="text-transform:none;color:var(--txt)">Opcode ${i} (0x${i.toString(16)}) — ${m.items.length} packet(s)</h2>`;
  const t=el('table');t.innerHTML='<thead><tr><th>Sub</th><th>Dir</th><th>Name</th><th>Category</th><th>Fields/Notes</th></tr></thead>';
  const tb=el('tbody');
  m.items.sort((a,b)=>(a.sub_opcode??-1)-(b.sub_opcode??-1)).forEach(p=>{
    const tr=document.createElement('tr');
    tr.innerHTML=`<td class="mono">${p.sub_opcode??''}</td>`+
      `<td><span class="tag t-${dirClass(p.direction)}">${p.direction}</span></td>`+
      `<td class="nm">${esc(p.name)}</td><td>${esc(p.category||'')}</td>`+
      `<td class="fields">${esc(p.fields||'')} <span class="muted">${esc(p.notes||'')}</span></td>`;
    tb.append(tr);
  });
  t.append(tb);d.append(t);
  const link=el('div','muted','Tip: switch to Packet Explorer and search "op'+i+'" to filter.');
  link.style.marginTop='8px';d.append(link);
}

/* ---- families ---- */
function families(){
  const byOp={};PACKETS.forEach(p=>{(byOp[p.opcode]=byOp[p.opcode]||[]).push(p);});
  const box=$('#famtree');
  // sort: known opcode first, then name
  const fam=FAMILIES.slice().sort((a,b)=>{
    const ao=a.opcode==null?9999:a.opcode,bo=b.opcode==null?9999:b.opcode;
    return ao-bo || a.family.localeCompare(b.family);});
  fam.forEach(f=>{
    const d=el('details','fam');
    const op=f.opcode==null?'—':f.opcode+' (0x'+f.opcode.toString(16)+')';
    const members=(f.opcode!=null?(byOp[f.opcode]||[]):[]);
    const arch = (f.status==='opcode_only')?'single-class / runtime subop'
               : (f.status==='c2s_done'||f.status==='s2c_done'||f.status==='subop_verified')?'derived-per-subop'
               : f.status;
    d.innerHTML=`<summary>${esc(f.family)}<span class="meta">op ${op} &middot; ${esc(f.status)} &middot; `+
      `${members.length} pkt(s) &middot; <span class="mono">${esc(f.ctor_addr||'')}</span></span></summary>`;
    const note=el('div','muted');note.style.margin='6px 0 8px';note.textContent=f.notes||'';
    d.append(note);
    if(members.length){
      const t=el('table');t.innerHTML='<thead><tr><th>Sub</th><th>Dir</th><th>Name</th><th>Fields</th></tr></thead>';
      const tb=el('tbody');
      members.sort((a,b)=>(a.sub_opcode??-1)-(b.sub_opcode??-1)).forEach(p=>{
        const tr=document.createElement('tr');
        tr.innerHTML=`<td class="mono">${p.sub_opcode??''}</td>`+
          `<td><span class="tag t-${dirClass(p.direction)}">${p.direction}</span></td>`+
          `<td class="nm">${esc(p.name)}</td><td class="fields">${esc(p.fields||'')}</td>`;
        tb.append(tr);
      });
      t.append(tb);d.append(t);
    }
    box.append(d);
  });
}

/* ---- wire up ---- */
function init(){
  cards();
  barlist('#byDir',[['c2s',PACKETS.filter(p=>p.direction==='c2s').length],
                    ['s2c',PACKETS.filter(p=>p.direction==='s2c').length],
                    ['both',PACKETS.filter(p=>p.direction==='both').length]],
          d=>{setDir(d);switchView('explorer');});
  barlist('#byStatus',groupCount('status'),s=>{$('#q').value=s;state.q=s;renderTable();switchView('explorer');});
  barlist('#byCat',groupCount('category'),c=>{state.cat=c;$('#catSel').value=c;renderTable();switchView('explorer');});
  fillCat();renderTable();opgrid();families();

  $('#q').addEventListener('input',e=>{state.q=e.target.value;renderTable();});
  $('#catSel').addEventListener('change',e=>{state.cat=e.target.value;renderTable();});
  document.querySelectorAll('.dirchip').forEach(ch=>ch.onclick=()=>setDir(ch.dataset.dir));
  document.querySelectorAll('th[data-k]').forEach(th=>th.onclick=()=>{
    const k=th.dataset.k;if(state.sortK===k)state.sortAsc=!state.sortAsc;else{state.sortK=k;state.sortAsc=true;}
    renderTable();});
  document.querySelectorAll('.tab').forEach(t=>t.onclick=()=>switchView(t.dataset.view));
}
function setDir(d){state.dir=d;document.querySelectorAll('.dirchip').forEach(c=>c.classList.toggle('active',c.dataset.dir===d));renderTable();}
function switchView(v){
  document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('active',t.dataset.view===v));
  document.querySelectorAll('.view').forEach(x=>x.classList.toggle('active',x.id==='view-'+v));
}
init();
</script>
</body>
</html>
"""

html = (html.replace("__PACKETS__", json.dumps(packets))
            .replace("__FAMILIES__", json.dumps(families))
            .replace("__GEN__", f"{len(packets)} packets, {len(families)} families &middot; generated {generated}"))

with open(OUT, "w") as f:
    f.write(html)
print("Wrote", OUT, f"({len(html)} bytes, {len(packets)} packets, {len(families)} families)")
