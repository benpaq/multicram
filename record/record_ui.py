"""Record tab: offline multicam recordings (host + up to 5 guests, everyone records locally)."""
import json

from common.ui_theme import THEME_CSS, THEME_JS

PAGE_CSS = r"""
body{max-width:1200px;margin:0 auto}
.choices{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media (max-width:620px){.choices{grid-template-columns:1fr}}
.choice{text-align:left;border:1px solid var(--line);background:var(--panel);border-radius:var(--r-panel);padding:16px;cursor:pointer;box-shadow:var(--shadow)}
.choice:hover{border-color:var(--ink)}
.choice[aria-pressed=true]{border:2px solid var(--ink)}
.choice b{display:block;font:700 22px/1.1 var(--cond);margin-bottom:6px}
.choice span{color:var(--dim);font-size:14px}
.choice .shape{display:flex;gap:4px;margin-bottom:10px}
.choice .shape i{display:block;height:28px;border-radius:3px;background:var(--line)}
.cols{display:grid;gap:0 12px}
@media (min-width:900px){.cols{grid-template-columns:420px 1fr}}
.fieldrow{display:flex;align-items:center}.fieldrow label.f{flex:1}
.seg.modes{flex-wrap:wrap;border-radius:12px}.seg.modes button{padding:5px 11px}
select.pick{margin-top:8px}
.inline{display:flex;gap:8px}.inline input{flex:1}
.recbtn{font:700 26px/1 var(--cond);padding:16px 22px;border-radius:var(--r-panel);border:0;cursor:pointer;background:var(--red);color:#fff;width:100%}
.recbtn[disabled]{opacity:.45;cursor:not-allowed}
.recbtn.stop{background:var(--ink);color:var(--on-ink)}
.clock{font:700 34px/1 var(--cond)}
.clock.rec{color:var(--red)}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px}
.tile{background:var(--panel);border:1px solid var(--line-soft);border-radius:var(--r-panel);padding:10px}
.tile.rec{border-color:var(--red)}
.tile .thumb{position:relative;background:#0E1014;border-radius:7px;overflow:hidden;aspect-ratio:16/9}
.tile.double .thumb{aspect-ratio:32/9}
.tile .thumb img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
.tile .thumb .none{position:absolute;inset:0;display:grid;place-items:center;color:#8B93A3;font-size:13px}
.tile .head{display:flex;align-items:center;gap:8px;margin:8px 0 4px}
.tile .head b{font-size:15px;margin-right:auto}
.dot{width:10px;height:10px;border-radius:50%;background:var(--line);display:inline-block}
.dot.rec{background:var(--red);box-shadow:0 0 0 3px var(--red-glow)}
.dot.ok{background:var(--green)}.dot.wait{background:var(--amber)}
.mrow{display:grid;grid-template-columns:44px 1fr 52px;gap:8px;align-items:center;margin:4px 0;font-size:12px;color:var(--dim)}
.mrow .meter i{opacity:1;background:var(--green)}
.mrow .meter.hot i{background:var(--red)}
.facts{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:var(--dim);margin-top:4px}
.facts .bad{color:var(--red);font-weight:600}
.problems{font-size:13px;color:var(--dim);margin-top:8px}
.problems li{margin:2px 0}
.summary td{padding:4px 10px 4px 0;font-size:13px;vertical-align:top}
.summary th{text-align:left;font-size:12px;color:var(--dim);padding-right:10px}
.screen{position:relative;background:#0E1014;border-radius:8px;overflow:hidden;aspect-ratio:16/9;margin-top:8px}
.screen.double{aspect-ratio:32/9}
.screen img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
.bigstat{border-radius:var(--r-panel);padding:18px 16px;margin-bottom:12px;background:var(--panel);border:1px solid var(--line-soft)}
.bigstat .big{font:700 30px/1 var(--cond)}
.bigstat.rec{background:var(--red);border-color:var(--red);color:#fff}
.bigstat.ready{background:var(--green);border-color:var(--green);color:#fff}
.bigstat .sub{display:block;margin-top:6px;font-size:15px;opacity:.9}
.cdwrap{position:fixed;inset:0;z-index:60;display:grid;place-content:center;text-align:center;background:rgba(8,10,14,.72);pointer-events:none}
.cdnum{font:800 min(42vh,320px)/1 var(--cond);color:#fff;font-variant-numeric:tabular-nums}
.cdnum.go{color:var(--red)}
.cdsub{font:600 18px/1.3 var(--body);color:rgba(255,255,255,.85);margin-top:6px}
@media (prefers-reduced-motion:no-preference){.cdnum.tick{animation:cdpop .35s ease-out}@keyframes cdpop{from{transform:scale(1.18);opacity:.6}to{transform:none;opacity:1}}}
.pickwrap{position:fixed;inset:0;background:rgba(8,10,14,.6);display:grid;place-items:center;z-index:50;padding:16px}
.pickbox{background:var(--panel);border:1px solid var(--line);border-radius:var(--r-panel);padding:18px;width:min(560px,100%);max-height:88vh;overflow:auto;box-shadow:var(--shadow)}
.pickbox h2{font:700 26px/1.1 var(--cond);margin:0 0 6px}
.picklist{margin:12px 0}
.picklist button{display:flex;align-items:center;gap:10px;width:100%;text-align:left;padding:11px 12px;border:1px solid var(--line-soft);background:transparent;border-radius:9px;margin:6px 0;cursor:pointer;color:var(--text);font:inherit}
.picklist button:hover{border-color:var(--ink)}
.picklist button[aria-pressed=true]{border:2px solid var(--green);padding:10px 11px}
.picklist button b{flex:1;font-weight:600}
.picklist .tag{font-size:12px;color:var(--dim)}
.picklist .empty{color:var(--dim);padding:14px 2px}
"""

