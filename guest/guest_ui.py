"""Multicram guest window."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common.ui_theme import THEME_CSS, THEME_JS  # noqa: E402

PAGE_CSS = r"""
body{max-width:620px;margin:0 auto}
.tally{border-radius:var(--r-panel);padding:20px 16px;margin-bottom:12px;display:flex;align-items:center;gap:12px;
  background:var(--panel);border:1px solid var(--line-soft);transition:background .15s,color .15s}
.tally .big{font:700 30px/1 var(--cond);letter-spacing:.005em;flex:1}
.tally .sub{display:block;font:15px/1.3 var(--body);margin-top:6px;opacity:.85}
.tally.live{background:var(--red);border-color:var(--red);color:#fff}
.tally.live .info{border-color:#fff;color:#fff}
.tally.program{background:var(--amber);border-color:var(--amber);color:#1B1E24}
.tally.program .info{border-color:#1B1E24;color:#1B1E24}
.tabs{margin-bottom:12px}
.tabs button{padding:6px 18px;font-size:14px}
.stat{display:grid;grid-template-columns:110px 1fr auto;gap:8px;align-items:center;padding:7px 0;border-bottom:1px solid var(--line-soft)}
.stat:last-child{border-bottom:0}
.stat .k{color:var(--dim)}
.stat .v::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--line);margin-right:8px;vertical-align:1px}
.stat .v.ok::before{background:var(--green)} .stat .v.wait::before{background:var(--amber)} .stat .v.bad::before{background:var(--red)}
.stat .v.rec::before{background:var(--red)}
.fieldrow{display:flex;align-items:center}
.fieldrow label.f{flex:1}
.checks{background:var(--well);border:1px solid var(--line);border-radius:7px;padding:4px 10px;max-height:150px;overflow:auto}
.checks .check{margin:6px 0}
.checks .kind{color:var(--dim);font-size:12px;margin-left:4px}
.inline{display:flex;gap:8px}
.inline input{flex:1}
[hidden]{display:none!important}
#ownScenes summary{margin-bottom:6px}
.screen{position:relative;aspect-ratio:16/9;background:#0E1014;border-radius:8px;overflow:hidden;margin-top:10px}
.screen img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;display:none}
.screen.has-frame img{display:block}
.screen .empty{position:absolute;inset:0;display:grid;place-items:center;color:#8B93A3;font-size:14px;text-align:center;padding:12px}
.screen.has-frame .empty{display:none}
.vidbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
"""

BODY = r"""
<header class="top">
  <div class="mark"><span class="lamp" id="lamp"></span>Multicram<small>Guest</small></div>
  <span id="themeSwitch"></span>
  <button type="button" class="info" data-tip="Theme|Auto follows your Windows light/dark setting. Light and Dark force one.">i</button>
</header>

<div class="tally" id="tally"><div class="big"><span id="tallyText">Not connected</span><span class="sub" id="tallySub">Click Connect when you're ready.</span></div>
  <button type="button" class="info" data-tip="Tally light|Red: your cam is on the host's stream right now. Amber: your cam is up but the host isn't streaming yet. Grey: the host is showing something else, so you're off camera but still heard.">i</button></div>

<div class="seg tabs" role="tablist"><button role="tab" data-tab="live" aria-pressed="true">Go live</button><button role="tab" data-tab="setup" aria-pressed="false">Setup</button></div>

<div id="tab_live">
  <div class="row" style="flex-wrap:nowrap;align-items:stretch">
    <button class="btn primary big" id="connect">Connect</button>
    <button type="button" class="info" style="align-self:center" data-tip="Connect|Switches your OBS to its own Multicram profile, puts your gameplay and facecam scenes side by side, and sends them to the host. Disconnect puts your OBS back exactly how it was. Your normal profile and stream settings are never changed.">i</button>
  </div>
  <div class="notice err" id="err" hidden></div>
  <div class="notice" id="warn" hidden></div>
  <button class="btn" id="fixobs" hidden style="margin-top:10px">Fix OBS connection</button>

  <section class="panel" style="margin-top:12px">
    <div class="stat"><span class="k">OBS</span><span class="v" id="v_obs">-</span><button type="button" class="info" data-tip="OBS|Whether this app can control your OBS. If OBS's connection is off, click Fix OBS connection, then close and reopen OBS.">i</button></div>
    <div class="stat"><span class="k">Host</span><span class="v" id="v_host">-</span><button type="button" class="info" data-tip="Host|The link to the host's Multicram app that carries talk signals, tally and recording commands. If it keeps retrying, the host's app isn't open or their TCP port 9001 isn't forwarded.">i</button></div>
    <div class="stat"><span class="k">Video</span><span class="v" id="v_stream">-</span><button type="button" class="info" data-tip="Video|Your gameplay and cam going out to the host. Live means OBS is sending it. Reconnecting means your internet hiccupped. OBS retries by itself. If the host uses separate audio layers, OBS's Recording indicator lights up while you're connected. That's expected, because that output is what carries your mic and game audio on separate tracks.">i</button></div>
    <div class="stat"><span class="k">Recording</span><span class="v" id="v_rec">-</span><button type="button" class="info" data-tip="Recording|Normally the host can start a full-quality recording on your PC when they go live. It saves to your OBS recording folder as an MKV. If the host uses separate audio layers, your OBS's recording output is busy sending those, so the host records your feed on their PC instead.">i</button></div>
    <div class="stat"><span class="k">Upload</span><span class="v" id="v_net">-</span><button type="button" class="info" data-tip="Upload health|How hard your internet is working to send your video. Under 10% is fine. If it stays high or frames drop, pick a lower quality in Setup.">i</button></div>
  </section>

  <section class="panel">
    <h2>Chat <button type="button" class="info" data-tip="Chat|Us is a private chat between you and the host; viewers never see it. Viewers shows the stream's YouTube and Twitch chat, read-only, so you can keep up without another window.">i</button></h2>
    <div id="chatbox"></div>
  </section>

  <section class="panel" id="hostView">
    <h2>Host's stream <button type="button" class="info" data-tip="Host's stream|A small, low-frame-rate look at what's going out on the host's stream right now, so you can see when you're on and what viewers see. It's a preview, not the real stream: it updates a few times a second and costs the host a little upload, so pause it if their internet is struggling.">i</button></h2>
    <div class="vidbar">
      <select id="hv_fps" style="width:auto" aria-label="Preview frame rate"><option value="2">2 fps, lightest</option><option value="4">4 fps</option><option value="8" selected>8 fps, smoothest</option></select>
      <button type="button" class="info" data-tip="Preview frame rate|How often the picture updates. Each frame is sent from the host's PC, so lower rates use less of their upload. 8 fps uses roughly 2 to 3 Mbps of the host's upload, and 2 fps about a quarter of that.">i</button>
      <button class="btn" id="hv_pause">Pause</button>
    </div>
    <div class="screen" id="hv_screen"><img id="hv_img" alt="Host's stream"><div class="empty" id="hv_empty">Connect to see the host's stream.</div></div>
  </section>

  <section class="panel">
    <h2>Your mic <button type="button" class="info" data-tip="Your mic|Live level of the mic picked in Setup. The thin line is the talk threshold the host set. Going past it switches the stream to your cam. If it's not reacting, check the right mic is picked in Setup.">i</button></h2>
    <div class="who" id="w_me"><span class="name">You</span><div class="meter"><i></i><b></b></div><span class="state">quiet</span></div>
  </section>
</div>

<div id="tab_setup" hidden>
<p class="dim" style="margin:0 0 12px">Work down the list. Multicram builds its own scenes in your OBS (<b>Multicram Guest</b>), so your existing scenes stay exactly as they are.</p>
<ol class="guide">
  <li id="st_obs"><div class="sh"><span class="sm"></span><b>Open OBS</b><button type="button" class="info" data-tip="Open OBS|Multicram controls OBS through its built-in WebSocket server. Just open OBS normally. If the connection is turned off, the Fix button turns it on, then close and reopen OBS once.">i</button></div>
    <div class="sb"><span class="wait" id="g_obs">Waiting for OBS</span> <button class="btn" id="g_fix" hidden>Fix OBS connection</button></div></li>

  <li id="st_invite"><div class="sh"><span class="sm"></span><b>Paste the host's invite code</b><button type="button" class="info" data-tip="Invite code|The host copies this from their Multicram window (Host tab, Invite code) and sends it to you. It starts with MCR1-. Paste it once and it's remembered.">i</button></div>
    <div class="sb">
      <div class="inline"><input type="text" id="f_invite" placeholder="MCR1-..." autocomplete="off" spellcheck="false"><button class="btn" id="paste">Paste</button><button class="btn" id="g_check">Check</button></div>
      <div class="small" id="g_probe" style="margin-top:6px"></div>
      <div class="fieldrow"><label class="f" for="f_name">Your name</label><button type="button" class="info" data-tip="Your name|Shown on the host's camera buttons and meters so they know it's you.">i</button></div>
      <input type="text" id="f_name" autocomplete="off">
    </div></li>

  <li id="st_game"><div class="sh"><span class="sm"></span><b>Your gameplay</b><button type="button" class="info" data-tip="Your gameplay|What the host sees as your gameplay. Any full-screen game works for most games. Pick A specific game if you play in borderless or windowed mode, A window for anything else, or A whole screen to share a monitor. None means you're only sending a facecam.">i</button></div>
    <div class="sb"><div class="seg modes" data-role="game">
        <button data-mode="game">Any full-screen game</button><button data-mode="game_window">A specific game</button><button data-mode="window">A window</button><button data-mode="display">A whole screen</button><button data-mode="none">None</button></div>
      <select class="pick" data-role="game" hidden></select><div class="small dim note" data-role="game"></div></div></li>

  <li id="st_cam"><div class="sh"><span class="sm"></span><b>Your facecam</b> <span class="dim small">optional</span><button type="button" class="info" data-tip="Facecam|Leave this on None if you don't use a cam. Nothing breaks: the host's guest shots show your gameplay instead. Pick Camera to choose a webcam.">i</button></div>
    <div class="sb"><div class="seg modes" data-role="cam"><button data-mode="none">None</button><button data-mode="cam">Camera</button></div>
      <select class="pick" data-role="cam" hidden></select><div class="small dim note" data-role="cam"></div></div></li>

  <li id="st_mic"><div class="sh"><span class="sm"></span><b>Your mic</b><button type="button" class="info" data-tip="Your mic|The microphone the host hears, and what switches the stream to you when you talk. Pick it, then say something: the bar should move past the line.">i</button></div>
    <div class="sb"><select class="pick" data-role="mic"></select>
      <div class="who" id="g_meter" style="margin-top:10px"><span class="name">Test</span><div class="meter"><i></i><b></b></div><span class="state">quiet</span></div>
      <div class="small dim">Say something. The bar should go green.</div>
      <div class="small" id="g_mono" style="margin-top:6px"></div></div></li>

  <li id="st_audio"><div class="sh"><span class="sm"></span><b>Game audio</b><button type="button" class="info" data-tip="Game audio|From an app captures just your game's sound, which is the best choice. Everything on my PC also grabs Discord, so the host would hear their own voice echo; avoid it. None sends no game sound.">i</button></div>
    <div class="sb"><div class="seg modes" data-role="audio"><button data-mode="app_audio">From an app</button><button data-mode="desktop_audio">Everything on my PC</button><button data-mode="none">None</button></div>
      <div class="row" style="margin-top:8px;flex-wrap:nowrap"><select class="pick" data-role="audio" hidden></select><button class="btn" id="g_refresh_apps" hidden>Refresh</button></div>
      <div class="small dim note" data-role="audio"></div></div></li>

  <li id="st_quality"><div class="sh"><span class="sm"></span><b>Quality</b><button type="button" class="info" data-tip="Quality|How sharp and smooth your video reaches the host. Higher needs more upload speed. The defaults suit most gaming PCs.">i</button></div>
    <div class="sb">    <div class="grid2">
      <div><div class="fieldrow"><label class="f" for="f_quality">Video quality</label><button type="button" class="info" data-tip="Video quality|1080p60 needs about 18 Mbps upload. 1080p30 about 12. 720p60 about 10. 720p30 about 7. Run a speed test and pick one that leaves some headroom.">i</button></div><select id="f_quality"></select></div>
      <div><div class="fieldrow"><label class="f" for="f_encoder">Encoder</label><button type="button" class="info" data-tip="Encoder|Match your graphics card: NVIDIA, AMD or Intel. CPU (x264) works on anything but is heavy while gaming. If the video won't start, try a different one.">i</button></div><select id="f_encoder"></select></div>
    </div>
    <label class="check"><input type="checkbox" id="f_auto_connect">Connect automatically when this app opens <button type="button" class="info" data-tip="Auto connect|Once setup is done, opening Multicram is all you need to do. It waits for OBS and connects on its own.">i</button></label>
    </div></li>

  <li id="st_done"><div class="sh"><span class="sm"></span><b>Connect</b><button type="button" class="info" data-tip="Connect|Switches your OBS to its own Multicram profile and sends the Multicram Guest scene to the host. Disconnect puts everything back.">i</button></div>
    <div class="sb"><button class="btn primary" id="g_go">Connect now</button> <span class="small dim" id="g_ready"></span></div></li>
</ol>

<details id="ownScenes" class="panel"><summary>Use my own OBS scenes instead (advanced)</summary>
<p class="small dim">Send scenes you already designed, overlays included, instead of the ones Multicram builds.</p>
  <section class="panel">
    <h2>Your scenes <button type="button" class="info" data-tip="Your scenes|Pick scenes you already have in OBS. They're sent exactly as you designed them, overlays included, and nothing in them gets changed. You need at least one. Either can be None, for example gameplay with an overlay and no facecam.">i</button></h2>
    <div class="fieldrow"><label class="f" for="f_game_scene">Gameplay scene</label><button type="button" class="info" data-tip="Gameplay scene|The scene with your game capture and any overlay. The host uses it for gameplay shots. Set it to None if you're only sending your cam.">i</button></div>
    <select id="f_game_scene"></select>
    <div class="fieldrow"><label class="f" for="f_cam_scene">Facecam scene</label><button type="button" class="info" data-tip="Facecam scene|The scene with your webcam and its overlay or frame. This is what the stream shows when you're talking. No cam? Set it to None and the host's guest layouts show your gameplay instead. Nothing breaks.">i</button></div>
    <select id="f_cam_scene"></select>
    <div class="small dim" id="layersNote" style="margin-top:8px"></div>
  </section>

  <section class="panel">
    <h2>Your audio <button type="button" class="info" data-tip="Your audio|Your voice and game sound go to the host inside your video, perfectly in sync. Discord is only for you two to hear each other and never goes on stream.">i</button></h2>
    <div class="fieldrow"><label class="f" for="f_mic_input">Mic</label><button type="button" class="info" data-tip="Mic|The OBS source for your microphone. It's used to tell the host when you're talking, which switches the stream to your cam.">i</button></div>
    <select id="f_mic_input"></select>
    <div class="fieldrow"><label class="f">Game audio</label><button type="button" class="info" data-tip="Game audio|Tick the OBS sources that carry your game sound. Application Audio Capture of the game is best. Avoid Desktop Audio, because it also captures Discord and the host would hear their own voice echo.">i</button></div>
    <div class="checks" id="f_game_inputs"></div>
    <label class="check"><input type="checkbox" id="f_mute_desktop_audio">Mute Desktop Audio while connected <button type="button" class="info" data-tip="Mute Desktop Audio|Desktop Audio includes Discord, so the host's voice would echo back into their stream. This mutes it only while you're connected and unmutes it on Disconnect.">i</button></label>
  </section>

  <div class="row"><button class="btn primary" id="save">Use these scenes</button><button class="btn" id="reload">Reload from OBS</button>
    <button type="button" class="info" data-tip="Reload from OBS|Refreshes the scene and audio lists above, for example after you add a new scene in OBS.">i</button></div>
</details>
<div class="notice" id="savemsg" hidden></div>
</div>
"""

PAGE_JS = r"""
let ws,S=null,tab='live',dirty=false;
const $=id=>document.getElementById(id);
const send=o=>ws&&ws.readyState===1&&ws.send(JSON.stringify(o));
const pct=db=>Math.max(0,Math.min(100,(db+60)/60*100));
function connectWS(){ws=new WebSocket(`ws://${location.host}${BASE}/ws`);ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.type==='saved'){onSaved(m.ok,m.msg);return}if(m.type==='guide_items'){onGuideItems(m);return}
  if(m.type==='chat_error'){const l=document.querySelector('#chatbox [data-list=us]');const d=document.createElement('div');d.className='empty';d.textContent=m.msg;l.appendChild(d);return}
  if(ChatUI.handle(m))return;S=m;render()};
  ws.onclose=()=>setTimeout(connectWS,1000)}
function stat(id,text,cls){const e=$(id);e.textContent=text;e.className='v '+(cls||'')}
function showTab(t){tab=t;document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.tab===t));
  $('tab_live').hidden=t!=='live';$('tab_setup').hidden=t!=='setup'}
