"""Shared look for every Multicram screen (host window, OBS dock, guest window).

Broadcast-switcher feel: red/green/amber are reserved for tally and talk state,
everything interactive is drawn in ink so the state colours always mean something.
"""
from common.ui_fonts import FONT_CSS

THEME_CSS = FONT_CSS + r"""
:root{
  --red:#E0393E; --red-glow:rgba(224,57,62,.45);
  --green:#22B573; --green-glow:rgba(34,181,115,.4);
  --amber:#EFA530;
  --r-key:6px; --r-panel:10px;
  --cond:'Barlow Condensed','Arial Narrow',sans-serif;
  --body:'Barlow','Segoe UI',system-ui,sans-serif;
}
html[data-theme=dark]{
  --bg:#1C1F26; --panel:#252932; --well:#171A20; --line:#353A47; --line-soft:#2D313C;
  --text:#E9ECF1; --dim:#8B93A3; --ink:#E9ECF1; --on-ink:#1C1F26; --key:#2E333E; --key-hi:#383E4B;
  --shadow:0 1px 0 rgba(255,255,255,.04) inset, 0 2px 0 rgba(0,0,0,.35);
  color-scheme:dark;
}
html[data-theme=light]{
  --bg:#E7E9EE; --panel:#FFFFFF; --well:#EEF0F3; --line:#D2D6DE; --line-soft:#E3E6EB;
  --text:#181B21; --dim:#5B6270; --ink:#181B21; --on-ink:#FFFFFF; --key:#F6F7F9; --key-hi:#FFFFFF;
  --shadow:0 1px 0 rgba(255,255,255,.9) inset, 0 2px 0 rgba(24,27,33,.12);
  color-scheme:light;
}
*{box-sizing:border-box}
[hidden]{display:none!important}
html,body{margin:0;background:var(--bg);color:var(--text)}
body{font:15px/1.45 var(--body);-webkit-font-smoothing:antialiased;padding:14px;min-height:100vh}
button,input,select{font:inherit;color:inherit}
:focus-visible{outline:2px solid var(--ink);outline-offset:2px}

/* header */
.top{display:flex;align-items:center;gap:12px;margin-bottom:14px}
.mark{display:flex;align-items:center;gap:9px;font:700 26px/1 var(--cond);letter-spacing:-.025em;margin-right:auto}
.mark small{font:600 15px/1 var(--cond);letter-spacing:0;color:var(--dim);margin-left:2px}
.lamp{width:12px;height:12px;border-radius:50%;background:var(--line);transition:background .15s,box-shadow .15s}
.lamp.live{background:var(--red);box-shadow:0 0 0 3px var(--red-glow)}
.lamp.ready{background:var(--amber)}
.lamp.ok{background:var(--green)}

body.embedded{padding-top:12px}
body.embedded>.top{display:none}
/* theme switch */
.seg{display:inline-flex;background:var(--well);border:1px solid var(--line);border-radius:99px;padding:2px}
.seg button{border:0;background:none;padding:3px 10px;border-radius:99px;font-size:13px;color:var(--dim);cursor:pointer}
.seg button[aria-pressed=true]{background:var(--panel);color:var(--text);box-shadow:0 1px 2px rgba(0,0,0,.18)}

/* panels */
.panel{background:var(--panel);border:1px solid var(--line-soft);border-radius:var(--r-panel);padding:14px;margin-bottom:12px}
.panel h2{font:600 14px/1.2 var(--body);margin:0 0 10px;color:var(--dim)}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.spread{justify-content:space-between}
.dim{color:var(--dim)} .small{font-size:13px}

/* status chips */
.chips{display:flex;gap:6px;flex-wrap:wrap}
.chip{display:inline-flex;align-items:center;gap:6px;padding:3px 10px 3px 8px;border-radius:99px;background:var(--well);
  border:1px solid var(--line-soft);font-size:13px;white-space:nowrap}
.chip::before{content:"";width:7px;height:7px;border-radius:50%;background:var(--dim)}
.chip.ok::before{background:var(--green)} .chip.bad::before{background:var(--red)} .chip.wait::before{background:var(--amber)}
.chip.plain::before{display:none}

/* switcher keys: the signature element */
.keys{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
.key{position:relative;border:1px solid var(--line);background:var(--key);border-radius:var(--r-key);box-shadow:var(--shadow);
  padding:18px 6px 10px;cursor:pointer;font:700 19px/1 var(--cond);letter-spacing:.01em;text-align:center;
  transition:transform .06s,background .12s}
.key::before{content:"";position:absolute;left:8px;right:8px;top:6px;height:4px;border-radius:2px;background:var(--line);transition:background .12s,box-shadow .12s}
.key:hover{background:var(--key-hi)} .key:active{transform:translateY(1px)}
.key.on::before{background:var(--red);box-shadow:0 0 8px var(--red-glow)}
.key.on{border-color:var(--red)}
.key.talk::after{content:"";position:absolute;inset:-4px;border-radius:9px;border:2px solid var(--green);opacity:.85}
.key.locked .tag{display:block}
.key .tag{display:none;font:600 11px/1 var(--body);color:var(--amber);margin-top:5px}
.key[disabled]{opacity:.35;cursor:not-allowed}
.auto{margin-top:8px;width:100%}

/* buttons */
.btn{border:1px solid var(--line);background:var(--key);border-radius:8px;padding:8px 14px;cursor:pointer;box-shadow:var(--shadow)}
.btn:hover{background:var(--key-hi)}
.btn.primary{background:var(--ink);color:var(--on-ink);border-color:var(--ink);box-shadow:none;font-weight:600}
.btn.primary:hover{opacity:.88}
.btn.toggled{background:var(--ink);color:var(--on-ink);border-color:var(--ink)}
.btn.big{width:100%;padding:16px;font:700 24px/1 var(--cond);letter-spacing:.01em;border-radius:var(--r-panel)}
.btn[disabled]{opacity:.5;cursor:progress}

/* meters */
.who{display:grid;grid-template-columns:76px 1fr 54px;gap:10px;align-items:center;margin:6px 0}
.who .name{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.who .state{font-size:13px;color:var(--dim);text-align:right}
.who.talking .state{color:var(--green);font-weight:600}
.meter{position:relative;height:12px;background:var(--well);border:1px solid var(--line-soft);border-radius:6px;overflow:hidden}
.meter i{position:absolute;left:0;top:0;bottom:0;width:0;background:var(--dim);opacity:.55;transition:width .08s linear}
.who.talking .meter i{background:var(--green);opacity:1}
.meter b{position:absolute;top:-1px;bottom:-1px;width:2px;background:var(--text);opacity:.6}

/* fields */
label.f{display:block;font-size:13px;color:var(--dim);margin:10px 0 4px}
input[type=text],input[type=number],select{width:100%;background:var(--well);border:1px solid var(--line);border-radius:7px;padding:7px 9px}
select[multiple]{padding:4px}
input[type=range]{width:100%;accent-color:var(--ink)}
.check{display:flex;gap:8px;align-items:flex-start;margin:8px 0;font-size:14px;cursor:pointer}
.check input{margin-top:3px;accent-color:var(--ink)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:0 12px}
code.invite{display:block;word-break:break-all;background:var(--well);border:1px solid var(--line-soft);border-radius:7px;
  padding:9px;font:13px/1.4 ui-monospace,Consolas,monospace;user-select:all}
details>summary{cursor:pointer;font-weight:600;color:var(--dim);list-style:none}
details>summary::-webkit-details-marker{display:none}
details>summary::before{content:"+ "} details[open]>summary::before{content:"\2013  "}
.log{font-size:13px;color:var(--dim);max-height:140px;overflow:auto}
.log div{padding:2px 0;border-bottom:1px solid var(--line-soft)}
.notice{border-left:3px solid var(--amber);padding:6px 10px;background:var(--well);border-radius:0 7px 7px 0;font-size:14px;margin-top:10px}
.notice.err{border-color:var(--red)}
.notice.good{border-color:var(--green)}
/* (i) info buttons + popover */
.info{display:inline-grid;place-items:center;width:18px;height:18px;flex:none;border-radius:50%;border:1.5px solid var(--dim);
  background:none;color:var(--dim);font:italic 700 11px/1 Georgia,'Times New Roman',serif;padding:0;cursor:help;vertical-align:middle;margin-left:4px}
.info:hover,.info[aria-expanded=true]{border-color:var(--text);color:var(--text)}
.key .info{position:absolute;right:5px;bottom:5px;width:16px;height:16px;font-size:10px;margin:0}
#tip{position:fixed;z-index:50;max-width:290px;background:var(--ink);color:var(--on-ink);border-radius:8px;padding:9px 11px;
  font:14px/1.4 var(--body);box-shadow:0 8px 24px rgba(0,0,0,.28);pointer-events:none;opacity:0;transform:translateY(3px);
  transition:opacity .12s,transform .12s}
#tip.show{opacity:1;transform:none}
#tip b{display:block;margin-bottom:2px}
/* chat (private + viewer) */
.chat .ctabs{display:flex;align-items:center;gap:8px;margin-bottom:8px}
.chat .ctabs .seg button{padding:4px 14px}
.chat .badge{display:inline-block;min-width:18px;padding:0 5px;border-radius:9px;background:var(--red);color:#fff;font-size:11px;font-weight:700;text-align:center;margin-left:4px}
.chat .list{height:300px;overflow-y:auto;background:var(--well);border:1px solid var(--line-soft);border-radius:8px;padding:6px 8px;font-size:14px}
.chat .msg{padding:4px 0;line-height:1.35;word-wrap:break-word;border-bottom:1px solid var(--line-soft)}
.chat .msg:last-child{border-bottom:0}
.chat .msg .who{font-weight:700;margin-right:6px;display:inline}
.chat .msg.mine .who{color:var(--dim)}
.chat .msg time{float:right;color:var(--dim);font-size:11px;margin-left:8px}
.chat .msg img{height:22px;vertical-align:middle;margin:0 1px}
.chat .plat{display:inline-block;font:700 10px/1 var(--body);padding:3px 5px;border-radius:4px;margin-right:6px;vertical-align:1px;color:#fff}
.chat .plat.youtube{background:#E0393E}.chat .plat.twitch{background:#8A5CF5}
.chat .tag{font-size:10px;font-weight:700;border:1px solid var(--line);border-radius:4px;padding:1px 4px;margin-right:5px;color:var(--dim)}
.chat .msg.superchat{background:rgba(239,165,48,.14);border-radius:6px;padding:6px;border:0;margin:3px 0}
.chat .msg.member{background:rgba(34,181,115,.12);border-radius:6px;padding:6px;border:0;margin:3px 0}
.chat .amount{display:inline-block;background:var(--amber);color:#1B1E24;font-weight:700;font-size:12px;border-radius:5px;padding:1px 6px;margin-right:6px}
.chat .empty{color:var(--dim);font-size:13px;padding:10px 2px}
.chat .compose{display:flex;gap:6px;margin-top:8px}
.chat .compose input{flex:1}
.chat .quick{display:flex;flex-wrap:wrap;gap:5px;margin-top:6px}
.chat .quick button{border:1px solid var(--line);background:var(--key);border-radius:99px;padding:3px 10px;font-size:13px;cursor:pointer}
.chat .quick button:hover{background:var(--key-hi)}
.chat .vstat{font-size:13px;margin-bottom:6px;display:flex;flex-direction:column;gap:2px}
.chat .newer{display:none;margin:-34px auto 8px;position:relative;width:max-content;font-size:12px;padding:3px 10px;border-radius:99px;
  background:var(--ink);color:var(--on-ink);border:0;cursor:pointer}
.chat .newer.show{display:block}
/* step-by-step setup guides */
.guide{list-style:none;margin:0 0 12px;padding:0;counter-reset:st}
.guide>li{counter-increment:st;background:var(--panel);border:1px solid var(--line-soft);border-radius:var(--r-panel);padding:12px 14px;margin-bottom:8px}
.guide .sh{display:flex;align-items:center;gap:10px}
.guide .sh b{font-size:16px}
.guide .sm{width:26px;height:26px;border-radius:50%;flex:none;display:grid;place-items:center;font:700 14px/1 var(--cond);
  border:1.5px solid var(--line);color:var(--dim)}
.guide .sm::before{content:counter(st)}
.guide li.done .sm{background:var(--green);border-color:var(--green);color:#fff}
.guide li.done .sm::before{content:"\2713"}
.guide li.now{border-color:var(--ink)}
.guide li.now .sm{background:var(--ink);border-color:var(--ink);color:var(--on-ink)}
.guide .sb{margin:10px 0 0 36px}
.guide li.later .sb{opacity:.55}
.guide .seg{flex-wrap:wrap;border-radius:12px}
.guide .seg button{padding:5px 11px}
.guide select.pick{margin-top:8px}
.wait::after{content:"";display:inline-block;width:1.2em;text-align:left;animation:dots 1.2s steps(4) infinite}
@keyframes dots{0%{content:""}25%{content:"."}50%{content:".."}75%{content:"..."}}
.okline{color:var(--green);font-weight:600}
.badline{color:var(--red)}
.subtabs{margin-bottom:12px}
.subtabs button{padding:6px 18px;font-size:14px}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
"""