BODY = r"""
<header class="top"><div class="mark"><span class="lamp" id="lamp"></span>Multicram<small>Record</small></div><span id="themeSwitch"></span></header>
<div class="notice err" id="busy" hidden></div>
<div class="notice" id="toast" hidden></div>
<div class="cdwrap" id="cd" hidden><div class="cdnum" id="cd_n"></div><div class="cdsub" id="cd_s"></div></div>
<div class="pickwrap" id="pick" hidden><div class="pickbox" role="dialog" aria-modal="true" aria-labelledby="pick_t">
  <h2 id="pick_t">Which game are you recording?</h2>
  <div class="small dim" id="pick_sub">Open your game now if it isn’t running yet. It shows up here within a couple of seconds.</div>
  <div class="picklist" id="pick_list"></div>
  <div class="row"><button class="btn" id="pick_any" hidden>Any full-screen game</button><button class="btn" id="pick_refresh">Refresh</button><button class="btn" id="pick_cancel" hidden>Cancel recording</button>
    <button type="button" class="info" data-tip="Picking your game|Only the game you pick is captured (with its sound on the GAME track), so notifications, Discord and other windows stay out of the recording. Not listed? Make sure the game is running and not minimized, then press Refresh. Any full-screen game grabs whatever full-screen game is in front, which works for most games.">i</button></div>
  <div class="small" id="pick_status" style="margin-top:10px"></div>
</div></div>

<section id="v_choose" hidden>
  <div class="panel"><h2 style="font:700 26px/1.1 var(--cond);color:var(--text);margin-bottom:6px">Offline multicam recording</h2>
    <p class="dim" style="margin:0 0 14px;max-width:70ch">Everyone records their own game, webcam and mic in full quality on their own PC, all started at the same moment. Nothing is streamed, so the quality doesn't depend on anyone's internet.</p>
    <div class="choices">
      <button class="choice" data-role="host"><b>Host a recording</b><span>Pick the format, invite up to 5 people, watch everyone's preview and audio, and start and stop all the recordings with one button.</span></button>
      <button class="choice" data-role="guest"><b>Join a recording</b><span>Paste the host's recording invite, pick your game, webcam and mic, and the host takes it from there.</span></button>
    </div></div>
</section>

<section id="v_host" hidden>
  <div class="cols">
  <div>
    <section class="panel">
      <h2>Format <button type="button" class="info" data-tip="Format|Applies to everyone in the room. Single screen records just the game at 1920x1080. Double screen records game and webcam side by side at 3840x1080, so each recording has both and you can crop either in your editor. Change it before you hit Record; guests switch automatically.">i</button></h2>
      <div class="choices">
        <button class="choice" data-fmt="single"><div class="shape"><i style="width:64px"></i></div><b>Single screen</b><span>Just the game, 1920 x 1080</span></button>
        <button class="choice" data-fmt="double"><div class="shape"><i style="width:64px"></i><i style="width:64px"></i></div><b>Double screen</b><span>Game and webcam, 3840 x 1080</span></button>
      </div>
      <div class="grid2" style="margin-top:8px">
        <div><div class="fieldrow"><label class="f" for="h_fps">Frame rate</label><button type="button" class="info" data-tip="Frame rate|60 is smooth for gameplay. 30 makes smaller files and is lighter on slower PCs.">i</button></div>
          <select id="h_fps"><option value="60">60 fps</option><option value="30">30 fps</option></select></div>
        <div><div class="fieldrow"><label class="f">Quality</label><button type="button" class="info" data-tip="Recording settings|Set on every PC: MP4, H.264, Constant QP 18, 2 s keyframes, P5 Slow, High Quality tuning, two passes (quarter resolution), high profile, adaptive quantization on, look-ahead off, 2 B-frames. Audio is AAC on two tracks: 1 is MIC, 2 is GAME. PCs with AMD, Intel or CPU encoding get the closest match (Constant QP 18, or CRF 18 on CPU). Expect big files, roughly 20 to 40 GB an hour at 1080p60.">i</button></div>
          <div class="small" style="padding:9px 0">Constant QP 18, MP4</div></div>
      </div>
    </section>
    <section class="panel" id="h_setup"></section>
    <section class="panel">
      <h2>Room <button type="button" class="info" data-tip="Room|Opens your recording room on the same port as live mode (TCP 9001, forwarded to this PC). Send the invite to up to 5 people. They paste it in their Multicram Record tab. Closing the room puts everyone's OBS back to normal.">i</button></h2>
      <div id="h_closed"><button class="btn primary" id="h_open">Open the room</button></div>
      <div id="h_opened" hidden>
        <div class="fieldrow"><label class="f">Recording invite</label><button type="button" class="info" data-tip="Recording invite|Different from the livestream invite; this one starts with MCRR-. Only share it with the people you're recording with.">i</button></div>
        <code class="invite" id="h_invite"></code>
        <div class="row" style="margin-top:8px"><button class="btn primary" id="h_copy">Copy invite</button><button class="btn" id="h_close">Close the room</button><span class="small dim" id="h_count"></span></div>
      </div>
    </section>
  </div>
  <div>
    <section class="panel">
      <h2>Record <button type="button" class="info" data-tip="Record|Turns on when everyone (you included) is ready. Pressing it first asks everyone (you too) which game they're recording, so nobody needs their game open during setup. Once everyone has picked, it switches every PC's OBS into recording mode, then starts all the recordings at the same moment, lined up using each PC's measured clock. Stop ends them all and saves a session log in your recording folder: who recorded which file, and how many milliseconds apart each one started, for lining them up in your editor.">i</button></h2>
      <div class="row" style="align-items:center;gap:14px;flex-wrap:nowrap"><span class="clock" id="h_clock">Not recording</span></div>
      <div style="margin-top:10px"><button class="recbtn" id="h_rec">Record</button></div>
      <ul class="problems" id="h_problems"></ul>
      <div class="row" style="margin-top:6px"><label class="small dim" for="h_pfps">Preview</label>
        <select id="h_pfps" style="width:auto"><option value="1">1 fps, lightest</option><option value="2">2 fps</option><option value="4">4 fps</option></select>
        <button type="button" class="info" data-tip="Previews|Small, low-frame-rate pictures of every PC so you can spot problems (black screen, wrong window). They don't affect the recordings. Each guest sends theirs over the internet, so keep this low if anyone's upload is weak. Audio meters update about 10 times a second and lag slightly behind real time.">i</button></div>
      <div id="h_summary"></div>
    </section>
    <h2 style="font:600 14px var(--body);color:var(--dim);margin:6px 0 8px">Everyone <button type="button" class="info" data-tip="Everyone|One card per person. The picture is their recording scene; MIC and GAME are the two audio tracks being recorded (green moving = good, red = clipping, flat = silent). Below: whether they're ready, free disk space, mono check, ping and dropped frames.">i</button></h2>
    <div class="tiles" id="tiles"></div>
  </div>
  </div>
  <div class="panel" style="margin-top:12px"><h2>Activity</h2><div class="log" id="h_log"></div></div>
</section>

<section id="v_guest" hidden>
  <div class="bigstat" id="g_big"><span class="big" id="g_bigt">Not in a room</span><span class="sub" id="g_bigs">Paste the host's recording invite to join.</span></div>
  <div class="cols">
  <div>
    <section class="panel">
      <h2>Join <button type="button" class="info" data-tip="Join|Paste the recording invite the host sent you (it starts with MCRR-) and your name. Once you're in, the host decides the format and starts and stops recording. Leave the room puts your OBS back to normal.">i</button></h2>
      <div class="fieldrow"><label class="f" for="j_invite">Recording invite</label></div>
      <div class="inline"><input type="text" id="j_invite" placeholder="MCRR-..." autocomplete="off" spellcheck="false"><button class="btn" id="j_paste">Paste</button></div>
      <div class="fieldrow"><label class="f" for="j_name">Your name</label><button type="button" class="info" data-tip="Your name|Shown to the host, and added to your recording's file name.">i</button></div>
      <input type="text" id="j_name" autocomplete="off">
      <div class="row" style="margin-top:10px"><button class="btn primary" id="j_join">Join the room</button><button class="btn" id="j_leave" hidden>Leave the room</button><span class="small" id="j_link"></span></div>
      <div class="small dim" id="j_fmt" style="margin-top:8px"></div>
    </section>
    <section class="panel" id="g_setup"></section>
  </div>
  <div>
    <section class="panel"><h2>Your recording <button type="button" class="info" data-tip="Your recording|What your OBS is recording, and your two audio tracks. The host sees this too.">i</button></h2>
      <div class="screen" id="g_screen"><img id="g_img" alt=""></div>
      <div class="mrow"><span>MIC</span><div class="meter" id="g_mic"><i></i></div><span id="g_micv"></span></div>
      <div class="mrow"><span>GAME</span><div class="meter" id="g_game"><i></i></div><span id="g_gamev"></span></div>
    </section>
    <div class="panel"><h2>Activity</h2><div class="log" id="g_log"></div></div>
  </div>
  </div>
</section>
"""