function render(){
  const s=S;if(s.theme&&s.theme!==Theme.pref)Theme.apply(s.theme);
  let t='off',txt='Off camera',sub='The host is showing something else. You can still be heard.';
  if(!s.active&&s.hosting){t='';txt='This PC is hosting';sub='Turn hosting off on the Host tab to join someone else\u2019s show.'}
  else if(!s.active){t='';txt=s.busy?'Connecting…':'Not connected';sub=s.busy?'Setting up your OBS.':(s.setup_ok?'Click Connect when you’re ready.':'Finish the Setup tab first.')}
  else if(s.host_status!=='connected'){t='';txt='Waiting for host';sub='Your video is going out. The host’s app hasn’t answered yet.'}
  else if(s.countdown){t='program';txt='Going live in '+s.countdown;sub='Get ready. The host started the countdown.'}
  else if(s.tally.live&&s.tally.on_air){t='live';txt='You\u2019re live';sub='Your cam is on stream right now.'+(s.uptime!=null?' Live for '+fmtTime(s.uptime)+'.':'')}
  else if(s.tally.live){t='program';txt='On camera';sub='Your cam is up, but the host isn’t streaming yet.'}
  if(t==='off'&&s.uptime!=null)sub+=' Stream live for '+fmtTime(s.uptime)+'.';
  ChatUI.status(s.chat_status);
  $('tally').className='tally '+t;$('tallyText').textContent=txt;$('tallySub').textContent=sub;
  $('lamp').className='lamp'+(t==='live'?' live':(t==='program'?' ready':(s.active?' ok':'')));
  const c=$('connect');c.disabled=s.busy||(s.hosting&&!s.active);c.textContent=s.busy?'Working…':(s.active?'Disconnect':'Connect');
  c.classList.toggle('primary',!s.active);
  $('err').hidden=!s.error;$('err').textContent=s.error||'';
  const ws2=s.warnings.slice();if(s.mic_side==='one_sided')ws2.push('Your mic only plays on one side. In OBS: Audio Mixer, \u22ee next to your mic, Advanced Audio Properties, tick Mono.');
  $('warn').hidden=!ws2.length;$('warn').textContent=ws2.join(' ');
  $('fixobs').hidden=!s.obs_fixable;
  stat('v_obs',s.obs_ok?'Connected':s.obs_status,s.obs_ok?'ok':'bad');
  stat('v_host',s.active?(s.host_status==='connected'?'Connected':s.host_status):'Not connected',s.active?(s.host_status==='connected'?'ok':'wait'):'');
  stat('v_stream',{live:'Live',starting:'Starting',reconnecting:'Reconnecting',off:'Off'}[s.stream_status]||s.stream_status,
    s.stream_status==='live'?'ok':(s.stream_status==='off'?'':'wait'));
  if(s.multitrack)stat('v_rec','Saved on the host\u2019s PC','');else stat('v_rec',s.recording?'Recording':'Not recording',s.recording?'rec':'');
  const n=s.net||{};stat('v_net',s.active&&n.congestion!=null?`${Math.round(n.congestion*100)}% busy, ${n.dropped_pct||0}% dropped`:'-',
    !s.active||n.congestion==null?'':(n.congestion>0.3||n.dropped_pct>1?'bad':(n.congestion>0.1?'wait':'ok')));
  const w=$('w_me');w.classList.toggle('talking',s.talking);w.querySelector('i').style.width=pct(s.level_db)+'%';
  w.querySelector('b').style.left=pct(s.threshold_db)+'%';w.querySelector('.state').textContent=s.talking?'talking':'quiet';
  if(!dirty)fillSetup();
  renderGuide();
}
function opts(el,list,val,none){const sig=list.join('|');if(el.dataset.sig!==sig){el.dataset.sig=sig;
  el.innerHTML=`<option value="">${none||'Pick one…'}</option>`+list.map(x=>`<option>${esc(x)}</option>`).join('')}
  if(val&&!list.includes(val)&&list.length){} el.value=val||''}
