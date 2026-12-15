"""The one Multicram window: Host and Guest tabs around the two pages."""
from common.ui_theme import THEME_CSS, THEME_JS

SHELL_CSS = r"""
html,body{height:100%}
body{padding:0;display:flex;flex-direction:column;min-height:0;height:100vh;overflow:hidden}
.top{padding:12px 14px 0;margin:0;flex-wrap:wrap}
.roles{display:flex;align-items:center;gap:4px}
.roles .seg button{display:inline-flex;align-items:center;gap:7px;padding:5px 16px;font-size:14px}
.roles .seg button::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--line)}
.roles .seg button.ok::before{background:var(--green)} .roles .seg button.live::before{background:var(--red)}
.frames{flex:1;position:relative;min-height:0}
.frames iframe{position:absolute;inset:0;width:100%;height:100%;border:0;background:var(--bg)}
.frames iframe[hidden]{display:none}
.chooser[hidden]{display:none}
.chooser{position:absolute;inset:0;background:var(--bg);display:grid;place-items:center;padding:20px;z-index:5}
.chooser .inner{max-width:640px;width:100%}
.chooser h1{font:700 34px/1.05 var(--cond);margin:0 0 6px;letter-spacing:-.01em}
.chooser p{color:var(--dim);margin:0 0 18px}
.choices{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px}
@media (max-width:560px){.choices{grid-template-columns:1fr}}
.choice{display:flex;flex-direction:column;justify-content:flex-start;text-align:left;border:1px solid var(--line);background:var(--panel);border-radius:var(--r-panel);padding:18px;cursor:pointer;box-shadow:var(--shadow)}
.choice:hover{border-color:var(--ink)}
.choice b{display:block;font:700 24px/1 var(--cond);margin-bottom:8px}
.choice span{color:var(--dim);font-size:14px}
.upd{position:relative}
.upd>button{padding:5px 12px;font-size:14px;display:inline-flex;align-items:center;gap:7px}
.upd>button.new{background:var(--green);border-color:var(--green);color:#fff;font-weight:600}
.upd>button.new::before{content:"";width:8px;height:8px;border-radius:50%;background:#fff}
.updp{position:absolute;right:0;top:calc(100% + 8px);width:min(380px,92vw);z-index:20;background:var(--panel);border:1px solid var(--line);border-radius:var(--r-panel);padding:16px;box-shadow:var(--shadow)}
.updp[hidden]{display:none}
.updp h3{font:700 24px/1.05 var(--cond);margin:0 0 6px}
.updp .notes{white-space:pre-wrap;font-size:14px;max-height:180px;overflow:auto;background:var(--well,var(--bg));border:1px solid var(--line-soft);border-radius:8px;padding:10px;margin:10px 0}
.updp .bar{height:8px;border-radius:4px;background:var(--line-soft);overflow:hidden;margin:10px 0}
.updp .bar i{display:block;height:100%;background:var(--green);width:0}
.updp .row{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.updp .err{color:var(--red);font-size:14px;margin-top:8px}
.pbar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:8px 16px;border-bottom:1px solid var(--line);background:var(--panel);font-size:14px}
.pbar[hidden]{display:none}
.pbar b{font-weight:600}
.pbar .grow{flex:1;min-width:200px}
.pbar button{padding:4px 12px;font-size:14px}
.updm{position:fixed;inset:0;z-index:40;display:grid;place-items:center;padding:16px;background:rgba(8,10,14,.55)}
.updm[hidden]{display:none}
.updm .box{width:min(460px,100%);max-height:88vh;overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:var(--r-panel);padding:20px;box-shadow:var(--shadow)}
.updm h2{display:flex;align-items:center;gap:10px;font:700 30px/1.05 var(--cond);margin:0 0 6px}
.updm h2 i{width:12px;height:12px;border-radius:50%;background:var(--green);flex:none}
.updm .notes{white-space:pre-wrap;font-size:14px;max-height:200px;overflow:auto;background:var(--well,var(--bg));border:1px solid var(--line-soft);border-radius:8px;padding:10px;margin:12px 0}
.updm .bar{height:8px;border-radius:4px;background:var(--line-soft);overflow:hidden;margin:12px 0}
.updm .bar i{display:block;height:100%;background:var(--green);width:0}
.updm .row{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;margin-top:14px}
.updm .err{color:var(--red);font-size:14px;margin-top:8px}
"""