THEME_JS = r"""
const Theme={
  pref:'system',
  apply(p){this.pref=p||'system';
    const dark=this.pref==='dark'||(this.pref==='system'&&matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.dataset.theme=dark?'dark':'light';
    document.querySelectorAll('[data-theme-btn]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.themeBtn===this.pref));
    try{localStorage.setItem('multicram-theme',this.pref)}catch(e){}},
  init(onPick){let p='system';try{p=localStorage.getItem('multicram-theme')||'system'}catch(e){}
    this.apply(p);
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change',()=>this.apply(this.pref));
    document.querySelectorAll('[data-theme-btn]').forEach(b=>b.onclick=()=>{this.apply(b.dataset.themeBtn);onPick&&onPick(this.pref)})}
};
/* Info buttons: <button class="info" data-tip="Title|Body text">i</button>, or info('Title','Body') in templates */
const Tips={
  el:null,pinned:null,
  init(){this.el=document.createElement('div');this.el.id='tip';this.el.setAttribute('role','tooltip');document.body.appendChild(this.el);
    document.addEventListener('mouseover',e=>{const b=e.target.closest('.info');if(b&&!this.pinned)this.show(b)});
    document.addEventListener('mouseout',e=>{const b=e.target.closest('.info');if(b&&!this.pinned)this.hide()});
    document.addEventListener('focusin',e=>{const b=e.target.closest('.info');if(b)this.show(b)});
    document.addEventListener('focusout',e=>{if(e.target.closest('.info')&&!this.pinned)this.hide()});
    document.addEventListener('click',e=>{const b=e.target.closest('.info');
      if(b){e.preventDefault();e.stopPropagation();if(this.pinned===b){this.pinned=null;this.hide()}else{this.pinned=b;this.show(b)}return}
      if(this.pinned){this.pinned=null;this.hide()}},true);
    document.addEventListener('keydown',e=>{if(e.key==='Escape'){this.pinned=null;this.hide()}});
    addEventListener('scroll',()=>{if(this.cur)this.place(this.cur)},true)},
  show(b){const [t,...rest]=b.dataset.tip.split('|');const body=rest.join('|');
    this.el.innerHTML=body?`<b>${t}</b>${body}`:t;this.cur=b;
    document.querySelectorAll('.info[aria-expanded=true]').forEach(x=>x.setAttribute('aria-expanded','false'));
    b.setAttribute('aria-expanded','true');this.place(b);this.el.classList.add('show')},
  place(b){const r=b.getBoundingClientRect(),w=this.el.offsetWidth,h=this.el.offsetHeight;
    let x=Math.min(Math.max(8,r.left+r.width/2-w/2),innerWidth-w-8),y=r.bottom+8;
    if(y+h>innerHeight-8)y=r.top-h-8;this.el.style.left=x+'px';this.el.style.top=Math.max(8,y)+'px'},
  hide(){this.el.classList.remove('show');this.cur=null;document.querySelectorAll('.info[aria-expanded=true]').forEach(x=>x.setAttribute('aria-expanded','false'))}
};
const esc=t=>String(t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const info=(title,body)=>`<button type="button" class="info" aria-label="About: ${esc(title)}" data-tip="${esc(title)}|${esc(body)}">i</button>`;
const BASE=location.pathname.replace(/\/+$/,'');
if(new URLSearchParams(location.search).has('embedded'))document.body.classList.add('embedded');

/* ---------- chat panel (private "Us" + viewer chat), shared by both tabs ---------- */
const ChatUI={
  root:null,opts:null,tab:'us',unread:{us:0,viewers:0},sound:true,
  QUICK:['Ready?','Going live!','BRB','Mute your mic','Can’t hear you','Wrap it up','👍','😂'],
  init(root,opts){this.root=root;this.opts=opts;
    try{this.sound=localStorage.getItem('multicram-chat-sound')!=='0'}catch(e){}
    root.classList.add('chat');
    root.innerHTML=`<div class="ctabs"><div class="seg" role="tablist"><button data-ct="us" aria-pressed="true">${esc(opts.usLabel||'Us')}<span class="badge" data-un="us" hidden></span></button><button data-ct="viewers" aria-pressed="false">Viewers<span class="badge" data-un="viewers" hidden></span></button></div>
      ${info('Chat',opts.usTip)}<span style="margin-left:auto"></span><button class="btn" data-snd style="padding:4px 10px;font-size:13px"></button>${info('Sound','Plays a short sound when the other person sends you a message. Viewer messages never make a sound.')}</div>
      <div class="vstat" data-vstat hidden></div>
      <div class="list" data-list="us" role="log" aria-live="polite"></div><div class="list" data-list="viewers" role="log" hidden></div>
      <button class="newer" data-newer>New messages below</button>
      <div data-compose><div class="compose"><input type="text" data-in maxlength="500" placeholder="Message ${esc(opts.otherName||'')}…" aria-label="Chat message"><button class="btn primary" data-send>Send</button></div>
      <div class="quick">${this.QUICK.map(q=>`<button type="button" data-q="${esc(q)}">${esc(q)}</button>`).join('')}</div></div>
      <div data-vextra></div>`;
    root.querySelectorAll('[data-ct]').forEach(b=>b.onclick=()=>this.show(b.dataset.ct));
    const inp=root.querySelector('[data-in]');
    const go=()=>{const t=inp.value.trim();if(t){opts.send(t);inp.value=''}};
    root.querySelector('[data-send]').onclick=go;inp.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();go()}};
    root.querySelectorAll('[data-q]').forEach(b=>b.onclick=()=>opts.send(b.dataset.q));
    const snd=root.querySelector('[data-snd]');const paint=()=>snd.textContent=this.sound?'Sound on':'Sound off';paint();
    snd.onclick=()=>{this.sound=!this.sound;try{localStorage.setItem('multicram-chat-sound',this.sound?'1':'0')}catch(e){}paint()};
    root.querySelectorAll('.list').forEach(l=>l.onscroll=()=>{if(this.atBottom(l))root.querySelector('[data-newer]').classList.remove('show')});
    root.querySelector('[data-newer]').onclick=()=>{const l=this.list(this.tab);l.scrollTop=l.scrollHeight;root.querySelector('[data-newer]').classList.remove('show')};
    this.empty('us');this.empty('viewers')},
  list(t){return this.root.querySelector(`[data-list=${t}]`)},
  atBottom(l){return l.scrollHeight-l.scrollTop-l.clientHeight<40},
  show(t){this.tab=t;this.root.querySelectorAll('[data-ct]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.ct===t));
    for(const k of ['us','viewers'])this.list(k).hidden=k!==t;
    this.root.querySelector('[data-compose]').hidden=t!=='us';this.root.querySelector('[data-vstat]').hidden=t!=='viewers';
    this.root.querySelector('[data-vextra]').hidden=t!=='viewers';
    this.unread[t]=0;this.badges();const l=this.list(t);l.scrollTop=l.scrollHeight},
  badges(){for(const k of ['us','viewers']){const b=this.root.querySelector(`[data-un=${k}]`);b.hidden=!this.unread[k];b.textContent=this.unread[k]>99?'99+':this.unread[k]}},
  empty(t){const l=this.list(t);if(!l.children.length)l.innerHTML=`<div class="empty">${t==='us'?esc(this.opts.emptyUs||'No messages yet.'):'Viewer messages from YouTube and Twitch show up here once a source is set up and you’re live.'}</div>`},
  time(ts){const d=new Date(ts);return d.toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})},
  runs(rs){return (rs||[]).map(r=>r.e?`<img src="${esc(r.e)}" alt="${esc(r.alt||'')}" title="${esc(r.alt||'')}" loading="lazy">`:esc(r.t||'')).join('')},
  render(t,m){const d=document.createElement('div');
    if(t==='us'){const mine=m.from===this.opts.me;d.className='msg'+(mine?' mine':'');
      d.innerHTML=`<time>${this.time(m.ts)}</time><span class="who">${esc(mine?'You':m.name)}</span>${esc(m.text)}`}
    else{d.className='msg '+(m.kind||'');const tags=(m.badges||[]).filter(b=>b!=='verified').map(b=>`<span class="tag">${{owner:'host',mod:'mod',member:'member',vip:'vip'}[b]||b}</span>`).join('');
      const col=m.color&&m.platform==='twitch'?` style="color:${esc(m.color)}"`:'';
      d.innerHTML=`<time>${this.time(m.ts)}</time><span class="plat ${m.platform}">${m.platform==='youtube'?'YT':'TW'}</span>${tags}${m.amount?`<span class="amount">${esc(m.amount)}</span>`:''}<span class="who"${col}>${esc(m.author)}</span>${this.runs(m.runs)}`}
    return d},
  add(t,m,quiet){const l=this.list(t);const stick=this.atBottom(l);const e=l.querySelector('.empty');if(e)e.remove();
    l.appendChild(this.render(t,m));while(l.children.length>300)l.firstChild.remove();
    if(stick||quiet)l.scrollTop=l.scrollHeight;else if(t===this.tab)this.root.querySelector('[data-newer]').classList.add('show');
    if(quiet)return;
    const fromOther=t==='us'&&m.from!==this.opts.me;
    if((t!==this.tab||document.hidden)&&(t==='viewers'||fromOther)){this.unread[t]++;this.badges()}
    if(fromOther&&this.sound)this.beep()},
  history(t,msgs){const l=this.list(t);l.innerHTML='';(msgs||[]).forEach(m=>this.add(t,m,true));this.empty(t)},
  handle(ev){if(ev.type==='chat')this.add('us',ev.msg);else if(ev.type==='vchat')this.add('viewers',ev.msg);
    else if(ev.type==='chat_history')this.history('us',ev.msgs);else if(ev.type==='vchat_history')this.history('viewers',ev.msgs);else return false;return true},
  status(cs){const v=this.root.querySelector('[data-vstat]');const yt=(cs||{}).youtube||{},tw=(cs||{}).twitch||{};
    const line=(n,x,key)=>{if(!x[key])return `<span class="dim">${n}: not set up${this.opts.setupHint?' ('+this.opts.setupHint+')':''}</span>`;
      const cls=x.state==='live'?'okline':(x.state==='error'?'badline':'wait');
      return `<span class="${cls}">${n}: ${esc(x.detail||x.state)}${x.title?' — '+esc(x.title):''}</span>`};
    const html=line('YouTube',yt,'target')+line('Twitch',tw,'channel');if(v.dataset.h!==html){v.dataset.h=html;v.innerHTML=html}},
  beep(){try{const a=this._ac||(this._ac=new (window.AudioContext||window.webkitAudioContext)());const t=a.currentTime;
    for(const [f,dt] of [[880,0],[1320,.09]]){const o=a.createOscillator(),g=a.createGain();o.frequency.value=f;o.connect(g);g.connect(a.destination);
      g.gain.setValueAtTime(.0001,t+dt);g.gain.exponentialRampToValueAtTime(.12,t+dt+.01);g.gain.exponentialRampToValueAtTime(.0001,t+dt+.12);o.start(t+dt);o.stop(t+dt+.14)}}catch(e){}}
};
const fmtTime=s=>{s=Math.max(0,s|0);const h=s/3600|0,m=(s%3600)/60|0,x=s%60;return (h?h+':'+String(m).padStart(2,'0'):m)+':'+String(x).padStart(2,'0')};
const THEME_SWITCH='<div class="seg" role="group" aria-label="Theme"><button data-theme-btn="system">Auto</button><button data-theme-btn="light">Light</button><button data-theme-btn="dark">Dark</button></div>';
"""