function fillSetup(){
  const c=S.cfg;
  if(document.activeElement!==$('f_invite'))$('f_invite').value=c.invite;
  if(document.activeElement!==$('f_name'))$('f_name').value=c.name;
  opts($('f_quality'),S.qualities,c.quality);opts($('f_encoder'),S.encoders,c.encoder);
  $('f_auto_connect').checked=c.auto_connect;
  if($('ownScenes').open)return;
  opts($('f_game_scene'),S.scenes,c.game_scene,'None (no gameplay)');opts($('f_cam_scene'),S.scenes,c.cam_scene,'None (no facecam)');
  $('layersNote').textContent=!c.game_scene&&!c.cam_scene?'Pick at least one scene.':
    (c.game_scene&&c.cam_scene?'Sending gameplay and facecam side by side.':(c.game_scene?'Sending gameplay only. The host’s guest-cam layouts will show your gameplay.':'Sending facecam only.'));
  opts($('f_mic_input'),S.inputs.map(i=>i.name),c.mic_input);
  const gl=$('f_game_inputs'),aud=S.inputs.filter(i=>i.audio);const sig=aud.map(i=>i.name).join('|');
  if(gl.dataset.sig!==sig){gl.dataset.sig=sig;gl.innerHTML=aud.length?aud.map(i=>`<label class="check"><input type="checkbox" value="${esc(i.name)}">${esc(i.name)}<span class="kind">${esc(i.label)}</span></label>`).join(''):'<div class="dim small" style="padding:6px 0">No audio sources found. Open OBS, then click Reload from OBS.</div>'}
  gl.querySelectorAll('input').forEach(x=>x.checked=c.game_inputs.includes(x.value));
  $('f_mute_desktop_audio').checked=c.mute_desktop_audio;
}
function collect(){return{invite:$('f_invite').value.trim(),name:$('f_name').value.trim(),game_scene:$('f_game_scene').value,
  cam_scene:$('f_cam_scene').value,mic_input:$('f_mic_input').value,quality:$('f_quality').value,encoder:$('f_encoder').value,
  game_inputs:[...$('f_game_inputs').querySelectorAll('input:checked')].map(x=>x.value),
  mute_desktop_audio:$('f_mute_desktop_audio').checked,auto_connect:$('f_auto_connect').checked,guided:false}}