SHELL_BODY = r"""
<header class="top">
  <div class="mark"><span class="lamp" id="lamp"></span>Multicram</div>
  <div class="roles">
    <div class="seg" role="tablist" aria-label="Role"><button role="tab" data-role="host" aria-pressed="false">Host</button><button role="tab" data-role="guest" aria-pressed="false">Guest</button><button role="tab" data-role="record" aria-pressed="false">Record</button></div>
    <button type="button" class="info" data-tip="Host or Guest|Host: your OBS goes live and your guest's video comes in to you. Guest: you're joining someone else's show and your video goes out to them. Record: offline multicam recordings where everyone records locally in full quality. Most people only ever use one tab. The dot turns green while that side is running and red while it's on air.">i</button>
  </div>
  <div class="upd"><button type="button" class="btn" id="upd" aria-expanded="false" aria-controls="updp">Check for updates</button>
    <div class="updp" id="updp" hidden role="dialog" aria-labelledby="upd_t">
      <h3 id="upd_t"></h3><div class="small dim" id="upd_sub"></div>
      <div class="notes" id="upd_notes" hidden></div>
      <div class="bar" id="upd_bar" hidden><i id="upd_fill"></i></div>
      <div class="err" id="upd_err" hidden></div>
      <div class="row"><button type="button" class="btn primary" id="upd_go" hidden>Install and restart</button><button type="button" class="btn" id="upd_again">Check again</button><a class="btn" id="upd_site" target="_blank" rel="noopener" hidden>Open downloads page</a></div>
    </div></div>
  <span id="themeSwitch"></span>
  <button type="button" class="info" data-tip="Theme|Auto follows your Windows light/dark setting. Light and Dark force one. This applies to the whole app and the OBS dock.">i</button>
</header>
<div class="pbar" id="pbar" hidden role="status"><span class="grow" id="pbar_t"></span>
  <button type="button" class="btn primary" id="pbar_go" hidden>Install</button><button type="button" class="btn" id="pbar_x">Hide</button></div>
<div class="updm" id="updm" hidden><div class="box" role="dialog" aria-modal="true" aria-labelledby="updm_t">
  <h2 id="updm_t"><i aria-hidden="true"></i><span id="updm_name"></span></h2>
  <div class="small dim" id="updm_sub"></div>
  <div class="notes" id="updm_notes" hidden></div>
  <div class="bar" id="updm_bar" hidden><i id="updm_fill"></i></div>
  <div class="err" id="updm_err" hidden></div>
  <div class="row"><button type="button" class="btn" id="updm_later">Later</button><button type="button" class="btn primary" id="updm_go">Install and restart</button></div>
</div></div>
<div class="frames">
  <iframe id="f_host" title="Host" src="/host/?embedded=1" hidden></iframe>
  <iframe id="f_guest" title="Guest" src="/guest/?embedded=1" hidden></iframe>
  <iframe id="f_record" title="Record" src="/record/?embedded=1" hidden></iframe>
  <div class="chooser" id="chooser" hidden><div class="inner">
    <h1>Welcome to Multicram</h1>
    <p>Which side are you on? You can switch any time with the Host and Guest tabs at the top.</p>
    <div class="choices">
      <button class="choice" data-pick="host"><b>I'm hosting</b><span>My OBS goes live. My guest's gameplay and cam come to me, and cameras switch to whoever's talking.</span></button>
      <button class="choice" data-pick="guest"><b>I'm a guest</b><span>I'm joining someone else's show. I'll paste their invite code and my scenes get sent to them.</span></button>
      <button class="choice" data-pick="record"><b>I'm recording</b><span>Offline multicam: everyone records their own game, cam and mic in full quality, started together.</span></button>
    </div>
  </div></div>
</div>
"""

