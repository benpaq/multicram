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
"""

SHELL_BODY = r"""
<header class="top">
  <div class="mark"><span class="lamp" id="lamp"></span>Multicram</div>
  <div class="roles">
    <div class="seg" role="tablist" aria-label="Role"><button role="tab" data-role="host" aria-pressed="false">Host</button><button role="tab" data-role="guest" aria-pressed="false">Guest</button><button role="tab" data-role="record" aria-pressed="false">Record</button></div>
    <button type="button" class="info" data-tip="Host or Guest|Host: your OBS goes live and your guest's video comes in to you. Guest: you're joining someone else's show and your video goes out to them. Record: offline multicam recordings where everyone records locally in full quality. Most people only ever use one tab. The dot turns green while that side is running and red while it's on air.">i</button>
  </div>
  <span id="themeSwitch"></span>
  <button type="button" class="info" data-tip="Theme|Auto follows your Windows light/dark setting. Light and Dark force one. This applies to the whole app and the OBS dock.">i</button>
</header>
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
"""

SHELL_HTML = ("<!DOCTYPE html><html lang=\"en\" data-theme=\"dark\"><head><meta charset=\"utf-8\"><title>Multicram</title>"
              "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><style>" + THEME_CSS + SHELL_CSS +
              "</style></head><body>" + SHELL_BODY + "<script>" + THEME_JS + SHELL_JS + "</script></body></html>")