function guideFields(){return{invite:$('f_invite').value.trim(),name:$('f_name').value.trim(),quality:$('f_quality').value,
  encoder:$('f_encoder').value,auto_connect:$('f_auto_connect').checked}}

/* ---------- setup guide ---------- */
const NEEDS_PICK={game_window:1,window:1,display:1,cam:1,mic:1,app_audio:1,desktop_audio:1};
const MODE_NOTE={game:'Captures whatever full-screen game you’re playing. Nothing to pick.',
  game_window:'Pick your game. It has to be running to show up. Click a mode again to refresh the list.',
  window:'Pick the window to send. Click the mode again to refresh the list.',display:'Pick which screen to send.',
  cam:'Pick your webcam.',app_audio:'Pick your game. It has to be running to show up.',
  desktop_audio:'Heads up: this includes Discord, so the host may hear an echo of their own voice.',
  none_game:'Not sending gameplay. Pick a facecam below.',none_cam:'No facecam. The host shows your gameplay instead.',
  none_audio:'No game sound will be sent.'};
const G={items:{},loaded:{}};
const MONO_MSG={one_sided:'Your mic only plays on one side (left or right). In OBS: Audio Mixer, the \u22ee menu next to Multicram Mic (or your mic), Advanced Audio Properties, then tick Mono. This line goes green once it\u2019s fixed.',
  ok:'Mono check: your mic plays on both sides.',unknown:'Mono check: say something to test it.'};