SHELL_JS = r"""
const $=id=>document.getElementById(id);
let tab=null;
const post=o=>fetch('/app/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(o)}).catch(()=>{});
function show(t,save){tab=t;$('chooser').hidden=true;
  for(const r of ['host','guest','record']){$('f_'+r).hidden=r!==t;document.querySelector(`[data-role=${r}]`).setAttribute('aria-pressed',r===t)}
  if(save)post({tab:t})}
document.querySelectorAll('[data-role]').forEach(b=>b.onclick=()=>show(b.dataset.role,true));
document.querySelectorAll('[data-pick]').forEach(b=>b.onclick=()=>show(b.dataset.pick,true));
$('themeSwitch').outerHTML=THEME_SWITCH;
Theme.init(p=>post({theme:p}));Tips.init();
async function poll(){
  try{const s=await (await fetch('/app/status',{cache:'no-store'})).json();
    if(s.theme!==Theme.pref)Theme.apply(s.theme);
    if(tab===null){if(s.tab)show(s.tab,false);else $('chooser').hidden=false}
    const hb=document.querySelector('[data-role=host]'),gb=document.querySelector('[data-role=guest]'),rb=document.querySelector('[data-role=record]');
    rb.className=s.rec_recording?'live':(s.rec_active?'ok':'');
    hb.className=s.host_on_air?'live':(s.host_enabled?'ok':'');gb.className=s.guest_live?'live':(s.guest_active?'ok':'');
    $('lamp').className='lamp'+(s.host_on_air||s.guest_live||s.rec_recording?' live':(s.host_enabled||s.guest_active||s.rec_active?' ok':''));
  }catch(e){}
  setTimeout(poll,500)}
poll();

/* ---------- OBS plugin notices (only when it needs something from you) ---------- */
let pHidden='',pBusy=false;
function renderPlugin(p){
  const bar=$('pbar');if(!p||!p.bundled){bar.hidden=true;return}
  let key='',html='',go=false;
  if(p.error){key='err';html=esc(p.error)}
  else if(p.obs_too_old){key='old';html='<b>Update OBS</b> to version 31 or newer to use Multicram’s OBS plugin (dock, hotkeys, automatic mono). Everything else still works.'}
  else if(p.needs_admin){key='admin';go=true;html='<b>Multicram’s OBS plugin</b> needs your OK to go into OBS’s plugin folder. Windows will ask once.'}
  else if(p.restart_obs){key='restart';html='<b>Restart OBS</b> to turn on Multicram’s OBS plugin: a Multicram dock, OBS hotkeys and automatic mono mics.'}
  bar.hidden=!key||pHidden===key;if(bar.hidden)return;
  $('pbar_t').innerHTML=html;$('pbar_go').hidden=!go;$('pbar_go').disabled=pBusy;bar.dataset.key=key}
$('pbar_x').onclick=()=>{pHidden=$('pbar').dataset.key;$('pbar').hidden=true};
$('pbar_go').onclick=async()=>{pBusy=true;$('pbar_go').disabled=true;try{const r=await upost('/app/plugin/install');if(!r.ok)$('pbar_t').textContent=r.error}catch(e){}setTimeout(()=>{pBusy=false},8000)};

/* ---------- Check for updates ---------- */
let U=null,updErr='';
const upost=p=>fetch(p,{method:'POST'}).then(r=>r.json());
let popped=null,modalOpen=false;
function renderModal(){
  const u=U,m=$('updm');m.hidden=!modalOpen;if(!modalOpen||!u)return;
  $('updm_name').textContent=u.restarting?'Restarting…':(u.installing?'Downloading '+(u.latest_name||'the update')+'…':(u.latest_name||'A new build')+' is out');
  $('updm_sub').textContent=u.restarting?'Multicram will open again in a moment.':(u.installing?'This takes a few seconds.':'You have build '+u.build+'. Installing closes Multicram, updates it and opens it again; your settings stay.');
  $('updm_notes').hidden=!(u.notes&&!u.installing&&!u.restarting);$('updm_notes').textContent=u.notes||'';
  $('updm_bar').hidden=!(u.installing||u.restarting);$('updm_fill').style.width=(u.restarting?100:(u.progress||0))+'%';
  const err=updErr||u.error;$('updm_err').hidden=!err;$('updm_err').textContent=err||'';
  $('updm_go').hidden=$('updm_later').hidden=!!(u.installing||u.restarting);
}
function maybePop(s){
  const u=s.update;if(!u||!u.available||!u.frozen||u.installing||u.restarting||s.update_busy)return;
  if(popped===u.latest)return;popped=u.latest;modalOpen=true;$('updp').hidden=true;renderModal();$('updm_go').focus()}
function renderUpd(){
  const u=U;if(!u)return;renderModal();
  const b=$('upd');b.className='btn'+(u.available?' new':'');b.textContent=u.checking?'Checking…':(u.installing?'Updating…':(u.available?'Update available':'Check for updates'));
  if($('updp').hidden)return;
  let t,sub='';
  if(u.restarting){t='Restarting…';sub='Multicram will open again in a moment.'}
  else if(u.checking)t='Checking…';
  else if(u.installing)t='Downloading '+(u.latest_name||'the update')+'…';
  else if(u.available){t=(u.latest_name||'A new build')+' is out';sub='You have build '+u.build+'. Installing closes Multicram, updates it and opens it again; your settings stay.'}
  else if(!u.frozen){t='Running from source';sub='Updates install themselves in the Multicram you install from the downloads page.'}
  else if(u.latest!=null){t='You’re up to date';sub='Build '+u.build+' is the newest.'}
  else{t='Check for updates';sub='You have build '+u.build+'.'}
  $('upd_t').textContent=t;$('upd_sub').textContent=sub;
  $('upd_notes').hidden=!(u.available&&u.notes);$('upd_notes').textContent=u.notes||'';
  $('upd_bar').hidden=!u.installing;$('upd_fill').style.width=(u.progress||0)+'%';
  const err=updErr||u.error;$('upd_err').hidden=!err;$('upd_err').textContent=err||'';
  $('upd_go').hidden=!(u.available&&u.frozen)||u.installing;$('upd_go').disabled=u.installing;
  $('upd_again').hidden=u.installing||u.checking||u.restarting;
  $('upd_site').href=u.page;$('upd_site').hidden=!(err||!u.frozen);
}
async function updCheck(){updErr='';U=Object.assign({},U||{},{checking:true});renderUpd();try{U=await upost('/app/update/check')}catch(e){updErr='Couldn’t reach Multicram.'}renderUpd()}
$('upd').onclick=()=>{const p=$('updp'),open=p.hidden;p.hidden=!open;$('upd').setAttribute('aria-expanded',open);if(open)updCheck()};
$('upd_again').onclick=updCheck;
async function updInstall(){updErr='';$('upd_go').disabled=$('updm_go').disabled=true;
  try{const r=await upost('/app/update/install');if(!r.ok)updErr=r.error}catch(e){}
  $('upd_go').disabled=$('updm_go').disabled=false;renderUpd()}
$('upd_go').onclick=updInstall;$('updm_go').onclick=updInstall;
$('updm_later').onclick=()=>{modalOpen=false;updErr='';renderModal()};
document.addEventListener('click',e=>{if(!e.target.closest('.upd'))$('updp').hidden=true});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){$('updp').hidden=true;if(modalOpen&&U&&!U.installing&&!U.restarting){modalOpen=false;renderModal()}}});
(function updLoop(){fetch('/app/status',{cache:'no-store'}).then(r=>r.json()).then(s=>{if(s.update){U=s.update;maybePop(s);renderUpd()}renderPlugin(s.plugin)}).catch(()=>{}).finally(()=>setTimeout(updLoop,1000))})();
"""

SHELL_HTML = ("<!DOCTYPE html><html lang=\"en\" data-theme=\"dark\"><head><meta charset=\"utf-8\"><title>Multicram</title>"
              "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><style>" + THEME_CSS + SHELL_CSS +
              "</style></head><body>" + SHELL_BODY + "<script>" + THEME_JS + SHELL_JS + "</script></body></html>")