SETUP_TEMPLATE = r"""
<h2>Your setup <button type="button" class="info" data-tip="Your setup|What your PC records. Multicram builds it in its own Multicram Record scene and profile, so your normal OBS scenes and settings aren't touched. While you're in a room, those changes are active; leaving puts everything back.">i</button></h2>
<div class="small" data-k="obs"></div>
<div data-only="host"><div class="fieldrow"><label class="f">Your name</label><button type="button" class="info" data-tip="Your name|Shown on your card and added to your recording's file name.">i</button></div>
  <input type="text" data-in="rec_name" autocomplete="off"></div>
<div class="fieldrow" style="margin-top:10px"><label class="f">Game</label><button type="button" class="info" data-tip="Game|How your game is captured, including its sound. You pick the actual game when Record is pressed, so it doesn't need to be open now. Game capture is best for almost every game. Use Window capture if game capture stays black. Whole screen records a monitor, and then you choose whether to record the game's sound.">i</button></div>
<div class="seg modes" data-modes="game"><button data-mode="game_window">Game capture</button><button data-mode="window">Window capture</button><button data-mode="display">Whole screen</button></div>
<select class="pick" data-pick="game" hidden></select>
<div class="small dim" data-k="gamenote" style="margin-top:6px"></div>
<div data-cam><div class="fieldrow" style="margin-top:10px"><label class="f">Webcam</label><button type="button" class="info" data-tip="Webcam|Fills the right half of the double-screen recording. If you don't have one, pick No webcam and that half stays black.">i</button></div>
  <div class="seg modes" data-modes="cam"><button data-mode="cam">Camera</button><button data-mode="none">No webcam</button></div>
  <select class="pick" data-pick="cam" hidden></select></div>
<div class="fieldrow" style="margin-top:10px"><label class="f">Mic</label><button type="button" class="info" data-tip="Mic|Recorded on its own track (track 1, MIC). Say something and watch the bar. If the mono check says your mic is one-sided, tick Mono for Multicram Rec Mic in OBS (Audio Mixer, the dots menu, Advanced Audio Properties); OBS doesn't let other apps change that box.">i</button></div>
<select class="pick" data-pick="mic"></select>
<div class="small" data-k="mono" style="margin-top:4px"></div>
<div data-audio hidden><div class="fieldrow" style="margin-top:10px"><label class="f">Game sound</label><button type="button" class="info" data-tip="Game sound|Screen capture has no sound of its own. Record the game's sound and you'll pick the game when Record is pressed; it goes on track 2 (GAME).">i</button></div>
  <div class="seg modes" data-modes="audio"><button data-mode="app_audio">Record the game's sound</button><button data-mode="none">No game sound</button></div>
  <select class="pick" data-pick="audio" hidden></select></div>
<div class="fieldrow" style="margin-top:10px"><label class="f">Recording folder</label><button type="button" class="info" data-tip="Recording folder|Where your recording is saved on this PC: an MP4 with MIC (track 1) and GAME (track 2) as separate audio tracks. Pick a drive with plenty of space; these files are big.">i</button></div>
<div class="inline"><input type="text" data-in="rec_folder" autocomplete="off" spellcheck="false"><button class="btn" data-browse>Browse</button></div>
<div class="small dim" data-k="free" style="margin-top:4px"></div>
<div class="fieldrow" style="margin-top:10px"><label class="f">Encoder</label><button type="button" class="info" data-tip="Encoder|Match your graphics card. NVIDIA uses the host's exact settings (NVENC H.264, Constant QP 18, P5 Slow, two passes). AMD and Intel get the closest match. CPU (x264) works on anything but is heavy while gaming.">i</button></div>
<select data-in="rec_encoder"><option>NVIDIA (NVENC)</option><option>AMD</option><option>Intel QuickSync</option><option>CPU (x264)</option></select>
<label class="check" style="margin-top:12px;display:flex;gap:8px;align-items:center"><input type="checkbox" data-beeps> Countdown beeps <button type="button" class="info" data-tip="Countdown beeps|When recording starts, this PC beeps 3, 2, 1 and a higher GO tone, so you hear the countdown even inside a full-screen game. Wear headphones so your mic doesn't pick them up.">i</button></label>
<div class="small badline" data-k="encwarn" style="margin-top:8px" hidden></div>
<div class="small okline" data-k="plugin" style="margin-top:8px" hidden>OBS plugin on: your mic is set to mono and recordings use Multicram’s own output, with exact start times. <button type="button" class="info" data-tip="OBS plugin|Multicram’s OBS plugin is loaded in this OBS. It ticks Mono on your recording mic, records with the settings above on its own output (OBS’s Record button stays free) and notes exactly when each file’s first frame was taken, so the session log lines everyone up to the frame.">i</button></div>
<div class="small" data-k="ready" style="margin-top:10px"></div>
"""