function modeOf(role){const c=S.cfg;return role==='mic'?'mic':(c['src_'+role+'_mode']||'')}
function askSource(role,mode,value){G.loaded[role]=true;send({cmd:'guide_source',role,mode,value})}
function onGuideItems(m){G.items[m.role]=m;
  if(m.error){const n=document.querySelector(`.note[data-role=${m.role}]`);if(n){n.textContent=m.error;n.className='small badline note'}}
  renderGuide()}
function renderPick(role){
  const sel=document.querySelector(`select.pick[data-role=${role}]`);if(!sel)return;
  const mode=modeOf(role),it=G.items[role];
  const show=!!NEEDS_PICK[mode];sel.hidden=!show;
  if(role==='audio')$('g_refresh_apps').hidden=mode!=='app_audio';
  if(!show||!it||it.mode!==mode)return;
  const sig=mode+'|'+it.items.map(i=>i.name+'='+i.value).join('|');
  if(sel.dataset.sig!==sig){sel.dataset.sig=sig;
    sel.innerHTML=`<option value="">${it.items.length?'Pick one…':'Nothing found. Is it open or plugged in?'}</option>`+
      it.items.map((i,k)=>`<option value="${k}" ${i.enabled===false?'disabled':''}>${esc(i.name)}</option>`).join('')}
  const k=it.items.findIndex(i=>i.value!==null&&i.value!==''&&i.value===it.value);
  if(document.activeElement!==sel)sel.value=k>=0?String(k):''}
