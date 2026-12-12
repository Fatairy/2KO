/* ======================================================================
   2KO UI directions: switcher, entrance stagger, change flash.
   Runs after the v8 page script; wraps render() and openItem().
   ====================================================================== */
(function(){
let introT;
const THEMES = [
  {id:'1', name:'Cobalt Calm',  sw:['#F6F7F9','#2952CC','#0D7A5F','#F2CF84','#C0263F'],
   d:'Slate greys, cobalt for “needs you”. Geist. Calm motion: days wipe in, a cobalt ring marks what changed.'},
  {id:'2', name:'Night Shift',  sw:['#0B0F14','#38D0F0','#3FC79A','#F2A93B','#FF5C7A'],
   d:'Dark ops console, cyan for “needs you”. Inter + JetBrains Mono. Fast scan motion, glowing now-line, open questions pulse.'},
  {id:'3', name:'Mono Signal',  sw:['#FFFFFF','#0A0A0A','#E8E8E8','#FFE14D','#D03A0C'],
   d:'Black and white; covered days are grey, so only risk has colour. Source Sans 3. No entrance; changes get a yellow marker swipe.'},
  {id:'4', name:'Horizon',      sw:['#F5F6F7','#0064D9','#256F3A','#F5D97A','#AA0808'],
   d:'Close to SAP Fiori Horizon. Noto Sans, round corners, soft shadows. Standard motion: rows fade up, changes pulse.'},
  {id:'5', name:'Harbour',      sw:['#0B1F3A','#5B3FD9','#0B7C74','#FFD166','#E5484D'],
   d:'Navy header, violet for “needs you”, teal covered, coral short. Manrope. Lively: days pop in, ribbons pour, bells wiggle, springy panel.'},
];
const root = document.documentElement;
const saved = (location.hash.match(/t=(\d)/)||[])[1] || localStorage.getItem('2ko-ui-theme') || '1';
root.dataset.theme = THEMES.some(t=>t.id===saved) ? saved : '1';
root.dataset.motion = localStorage.getItem('2ko-ui-motion') || 'full';

/* ---- stagger indices for the entrance ---- */
function index(){
  document.querySelectorAll('#gantt .row.part').forEach((row,ri)=>{
    row.style.setProperty('--row', ri);
    row.querySelectorAll('.rq').forEach(el=>{ const l=parseFloat((el.style.left.match(/([\d.]+)%/)||[])[1]||0); el.style.setProperty('--col', Math.round(l/100*18)); el.style.setProperty('--row', ri); });
  });
  document.querySelectorAll('#gantt .sb').forEach(el=>{ const l=parseFloat(el.style.left)||0; el.style.setProperty('--col', Math.round(l/100*18)); });
  document.querySelectorAll('#needs .nchip').forEach((el,i)=>el.style.setProperty('--col', i));
}
function replay(){
  document.body.classList.remove('intro'); void document.body.offsetWidth;
  index(); document.body.classList.add('intro');
  clearTimeout(introT); introT = setTimeout(()=>document.body.classList.remove('intro'), 2600);
}

/* ---- change flash: compare what is on screen before and after a render ---- */
function partOf(el){ return el.closest('.row')?.querySelector('.nm')?.textContent || ''; }
const cls = el => el.className.replace(/\s*\bchg\b/g,'');
function snap(){
  const m = new Map();
  document.querySelectorAll('#gantt .row.part').forEach(row=>{
    const nm = row.querySelector('.nm')?.textContent || '';
    row.querySelectorAll('.rq').forEach(el=>m.set('rq|'+nm+'|'+el.style.left, el.innerHTML.replace(/id="[^"]*"/g,'')));
    const b = row.querySelector('.bell'); m.set('bell|'+nm, b ? cls(b)+b.textContent : 'none');
  });
  document.querySelectorAll('#gantt .sb').forEach(el=>m.set('sb|'+el.id, cls(el)+'|'+el.innerHTML));
  document.querySelectorAll('#needs .nchip').forEach((el,i)=>m.set('nc|'+el.textContent.slice(0,40), cls(el)));
  return m;
}
function flash(before){
  const after = snap(), hit = [];
  document.querySelectorAll('#gantt .row.part').forEach(row=>{
    const nm = row.querySelector('.nm')?.textContent || '';
    row.querySelectorAll('.rq').forEach(el=>{ const k='rq|'+nm+'|'+el.style.left; if(before.has(k) && before.get(k)!==after.get(k)) hit.push(el); });
    const b = row.querySelector('.bell'), k='bell|'+nm; if(b && before.has(k) && before.get(k)!==after.get(k)) hit.push(b);
  });
  document.querySelectorAll('#gantt .sb').forEach(el=>{ const k='sb|'+el.id; if(before.has(k) && before.get(k)!==after.get(k)) hit.push(el); });
  document.querySelectorAll('#needs .nchip').forEach(el=>{ const k='nc|'+el.textContent.slice(0,40); if(before.has(k) && before.get(k)!==after.get(k)) hit.push(el); });
  hit.forEach((el,i)=>{ el.classList.remove('chg'); void el.offsetWidth; el.style.animationDelay = (i*45)+'ms'; el.classList.add('chg');
    setTimeout(()=>{ el.classList.remove('chg'); el.style.animationDelay=''; }, 3200 + i*45); });
  return hit.length;
}

/* ---- wrap the page's render and openItem ---- */
const _render = window.render;
window.__ui = {snap:()=>snap(), flash:(b)=>flash(b)};
window.render = render = function(){
  const before = snap();
  document.body.classList.remove('intro'); clearTimeout(introT);
  _render.apply(this, arguments);
  index();
  setTimeout(()=>flash(before), 40);
};
const _open = window.openItem;
window.openItem = openItem = function(id){
  const dr = document.getElementById('drawer'), wasOpen = dr.classList.contains('on');
  _open.apply(this, arguments);
  if(!wasOpen || true){ dr.classList.remove('opening'); void dr.offsetWidth; dr.classList.add('opening'); clearTimeout(dr._t); dr._t=setTimeout(()=>dr.classList.remove('opening'), 1600); }
};

/* ---- dock ---- */
const dock = document.createElement('div'); dock.id='dock';
function dockHTML(){
  const t = THEMES.find(x=>x.id===root.dataset.theme);
  return `<div class="hd">UI direction <span class="faint" style="font-weight:400">${t.id} / 5</span><button class="tg" title="Hide">${dock.classList.contains('min')?'▴':'▾'}</button></div>
  <div class="body">
    <div class="th">${THEMES.map(x=>`<button data-t="${x.id}" class="${x.id===t.id?'on':''}" title="${x.name}"><i>${x.sw.map(c=>`<b style="background:${c};box-shadow:inset 0 0 0 1px rgba(0,0,0,.12)"></b>`).join('')}</i>${x.id} ${x.name.split(' ')[0]}</button>`).join('')}</div>
    <div class="nm">${t.id} · ${t.name}</div><div class="ds">${t.d}</div>
    <div class="mo">Motion <span class="seg">${['full','subtle','off'].map(m=>`<button data-m="${m}" class="${root.dataset.motion===m?'on':''}">${m[0].toUpperCase()+m.slice(1)}</button>`).join('')}</span><button class="rp" title="Replay the entrance">▶ Replay</button></div>
    <div class="hint">Approve a card to see what changed light up. Keys: <span class="mono">[</span> <span class="mono">]</span> switch direction.</div>
  </div>`;
}
function paintDock(){ dock.innerHTML = dockHTML(); }
function setTheme(id){
  root.dataset.theme = id; localStorage.setItem('2ko-ui-theme', id); history.replaceState(null,'','#t='+id);
  paintDock(); _render(); index(); if(root.dataset.motion==='full') replay();
}
dock.addEventListener('click', e=>{
  const b = e.target.closest('button'); if(!b) return;
  if(b.dataset.t) setTheme(b.dataset.t);
  else if(b.dataset.m){ root.dataset.motion=b.dataset.m; localStorage.setItem('2ko-ui-motion', b.dataset.m); paintDock(); }
  else if(b.classList.contains('rp')) replay();
  else if(b.classList.contains('tg')){ dock.classList.toggle('min'); paintDock(); }
});
document.addEventListener('keydown', e=>{
  if(e.target.matches('textarea,input')) return;
  if(e.key===']'||e.key==='['){ const i=THEMES.findIndex(x=>x.id===root.dataset.theme); setTheme(THEMES[(i+(e.key===']'?1:4))%5].id); }
});
document.body.appendChild(dock); paintDock();
_render(); index();
if(root.dataset.motion==='full') replay();
})();