PAGE_JS = r"""
let ws,S=null;
const $=id=>document.getElementById(id);
const send=o=>ws&&ws.readyState===1&&ws.send(JSON.stringify(o));
const pct=db=>Math.max(0,Math.min(100,(db+60)/60*100));
const ITEMS={};
function connectWS(){ws=new WebSocket(`ws://${location.host}${BASE}/ws`);
  ws.onmessage=e=>{const m=JSON.parse(e.data);
    if(m.type==='rec_items'){ITEMS[m.role]=m;if(m.error)toast(m.error,false);if(S)render();return}
    if(m.type==='toast'){toast(m.msg,m.ok);return}
    if(m.type==='rec_windows'){WIN=m;renderPick();return}
    S=m;render()};
  ws.onclose=()=>setTimeout(connectWS,1000)}
function toast(msg,ok){const t=$('toast');t.hidden=false;t.textContent=msg;t.className='notice '+(ok?'good':'err');clearTimeout(t._t);t._t=setTimeout(()=>t.hidden=true,6000)}

/* ---------- the shared "Your setup" block ---------- */
const NEEDS={display:1,cam:1,mic:1};   /* game windows are picked when Record is pressed */
let askedDefault=false;
function buildSetup(box){box.innerHTML=SETUP;
  box.querySelectorAll('[data-modes]').forEach(g=>g.querySelectorAll('button').forEach(b=>b.onclick=()=>{ITEMS[g.dataset.modes]=null;send({cmd:'source',role:g.dataset.modes,mode:b.dataset.mode})}));
  box.querySelectorAll('[data-pick]').forEach(sel=>sel.onchange=()=>{const r=sel.dataset.pick,it=ITEMS[r];if(!it||sel.value==='')return;
    send({cmd:'source',role:r,mode:r==='mic'?'mic':(S.me.sources[r]||''),value:it.items[+sel.value].value})});
  box.querySelectorAll('[data-in]').forEach(i=>i.onchange=()=>send({cmd:'settings',[i.dataset.in]:i.value}));
  box.querySelector('[data-beeps]').onchange=e=>send({cmd:'settings',rec_beeps:e.target.checked});
  box.querySelector('[data-browse]').onclick=()=>send({cmd:'pick_folder'})}
function fillSetup(box,s,role){
  const me=s.me,src=me.sources,locked=me.inside;
  box.querySelectorAll('[data-only=host]').forEach(e=>e.hidden=role!=='host');
  const ok=me.obs==='connected';
  const o=box.querySelector('[data-k=obs]');o.textContent=ok?'OBS is open.':(/turned off/.test(me.obs)?'OBS’s connection is turned off: OBS, Tools, WebSocket Server Settings, Enable, then restart OBS.':'Waiting for OBS');
  o.className='small '+(ok?'okline':(/turned off/.test(me.obs)?'badline':'wait'));
  box.querySelector('[data-cam]').hidden=me.format!=='double';
  box.querySelector('[data-audio]').hidden=src.game!=='display';
  if(ok&&!locked&&!src.game&&!askedDefault){askedDefault=true;send({cmd:'source',role:'game',mode:'game_window'})}
  for(const r of ['game','cam','audio']){const mode=r==='game'&&src[r]==='game'?'game_window':(src[r]||'');
    box.querySelectorAll(`[data-modes=${r}] button`).forEach(b=>{b.setAttribute('aria-pressed',b.dataset.mode===mode);b.disabled=locked||!ok})}
  const gn=box.querySelector('[data-k=gamenote]');gn.textContent=me.pick_needed?(role==='host'?'You’ll pick the game when you press Record, so it doesn’t need to be open yet.':'You’ll pick the game when the host presses Record, so it doesn’t need to be open yet.'):'';
  for(const r of ['game','cam','mic','audio']){const sel=box.querySelector(`[data-pick=${r}]`);const mode=r==='mic'?'mic':src[r];
    sel.hidden=!NEEDS[mode];sel.disabled=locked||!ok;
    if(ok&&NEEDS[mode]&&!ITEMS[r]&&!locked){ITEMS[r]={items:[],mode};send({cmd:'source',role:r,mode})}
    let it=ITEMS[r];
    if((!it||!it.items||!it.items.length)&&me.labels&&me.labels[r])it={items:[{name:me.labels[r],value:me.values[r]}],value:me.values[r]};
    if(!it||!it.items)continue;
    const sig=it.items.map(i=>i.name).join('|');if(sel.dataset.sig!==sig){sel.dataset.sig=sig;
      sel.innerHTML=`<option value="">${it.items.length?'Pick one…':'Nothing found. Is it open or plugged in?'}</option>`+it.items.map((x,k)=>`<option value="${k}">${esc(x.name)}</option>`).join('')}
    const cur=me.values[r]??it.value;const k=it.items.findIndex(x=>x.value===cur&&cur!=null&&cur!=='');if(document.activeElement!==sel)sel.value=k>=0?String(k):''}
  const mo=box.querySelector('[data-k=mono]');mo.textContent=!src.mic?'':(me.mono==='one_sided'?'Mono check: your mic only plays on one side. Tick Mono for Multicram Rec Mic in OBS (Audio Mixer, dots menu, Advanced Audio Properties).':
    me.mono==='ok'?'Mono check: plays on both sides.':'Mono check: say something to test it.');
  mo.className='small '+(me.mono==='one_sided'?'badline':(me.mono==='ok'?'okline':'dim'));
  box.querySelectorAll('[data-in]').forEach(i=>{if(document.activeElement!==i){const v=i.dataset.in==='rec_name'?s.name:(i.dataset.in==='rec_folder'?s.folder:s.encoder);if(v!=null)i.value=v}i.disabled=locked});
  box.querySelector('[data-browse]').disabled=locked;
  const fr=box.querySelector('[data-k=free]');fr.textContent=me.free_gb!=null?`${me.free_gb} GB free there`+(me.free_gb<20?'. That’s low for a long recording.':''):'';
  fr.className='small '+(me.free_gb!=null&&me.free_gb<20?'badline':'dim');
  const bp=box.querySelector('[data-beeps]');if(document.activeElement!==bp)bp.checked=me.beeps!==false;
  box.querySelector('[data-k=plugin]').hidden=!me.plugin;
  const ew=box.querySelector('[data-k=encwarn]');ew.textContent=me.enc_warning||'';ew.hidden=!me.enc_warning;
  const rd=box.querySelector('[data-k=ready]');rd.textContent=me.ready?'You’re ready.':'Still needed: '+me.missing.join(', ')+'.';rd.className='small '+(me.ready?'okline':'dim')}

/* ---------- views ---------- */
let setupBuilt={};
function render(){
  const s=S;if(s.theme&&s.theme!==Theme.pref)Theme.apply(s.theme);
  $('busy').hidden=!s.busy_elsewhere;$('busy').textContent=s.busy_elsewhere;
  $('v_choose').hidden=!!s.role;$('v_host').hidden=s.role!=='host';$('v_guest').hidden=s.role!=='guest';
  if(s.role==='host')renderHost(s);else if(s.role==='guest')renderGuest(s);
  renderPick();
  $('lamp').className='lamp'+(s.me.recording?' live':(s.me.ready?' ok':''))}
function log(id,msgs){const html=(msgs||[]).slice().reverse().map(m=>`<div>${esc(m)}</div>`).join('');if($(id).dataset.v!==html){$(id).dataset.v=html;$(id).innerHTML=html||'<div>Nothing yet.</div>'}}
function meterRow(label,db){const hot=db>-3;return `<div class="mrow"><span>${label}</span><div class="meter${hot?' hot':''}"><i style="width:${pct(db)}%"></i></div><span>${db>-99?db.toFixed(0)+' dB':'silent'}</span></div>`}
function renderHost(s){
  const h=s.host;if(!h)return;
  if(!setupBuilt.host){buildSetup($('h_setup'));setupBuilt.host=1}
  fillSetup($('h_setup'),s,'host');
  const recState=h.session.state,picking=recState==='picking',rec=recState==='recording'||recState==='arming'||recState==='countdown'||recState==='stopping'||picking;
  document.querySelectorAll('[data-fmt]').forEach(b=>{b.setAttribute('aria-pressed',b.dataset.fmt===h.format);b.disabled=rec});
  for(const [id,v] of [['h_fps',String(h.fps)],['h_pfps',String(h.preview_fps)]])if(document.activeElement!==$(id))$(id).value=v;
  $('h_fps').disabled=rec;
  $('h_closed').hidden=h.open;$('h_opened').hidden=!h.open;$('h_invite').textContent=h.invite;
  $('h_count').textContent=`${h.people.length-1} of ${h.max_guests} guests`;
  const c=$('h_clock');c.textContent=recState==='recording'?'REC '+fmtTime(h.session.elapsed):(recState==='arming'?'Syncing clocks…':recState==='countdown'?'Starting…':(recState==='stopping'?'Stopping…':(picking?'Picking games…':'Not recording')));
  c.className='clock'+(recState==='recording'?' rec':'');
  const b=$('h_rec');b.textContent=picking?'Cancel':(rec?'Stop recording':'Record');b.className='recbtn'+(rec?' stop':'');
  b.disabled=rec?!(recState==='recording'||picking):(!h.open||!h.all_ready);
  $('h_problems').innerHTML=picking?`<li>Waiting for everyone to pick their game: ${esc((h.session.waiting||[]).join(', ')||'done')}</li>`:rec?'':
    (h.session.error?`<li class="badline">${esc(h.session.error)}</li>`:'')+(!h.open?'<li>Open the room first (you can also record on your own).</li>':h.problems.map(p=>`<li>${esc(p)}</li>`).join(''));
  const lg=h.session.log;$('h_summary').innerHTML=lg?`<div class="notice good" style="margin-top:10px">Saved. Session log: ${esc(lg.log_path||'')}</div>
    <table class="summary"><tr><th>Who</th><th>Game</th><th>Starts after first</th><th>File</th></tr>${lg.participants.map(p=>`<tr><td>${esc(p.name)}</td><td>${esc(p.game||'')}</td><td>${p.starts_after_first_ms!=null?p.starts_after_first_ms+' ms':'?'}</td><td>${esc(p.file||'')}</td></tr>`).join('')}</table>`:'';
  renderTiles(h,s);log('h_log',s.messages)}
function renderTiles(h,s){
  const box=$('tiles');const ids=h.people.map(p=>p.pid).join('|');
  if(box.dataset.ids!==ids){box.dataset.ids=ids;box.innerHTML=h.people.map(p=>`<div class="tile" data-pid="${p.pid}"><div class="thumb"><img alt=""><div class="none">Waiting for a picture…</div></div>
    <div class="head"><span class="dot"></span><b></b><span class="small dim" data-st></span></div><div data-meters></div><div class="facts" data-facts></div></div>`).join('')}
  h.people.forEach(p=>{const t=box.querySelector(`[data-pid="${p.pid}"]`);if(!t)return;
    t.className='tile'+(p.recording?' rec':'')+(h.format==='double'?' double':'');
    t.querySelector('b').textContent=p.me?(p.name||'You')+' (you)':p.name;
    t.querySelector('.dot').className='dot '+(p.recording?'rec':(p.ready?'ok':'wait'));
    const pk=h.session.state==='picking';
    t.querySelector('[data-st]').textContent=p.recording?'recording':(pk?(p.picked?'picked':'picking a game…'):(p.ready?'ready':'not ready'));
    t.querySelector('[data-meters]').innerHTML=meterRow('MIC',p.mic_db??-100)+meterRow('GAME',p.game_db??-100);
    const f=[];if(p.picked&&(pk||p.recording||h.session.state==='arming'))f.push(`<span>${esc(p.picked)}</span>`);if(!p.ready&&p.missing&&p.missing.length)f.push(`<span class="bad">needs: ${esc(p.missing.join(', '))}</span>`);
    if(p.free_gb!=null)f.push(`<span class="${p.free_gb<20?'bad':''}">${p.free_gb} GB free</span>`);
    if(p.mono==='one_sided')f.push('<span class="bad">mic is one-sided</span>');
    if(p.enc_warning)f.push('<span class="bad">encoder details not applied</span>');
    if(p.ping!=null)f.push(`${p.ping} ms ping`);if(p.dropped_pct)f.push(`<span class="${p.dropped_pct>1?'bad':''}">${p.dropped_pct}% dropped</span>`);
    if(p.format&&p.format!==h.format)f.push('<span class="bad">switching format</span>');
    t.querySelector('[data-facts]').innerHTML=f.join('')})}
function renderGuest(s){
  const g=s.guest;if(!g)return;
  if(!setupBuilt.guest){buildSetup($('g_setup'));setupBuilt.guest=1}
  fillSetup($('g_setup'),s,'guest');
  const inRoom=g.link==='in room';
  if(document.activeElement!==$('j_invite')&&!$('j_invite').value)$('j_invite').value=g.invite||'';
  if(document.activeElement!==$('j_name')&&!$('j_name').value)$('j_name').value=g.name||'';
  $('j_join').hidden=inRoom;$('j_leave').hidden=!(inRoom||/retrying|connecting/.test(g.link));
  $('j_link').textContent=g.link==='offline'?'':g.link;$('j_link').className='small '+(inRoom?'okline':(/can't|refused|full|Bad|closed/.test(g.link)?'badline':'wait'));
  const fmt=(g.host||{}).format;$('j_fmt').textContent=inRoom&&fmt?`The host chose ${fmt==='double'?'double screen (game + webcam, 3840 x 1080)':'single screen (just the game, 1920 x 1080)'} at ${g.host.fps} fps.`:'';
  const big=$('g_big');let cls='',t='Not in a room',sub='Paste the host’s recording invite to join.';
  if(g.recording){cls='rec';t='REC '+fmtTime(g.elapsed||0);sub='Recording. The host will stop it.'}
  else if(s.countdown_at){t='Starting';sub='Recording starts for everyone together.'}
  else if(g.picking){t='Pick your game';sub='The host pressed Record. Pick the game you’re recording.'}
  else if(inRoom&&s.me.ready){cls='ready';t='Ready';sub='Waiting for the host to start recording.'}
  else if(inRoom){t='In the room';sub='Finish your setup: '+s.me.missing.join(', ')+'.'}
  big.className='bigstat '+cls;$('g_bigt').textContent=t;$('g_bigs').textContent=sub;
  $('g_screen').className='screen'+(s.me.format==='double'?' double':'');
  for(const [id,db] of [['g_mic',s.me.mic_db],['g_game',s.me.game_db]]){$(id).querySelector('i').style.width=pct(db)+'%';$(id).classList.toggle('hot',db>-3);
    $(id+'v').textContent=db>-99?db.toFixed(0)+' dB':'silent'}
  log('g_log',s.messages)}

/* ---------- 3-2-1 countdown (every PC counts to the same moment on its own clock) ---------- */
let cdLast='';
function cdFrame(){
  const at=S&&S.countdown_at,box=$('cd');
  if(!at){box.hidden=true;cdLast='';return requestAnimationFrame(cdFrame)}
  const left=at-Date.now()/1000;let n,sub,go=false;
  if(left>3){n='';sub='Get ready…'}else if(left>0){n=String(Math.ceil(left));sub='Recording starts for everyone together'}else if(left>-1.2){n='REC';go=true;sub='Recording'}
  else{box.hidden=true;return requestAnimationFrame(cdFrame)}
  box.hidden=false;const el=$('cd_n');
  if(cdLast!==n){cdLast=n;el.textContent=n;el.className='cdnum'+(go?' go':'');void el.offsetWidth;if(n)el.classList.add('tick')}
  $('cd_s').textContent=sub;requestAnimationFrame(cdFrame)}
requestAnimationFrame(cdFrame);

/* ---------- "Which game are you recording?" ---------- */
let WIN=null,pickTimer=null;
function renderPick(){
  const pk=S&&S.pick,open=!!(pk&&pk.open);$('pick').hidden=!open;
  if(!open){clearInterval(pickTimer);pickTimer=null;WIN=null;$('pick_list').dataset.sig='';return}
  if(!pickTimer){send({cmd:'pick_list'});pickTimer=setInterval(()=>send({cmd:'pick_list'}),2000)}
  $('pick_cancel').hidden=!pk.host;
  const st=$('pick_status');
  if(pk.host){const w=pk.waiting||[];st.textContent=!w.length?'Everyone picked. Starting…':(pk.picked?'Waiting for: '+w.join(', ')+'. Recording starts as soon as everyone has picked.':'Still picking: '+w.join(', ')+'.');}
  else st.textContent=pk.picked?'You’re recording '+pk.picked+'. Waiting for everyone else; you can still change it.':'Recording starts as soon as everyone has picked.';
  st.className='small '+(pk.picked?'okline':'dim');
  const box=$('pick_list');
  if(!WIN){if(!box.dataset.sig){box.innerHTML='<div class="empty">Looking for running games…</div>'}return}
  if(WIN.error){box.innerHTML=`<div class="empty">${esc(WIN.error)}</div>`;box.dataset.sig='';return}
  $('pick_any').hidden=!WIN.any;$('pick_any').setAttribute('aria-pressed',!!(WIN.any_current&&pk.picked));
  const sig=WIN.items.map(i=>i.value+(i.current?'*':'')).join('|')+(pk.picked||'')+(WIN.any_current?'#':'');
  if(box.dataset.sig===sig)return;box.dataset.sig=sig;
  box.innerHTML=WIN.items.length?WIN.items.map((x,k)=>`<button data-k="${k}" aria-pressed="${!!(x.current&&pk.picked&&!WIN.any_current)}"><b>${esc(x.name)}</b>${x.last?'<span class="tag">last time</span>':''}</button>`).join('')
    :'<div class="empty">No games running yet. Start your game and it appears here.</div>';
  box.querySelectorAll('button').forEach(b=>b.onclick=()=>{send({cmd:'pick_game',value:WIN.items[+b.dataset.k].value});setTimeout(()=>send({cmd:'pick_list'}),300)})}
$('pick_any').onclick=()=>{send({cmd:'pick_game',value:'any'});setTimeout(()=>send({cmd:'pick_list'}),300)};
$('pick_refresh').onclick=()=>send({cmd:'pick_list'});
$('pick_cancel').onclick=()=>send({cmd:'record_cancel'});

/* ---------- previews ---------- */
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function previewLoop(){
  for(;;){
    const fps=S&&S.host?S.host.preview_fps:2;await wait(1000/Math.max(1,fps));
    if(!S||document.hidden)continue;
    const targets=[];
    if(S.role==='host'&&S.host)S.host.people.forEach(p=>{const t=document.querySelector(`.tile[data-pid="${p.pid}"]`);if(t)targets.push([p.pid,t.querySelector('img'),t.querySelector('.none')])});
    else if(S.role==='guest')targets.push(['host',$('g_img'),null]);
    for(const [pid,img,none] of targets){try{const r=await fetch(`${BASE}/preview?pid=${encodeURIComponent(pid)}`,{cache:'no-store'});
      if(r.status===200){const u=URL.createObjectURL(await r.blob());const old=img.src;img.src=u;if(old.startsWith('blob:'))URL.revokeObjectURL(old);if(none)none.hidden=true}}catch(e){}}
  }
}

/* ---------- wiring ---------- */
$('themeSwitch').outerHTML=THEME_SWITCH;
Theme.init(p=>fetch('/app/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({theme:p})}));Tips.init();
document.querySelectorAll('[data-role]').forEach(b=>b.onclick=()=>send({cmd:'role',role:b.dataset.role}));
document.querySelectorAll('[data-fmt]').forEach(b=>b.onclick=()=>send({cmd:'format',format:b.dataset.fmt,fps:+$('h_fps').value}));
$('h_fps').onchange=()=>send({cmd:'format',format:S.host.format,fps:+$('h_fps').value});
$('h_pfps').onchange=e=>send({cmd:'preview_fps',fps:+e.target.value});
$('h_open').onclick=()=>send({cmd:'open_room'});
$('h_close').onclick=()=>{if(confirm('Close the room? Everyone leaves and their OBS goes back to normal.'))send({cmd:'close_room'})};
$('h_copy').onclick=()=>{const t=$('h_invite').textContent;(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).catch(()=>{});toast('Invite copied.',true)};
$('h_rec').onclick=()=>{const st=S.host.session.state;if(st==='recording'){if(confirm('Stop recording for everyone?'))send({cmd:'record_stop'})}else if(st==='picking')send({cmd:'record_cancel'});else send({cmd:'record_start'})};
$('j_paste').onclick=async()=>{try{$('j_invite').value=(await navigator.clipboard.readText()).trim()}catch(e){$('j_invite').focus()}};
$('j_join').onclick=()=>send({cmd:'join',invite:$('j_invite').value.trim(),name:$('j_name').value.trim()});
$('j_leave').onclick=()=>{if(confirm('Leave the room? Your OBS goes back to normal.'))send({cmd:'leave'})};
connectWS();previewLoop();
"""

RECORD_HTML = ("<!DOCTYPE html><html lang=\"en\" data-theme=\"dark\"><head><meta charset=\"utf-8\"><title>Multicram Record</title>"
               "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><style>" + THEME_CSS + PAGE_CSS +
               "</style></head><body>" + BODY + "<script>const SETUP=" + json.dumps(SETUP_TEMPLATE).replace("</", "<\\/") +
               ";" + THEME_JS + PAGE_JS + "</script></body></html>")