function renderGuide(){
  if(!S)return;const s=S,c=s.cfg;
  // step 1: OBS
  $('g_obs').textContent=s.obs_ok?'Connected to OBS':(s.obs_fixable?'OBS’s connection is turned off':'Waiting for OBS');
  $('g_obs').className=s.obs_ok?'okline':(s.obs_fixable?'badline':'wait');$('g_fix').hidden=!s.obs_fixable;
  // step 2: invite
  const pr=s.probe||{};const pe=$('g_probe');
  pe.textContent=pr.state==='checking'?'Checking':(pr.msg||(c.invite?'Click Check to test the code.':''));
  pe.className='small '+(pr.state==='ok'?'okline':(pr.state==='fail'?'badline':(pr.state==='checking'?'wait':'dim')));
  // mode buttons, pickers and notes
  for(const role of ['game','cam','audio']){const mode=modeOf(role)||(role==='cam'?'none':'');
    document.querySelectorAll(`.modes[data-role=${role}] button`).forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===mode));
    const n=document.querySelector(`.note[data-role=${role}]`);
    if(!(G.items[role]&&G.items[role].error)){n.className='small dim note';n.textContent=mode?(MODE_NOTE[mode==='none'?'none_'+role:mode]||''):''}}
  for(const role of ['game','cam','mic','audio']){
    const mode=modeOf(role);
    if(s.obs_ok&&NEEDS_PICK[mode]&&!G.loaded[role]&&!s.active)askSource(role,mode);
    renderPick(role)}
  const w=$('g_meter');w.classList.toggle('talking',s.talking);w.querySelector('i').style.width=pct(s.level_db)+'%';
  w.querySelector('b').style.left=pct(s.threshold_db)+'%';w.querySelector('.state').textContent=c.mic_input?(s.talking?'talking':'quiet'):'no mic';
  const mo=$('g_mono');mo.textContent=c.mic_input?(MONO_MSG[s.mic_side]||''):'';mo.className='small '+(s.mic_side==='one_sided'?'badline':(s.mic_side==='ok'?'okline':'dim'));
  // step states
  const picked=r=>{const it=G.items[r];return !NEEDS_PICK[modeOf(r)]||(it&&it.value!==null&&it.value!==''&&it.value!==undefined)};
  const done={obs:s.obs_ok,invite:pr.state==='ok',
    game:!!c.src_game_mode&&(c.src_game_mode==='none'?!!c.cam_scene:picked('game')),
    cam:modeOf('cam')!=='cam'||picked('cam'),mic:!!c.mic_input&&picked('mic'),audio:!!c.src_audio_mode,quality:!!c.quality,done:s.active};
  if(!c.guided){done.game=done.cam=done.audio=true;done.mic=true}
  let now=null;
  for(const k of ['obs','invite','game','cam','mic','audio','quality','done']){const li=$('st_'+k);
    const d=!!done[k]&&k!=='done';li.classList.toggle('done',d);
    const isNow=!d&&now===null;if(isNow)now=k;li.classList.toggle('now',isNow);li.classList.toggle('later',!d&&!isNow)}
  const ready=now==='done';$('g_go').disabled=!ready||s.busy||s.hosting;
  $('g_go').textContent=s.active?'Connected':'Connect now';
  $('g_ready').textContent=s.hosting?'This PC is hosting. Turn hosting off on the Host tab first.':
    (ready?(s.active?'You’re connected. See the Go live tab.':'All set.'):'Finish the steps above first.');
  $('ownScenes').querySelector('summary').textContent=c.guided?'Use my own OBS scenes instead (advanced)':
    'Using your own OBS scenes (advanced). Pick a gameplay option above to go back to Multicram’s scenes.';
}
let saveT;function saveGuide(probe){clearTimeout(saveT);saveT=setTimeout(()=>{send({cmd:'save',cfg:guideFields()});if(probe)send({cmd:'guide_probe',invite:$('f_invite').value.trim()})},250)}
document.querySelectorAll('.modes').forEach(g=>g.querySelectorAll('button').forEach(b=>b.onclick=()=>{
  const role=g.dataset.role;G.items[role]=null;askSource(role,b.dataset.mode)}));
document.querySelectorAll('select.pick').forEach(sel=>sel.onchange=()=>{const role=sel.dataset.role,it=G.items[role];
  if(!it||sel.value==='')return;askSource(role,modeOf(role),it.items[+sel.value].value)});
$('g_refresh_apps').onclick=()=>askSource('audio','app_audio');
$('f_invite').addEventListener('input',()=>{if(/^MCR1-\S{20,}$/.test($('f_invite').value.trim()))saveGuide(true)});
$('f_invite').addEventListener('change',()=>saveGuide(true));
for(const id of ['f_name','f_quality','f_encoder','f_auto_connect'])$(id).addEventListener('change',()=>saveGuide(false));
$('g_check').onclick=()=>saveGuide(true);
$('g_fix').onclick=()=>send({cmd:'fix_obs'});
$('g_go').onclick=()=>{showTab('live');send({cmd:'connect'})};

/* ---------- host's stream preview ---------- */
let hvPaused=false,hvSent=null,hvUrl=null;
$('hv_pause').onclick=()=>{hvPaused=!hvPaused;$('hv_pause').textContent=hvPaused?'Resume':'Pause';$('hv_pause').classList.toggle('toggled',hvPaused)};
$('hv_fps').onchange=()=>{hvSent=null};
const hvWait=ms=>new Promise(r=>setTimeout(r,ms));
async function hostViewLoop(){
  for(;;){
    const fps=+$('hv_fps').value;
    const want=!!(S&&S.active&&S.host_status==='connected'&&!hvPaused&&!document.hidden&&tab==='live');
    const key=want?'on'+fps:'off';
    if(key!==hvSent){hvSent=key;send({cmd:'host_preview',on:want,fps,w:640})}
    const scr=$('hv_screen'),em=$('hv_empty');
    if(!want){scr.classList.remove('has-frame');
      em.textContent=!S||!S.active?'Connect to see the host\u2019s stream.':(hvPaused?'Preview paused.':'Waiting for the host\u2026');
      await hvWait(400);continue}
    if(S.host_preview_off){scr.classList.remove('has-frame');em.textContent='The host has turned off stream sharing.';await hvWait(800);continue}
    const t0=performance.now();
    try{const r=await fetch(`${BASE}/host_frame`,{cache:'no-store'});
      if(r.status===200){const u=URL.createObjectURL(await r.blob());$('hv_img').src=u;if(hvUrl)URL.revokeObjectURL(hvUrl);hvUrl=u;scr.classList.add('has-frame')}
      else{em.textContent='Waiting for the host\u2019s picture\u2026'}}catch(e){}
    await hvWait(Math.max(0,1000/fps-(performance.now()-t0)));
  }
}
hostViewLoop();
ChatUI.init($('chatbox'),{me:'guest',usLabel:'Us',otherName:'the host',emptyUs:'Messages between you and the host show up here. Viewers never see them.',
  usTip:'Us is private between you and the host. Viewers shows the stream\u2019s YouTube and Twitch chat, read-only.',
  setupHint:'the host sets this up',send:t=>send({cmd:'chat',text:t})});
$('themeSwitch').outerHTML=THEME_SWITCH;
Theme.init(p=>send({cmd:'theme',value:p}));Tips.init();
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>showTab(b.dataset.tab));
$('ownScenes').addEventListener('change',()=>dirty=true);
$('connect').onclick=()=>{if(S&&S.active)send({cmd:'disconnect'});else{dirty=false;send({cmd:'connect'})}};
$('fixobs').onclick=()=>send({cmd:'fix_obs'});
$('reload').onclick=()=>send({cmd:'reload'});
$('paste').onclick=async()=>{try{$('f_invite').value=(await navigator.clipboard.readText()).trim();saveGuide(true)}catch(e){$('f_invite').focus()}};
$('save').onclick=()=>{send({cmd:'save',cfg:collect()});dirty=false};
window.onSaved=(ok,msg)=>{const m=$('savemsg');m.hidden=false;m.textContent=msg;m.className='notice '+(ok?'good':'err');
  if(ok){setTimeout(()=>m.hidden=true,2500)}else dirty=true};
connectWS();
"""

GUEST_HTML = ("<!DOCTYPE html><html lang=\"en\" data-theme=\"dark\"><head><meta charset=\"utf-8\"><title>Multicram Guest</title>"
              "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><style>" + THEME_CSS + PAGE_CSS +
              "</style></head><body>" + BODY + "<script>" + THEME_JS + PAGE_JS + "</script></body></html>")
