"""Multicram host page: the same page is the OBS dock (narrow) and the host window (wide)."""
from common.ui_theme import THEME_CSS, THEME_JS

PAGE_CSS = r"""
.layout{display:grid;gap:0 12px}
@media (min-width:780px){.layout{grid-template-columns:1.15fr 1fr}}
.statuspanel{display:flex;flex-direction:column;gap:10px}
.chips .chip{padding-right:4px}
.vol{display:grid;grid-template-columns:58px 1fr 46px auto;gap:10px;align-items:center;margin:8px 0}
.vol output{font-size:13px;color:var(--dim);text-align:right}
.recstate{display:flex;gap:16px;flex-wrap:wrap;margin-top:10px;font-size:14px}
.recstate span::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--line);margin-right:6px;vertical-align:1px}
.recstate span.on::before{background:var(--red)}
.fieldrow{display:flex;align-items:center}
.fieldrow label.f{flex:1}
.lrows{display:flex;flex-direction:column;gap:8px}
.lrow{display:grid;grid-template-columns:112px 1fr auto;gap:10px;align-items:center}
.lrow .thumb{width:112px;aspect-ratio:16/9;background:#0E1014;border-radius:6px;object-fit:cover;display:block}
.lrow .lname{font-weight:600;display:flex;align-items:center;margin-bottom:4px}
@media (max-width:440px){.lrow{grid-template-columns:1fr auto}.lrow .thumb{display:none}}
.tune{display:grid;grid-template-columns:150px 1fr 64px auto;gap:10px;align-items:center;margin:8px 0}
.tune output{font-size:13px;color:var(--dim);text-align:right;font-variant-numeric:tabular-nums}
.tunes{border-top:1px solid var(--line-soft);margin-top:10px;padding-top:4px}
@media (max-width:440px){.tune{grid-template-columns:1fr 54px auto}.tune input{grid-column:1/-1;grid-row:2}}
.meter.settable{cursor:pointer}
.show{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.show .clock{font:700 30px/1 var(--cond);letter-spacing:.01em;min-width:120px}
.show .clock.live{color:var(--red)}
.show .clock.count{color:var(--amber)}
.srcs{display:grid;grid-template-columns:1fr 1fr auto;gap:8px;align-items:end;margin-top:8px}
@media (max-width:560px){.srcs{grid-template-columns:1fr}}
.cg{display:inline-flex;align-items:center;white-space:nowrap}
@media (max-width:440px){.keys{grid-template-columns:1fr 1fr}}
.screen{position:relative;aspect-ratio:16/9;background:#0E1014;border-radius:8px;overflow:hidden;margin-top:10px}
.screen img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;display:none}
.screen.has-frame img{display:block}
.screen .empty{position:absolute;inset:0;display:grid;place-items:center;color:#8B93A3;font-size:14px;text-align:center;padding:12px}
.screen.has-frame .empty{display:none}
.screen .badge{position:absolute;left:8px;top:8px;background:rgba(14,16,20,.7);color:#E9ECF1;font-size:12px;padding:2px 8px;border-radius:99px}
.screen .badge.live{background:var(--red);color:#fff;font-weight:600}
.vidbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.vidbar .seg{margin-right:auto}
"""

BODY = r"""
<header class="top">
  <div class="mark"><span class="lamp" id="lamp"></span>Multicram<small>Host</small></div>
  <span id="themeSwitch"></span>
  <button type="button" class="info" data-tip="Theme|Auto follows your Windows light/dark setting. Light and Dark force one. The OBS dock and the host window share this choice.">i</button>
</header>

<div class="seg subtabs" role="tablist" aria-label="Host view"><button data-htab="guide" aria-pressed="true">Setup guide</button><button data-htab="room" aria-pressed="false">Control room</button></div>

<div id="hostGuide">
<p class="dim" style="margin:0 0 12px;max-width:70ch">Work down the list. Multicram adds its own scenes to your OBS (they all start with <b>Multicram</b>), so your existing scenes stay exactly as they are.</p>
<ol class="guide">
  <li id="h_obs"><div class="sh"><span class="sm"></span><b>Open OBS</b><button type="button" class="info" data-tip="Open OBS|Multicram controls OBS through its built-in WebSocket server. Just open OBS normally. If the connection is turned off, the Fix button turns it on, then close and reopen OBS once.">i</button></div>
    <div class="sb"><span class="wait" id="hg_obs">Waiting for OBS</span> <button class="btn" id="hg_fix" hidden>Fix OBS connection</button></div></li>

  <li id="h_start"><div class="sh"><span class="sm"></span><b>Start hosting</b><button type="button" class="info" data-tip="Start hosting|The host is the person whose OBS goes live. This adds the Multicram scenes to your OBS and opens the guest connection on ports 9000 and 9001. Multicram remembers, so next time it starts hosting by itself. If you're joining someone else's show, use the Guest tab instead.">i</button></div>
    <div class="sb"><button class="btn primary" id="enableHosting">Start hosting</button> <span class="small" id="hg_start"></span></div></li>

  <li id="h_mic"><div class="sh"><span class="sm"></span><b>Your mic</b><button type="button" class="info" data-tip="Your mic|The OBS audio source Multicram listens to, to know when you're talking. Pick the mic you already use in OBS. If it isn't in OBS yet, add one from your recording devices.">i</button></div>
    <div class="sb"><select id="hg_mic"></select>
      <div class="row" style="margin-top:8px"><button class="btn" id="hg_addmic">Add a mic from my devices</button><select class="pick" data-role="mic" hidden style="flex:1;margin:0"></select></div>
      <div class="who" id="hg_meter" style="margin-top:10px"><span class="name">Test</span><div class="meter"><i></i><b></b></div><span class="state">quiet</span></div>
      <div class="small dim">Say something. The bar should go green.</div>
      <div class="small" id="hg_mono" style="margin-top:6px"></div></div></li>

  <li id="h_game"><div class="sh"><span class="sm"></span><b>Your gameplay</b><button type="button" class="info" data-tip="Your gameplay|Builds your gameplay into a new scene called Multicram Host. Any full-screen game works for most games. Pick A specific game for borderless or windowed games, A window for anything else, or A whole screen for a monitor. Pick I'll do it myself if you'd rather fill the layout scenes by hand.">i</button></div>
    <div class="sb"><div class="seg modes" data-role="game">
        <button data-mode="game">Any full-screen game</button><button data-mode="game_window">A specific game</button><button data-mode="window">A window</button><button data-mode="display">A whole screen</button><button data-mode="none">I'll do it myself</button></div>
      <select class="pick" data-role="game" hidden></select><div class="small dim note" data-role="game"></div></div></li>

  <li id="h_audio2"><div class="sh"><span class="sm"></span><b>Your game audio</b><button type="button" class="info" data-tip="Your game audio|Adds your game's sound straight into Multicram Live, so it plays whichever layout is on screen. From an app captures just your game, which is best. Everything on my PC also grabs Discord, so your guest's voice would play twice on stream; avoid it. Pick None if your game sound is already set up in OBS some other way.">i</button></div>
    <div class="sb"><div class="seg modes" data-role="audio"><button data-mode="app_audio">From an app</button><button data-mode="desktop_audio">Everything on my PC</button><button data-mode="none">None / already set up</button></div>
      <div class="row" style="margin-top:8px;flex-wrap:nowrap"><select class="pick" data-role="audio" hidden style="flex:1;margin:0"></select><button class="btn" id="hg_refresh_apps" hidden>Refresh</button></div>
      <div class="small dim note" data-role="audio"></div></div></li>

  <li id="h_cam"><div class="sh"><span class="sm"></span><b>Your facecam</b> <span class="dim small">optional</span><button type="button" class="info" data-tip="Facecam|Leave it on None if you don't use a cam. With a cam, it goes in the bottom-right corner of the Multicram Host scene, on top of your gameplay. Move or resize it there in OBS any time.">i</button></div>
    <div class="sb"><div class="seg modes" data-role="cam"><button data-mode="none">None</button><button data-mode="cam">Camera</button></div>
      <select class="pick" data-role="cam" hidden></select><div class="small dim note" data-role="cam"></div></div></li>

  <li id="h_layouts"><div class="sh"><span class="sm"></span><b>Fill your layouts</b><button type="button" class="info" data-tip="Layouts|Multicram Live switches between four layout scenes. Pick a style for each one and click Apply to build just that one, or Fill all four. Applying replaces what's in that scene. Pick Leave as is for any scene you'd rather arrange yourself in OBS. You can change these any time in the Control room.">i</button></div>
    <div class="sb"><div class="lrows" data-lrows="guide"></div>
      <div class="row" style="margin-top:10px"><button class="btn primary" id="hg_build">Fill all four</button><button class="btn" id="hg_own">I'll arrange them myself</button></div>
      <div class="small dim" id="hg_layouts" style="margin-top:6px"></div></div></li>

  <li id="h_ports"><div class="sh"><span class="sm"></span><b>Open your ports</b><button type="button" class="info" data-tip="Port forwarding|Your guest connects straight to your PC, so your router has to let them in. In your router's settings (usually 192.168.1.1 or 192.168.0.1, under Port Forwarding or Virtual Server), forward both ports below to this PC's local IP. When Windows Firewall asks about OBS and Multicram, click Allow. You only do this once.">i</button></div>
    <div class="sb"><div class="small">Forward these to this PC:</div>
      <div class="chips" style="margin:6px 0"><span class="chip plain" id="hg_p1"></span><span class="chip plain" id="hg_p2"></span><span class="chip plain" id="hg_ip"></span></div>
      <label class="check"><input type="checkbox" id="hg_ports">I've forwarded both ports</label></div></li>

  <li id="h_audio"><div class="sh"><span class="sm"></span><b>Guest audio</b><button type="button" class="info" data-tip="Guest audio|Separate layers (recommended) bring the guest's mic and game sound in as two OBS sources you can adjust separately. That needs FFmpeg, a free one-time download. One mix sends them as a single track, needs nothing extra, and lets the guest record full quality on their own PC.">i</button></div>
    <div class="sb"><div class="seg" id="hg_amode"><button data-amode="1">Separate mic and game</button><button data-amode="0">One mix</button></div>
      <div class="row" style="margin-top:8px"><button class="btn primary" id="hg_ff" hidden>Download FFmpeg</button><span class="small" id="hg_ffs"></span></div></div></li>

  <li id="h_invite"><div class="sh"><span class="sm"></span><b>Invite your guest</b><button type="button" class="info" data-tip="Invite code|Send this to your guest, for example in a Discord DM. They paste it into the Guest tab of their Multicram. It holds your address and a secret key, so only share it with them.">i</button></div>
    <div class="sb"><code class="invite" id="hg_code"></code><div class="row" style="margin-top:8px"><button class="btn primary" id="hg_copy">Copy code</button></div></div></li>

  <li id="h_program"><div class="sh"><span class="sm"></span><b>Go-live scene</b><button type="button" class="info" data-tip="Go-live scene|Multicram Live is the only scene you put on Program. It holds the four layouts and does the switching. Your other scenes still work for anything else, like a BRB screen.">i</button></div>
    <div class="sb"><button class="btn primary" id="hg_prog">Put Multicram Live on Program</button> <span class="small" id="hg_progs"></span></div></li>

  <li id="h_done"><div class="sh"><span class="sm"></span><b>Done</b><button type="button" class="info" data-tip="Done|Everything else, like the guest video preview, camera switcher, volumes and recordings, lives in the Control room. You can come back to this guide any time.">i</button></div>
    <div class="sb"><button class="btn primary" id="hg_finish">Open the Control room</button> <span class="small dim" id="hg_wait"></span></div></li>
</ol>
</div>

<div id="roomOff" class="panel" hidden><b>Hosting is off.</b> <span class="dim">Start hosting in the Setup guide (step 2) to use the Control room.</span></div>
<div id="hostMain">
<section class="panel statuspanel" aria-label="Status">
  <div class="chips">
    <span class="cg"><span class="chip" id="c_obs">OBS</span><button type="button" class="info" data-tip="OBS link|Green: Multicram is talking to your OBS. Red: OBS is closed or its WebSocket server is off (OBS: Tools, then WebSocket Server Settings, then Enable). Multicram reconnects by itself.">i</button></span>
    <span class="cg"><span class="chip" id="c_guest">Guest offline</span><button type="button" class="info" data-tip="Guest app|Green: the guest's Multicram app is connected and sending talk signals. Amber: the guest hasn't clicked Connect yet, or TCP port 9001 isn't forwarded to this PC.">i</button></span>
    <span class="cg"><span class="chip" id="c_feed">Guest video</span><button type="button" class="info" data-tip="Guest video feed|Green: the guest's gameplay and cam video is arriving. Amber while the guest is connected means video isn't getting through: check that UDP port 9000 is forwarded and allowed through Windows Firewall for OBS. If it stalls, Multicram restarts it automatically.">i</button></span>
    <span class="cg"><span class="chip" id="c_sync" hidden>Sync</span><button type="button" class="info" id="c_sync_i" hidden data-tip="Sync|How far behind real time the guest's picture reaches you (measured from your ping to them), and how much Multicram delays your side and the camera cuts to match. With automatic sync on it keeps this up to date by itself. Changes wait until you're off air, because changing a delay mid-stream causes a hiccup.">i</button></span>
    <span class="cg"><span class="chip plain" id="c_watch" hidden>Guest is watching</span><button type="button" class="info" id="c_watch_i" hidden data-tip="Guest is watching|Your guest has the stream preview open in their app. Turn it off under Settings if your upload is tight.">i</button></span>
    <span class="cg"><span class="chip plain" id="c_ping">Ping</span><button type="button" class="info" data-tip="Ping|Round-trip time between your PC and the guest's. Under 80 ms is great. Over 150 ms, raise SRT latency in Settings.">i</button></span>
    <span class="cg"><span class="chip" id="c_net">Guest upload</span><button type="button" class="info" data-tip="Guest upload health|How hard the guest's internet is struggling to send their video. 0 to 10% is fine. Above 30% means dropped frames; have the guest pick a lower quality in their app's Setup tab.">i</button></span>
  </div>
  <div class="notice" id="programWarn" hidden>Put <b>Multicram Live</b> on Program in OBS. It's the only scene you go live with.
    <button type="button" class="info" data-tip="Why one scene?|Multicram never switches OBS scenes. It flips layouts inside Multicram Live, so a switch can't flash an empty frame. If another scene is on Program, the auto switching happens off air.">i</button></div>
</section>

<div class="layout">
<div>
  <section class="panel">
    <h2>Guest video <button type="button" class="info" data-tip="Guest video|A live look at the feed the guest's app sends you, taken straight from your OBS. Pick how often it refreshes with the fps menu. Use Pop out for smooth full-frame-rate video.">i</button></h2>
    <div class="vidbar">
      <div class="seg" role="group" aria-label="Which part of the guest video">
        <button data-src="cam" aria-pressed="true">Cam</button><button data-src="game" aria-pressed="false">Gameplay</button><button data-src="raw" aria-pressed="false">Both halves</button>
      </div>
      <button type="button" class="info" data-tip="Cam, Gameplay, Both halves|Cam is the guest's facecam scene with their overlay. Gameplay is their game scene. Both halves is the raw feed exactly as it arrives, gameplay left and cam right, handy for checking their app picked the right scenes.">i</button>
      <select id="vfps" aria-label="Preview frame rate" style="width:auto">
        <option value="4">4 fps, lightest</option><option value="8" selected>8 fps, balanced</option>
        <option value="15">15 fps, smooth</option><option value="30">30 fps, heaviest</option>
      </select>
      <button type="button" class="info" data-tip="Preview frame rate|How often the preview refreshes. Each frame is a snapshot OBS has to render and compress, so higher rates cost more. 4 or 8 fps is safe on any PC. 15 fps is fine on most gaming PCs. 30 fps can cost OBS dropped frames on a busy PC, so watch OBS's stats while live. To keep things light, higher rates use a smaller picture. For true full-speed video, use Pop out instead.">i</button>
      <button class="btn" id="pause">Pause</button>
      <button type="button" class="info" data-tip="Pause preview|Stops refreshing the preview to save a little CPU. It also pauses by itself whenever this window is minimized or hidden.">i</button>
      <button class="btn primary" id="popout">Pop out</button>
      <button type="button" class="info" data-tip="Pop out|Opens this view in its own window at full frame rate, using OBS's projector. Drag it to another monitor and resize it however you like. Close it like any window.">i</button>
    </div>
    <div class="small dim" id="layers" style="margin-top:8px"></div>
    <div class="screen" id="screen"><img id="frame" alt="Guest video"><span class="badge" id="vbadge">Cam</span><div class="empty" id="vempty">Waiting for the guest's video. It shows up here once they click Connect.</div></div>
  </section>

  <section class="panel">
    <h2>Camera <button type="button" class="info" data-tip="Camera switcher|These are the four layout scenes inside Multicram Live. The red bar shows which one is on stream. A green ring means that person is talking right now. Click a key to lock that layout.">i</button></h2>
    <div class="keys">
      <button class="key" data-l="host"><span id="k_host">You</span><span class="tag">Locked</span><span class="info" role="button" tabindex="0" data-tip="You|Shows the scene 'Multicram Layout - Host'. Auto picks this when only you are talking. Put your own cam in that scene in OBS.">i</span></button>
      <button class="key" data-l="guest"><span id="k_guest">Guest</span><span class="tag">Locked</span><span class="info" role="button" tabindex="0" data-tip="Guest|Shows 'Multicram Layout - Guest' (the guest's cam and overlay). Auto picks this when only the guest is talking. Their app shows a red LIVE bar while it's up.">i</span></button>
      <button class="key" data-l="both"><span>Both</span><span class="tag">Locked</span><span class="info" role="button" tabindex="0" data-tip="Both|Shows 'Multicram Layout - Both'. Auto picks this when you both talk at once for longer than 'Both talking for' in Settings. Lay out your cam and the guest's side by side in it.">i</span></button>
      <button class="key" data-l="idle"><span>Gameplay</span><span class="tag">Locked</span><span class="info" role="button" tabindex="0" data-tip="Gameplay|Shows 'Multicram Layout - Gameplay'. Auto falls back to this after nobody has talked for a few seconds ('Gameplay after silence' in Settings).">i</span></button>
    </div>
    <div class="row" style="margin-top:8px;flex-wrap:nowrap">
      <button class="btn auto" id="auto" style="margin-top:0">Auto switching</button>
      <button type="button" class="info" data-tip="Auto switching|On (dark button): cameras follow whoever is talking. Clicking a layout key locks it and pauses auto. Click this to hand control back. Keyboard shortcuts while this window is focused: 1 You, 2 Guest, 3 Both, 4 Gameplay, A back to auto.">i</button>
    </div>
  </section>

  <section class="panel">
    <h2>Who's talking <button type="button" class="info" data-tip="Talk meters|Live mic levels. The thin line is the talk threshold: sound past it for a moment counts as talking and lights the bar green. Move the line with the talk threshold settings.">i</button></h2>
    <div class="who" id="w_host"><span class="name">You</span><div class="meter"><i></i><b></b></div><span class="state">quiet</span></div>
    <div class="who" id="w_guest"><span class="name">Guest</span><div class="meter"><i></i><b></b></div><span class="state">quiet</span></div>
    <div class="notice err" id="monoWarn" hidden></div>
    <div class="tunes">
      <div class="tune"><label for="t_host">Your talk threshold</label><input type="range" id="t_host" min="-60" max="-10" step="1"><output id="o_host"></output>
        <button type="button" class="info" data-tip="Your talk threshold|How loud you have to be to count as talking (the white line on your meter). Slide right if keyboard clicks or breathing switch the camera. Slide left if quiet talking gets missed. Tip: you can also click the meter to put the line right there. Saved instantly.">i</button></div>
      <div class="tune"><label for="t_guest">Guest talk threshold</label><input type="range" id="t_guest" min="-60" max="-10" step="1"><output id="o_guest"></output>
        <button type="button" class="info" data-tip="Guest talk threshold|The same, for the guest's mic. The change is sent to their app instantly. You can also click their meter to set it.">i</button></div>
      <div class="tune"><label for="t_hold">Time between switches</label><input type="range" id="t_hold" min="0" max="10000" step="250"><output id="o_hold"></output>
        <button type="button" class="info" data-tip="Time between switches|The shortest time a shot stays up before auto switching is allowed to cut again. Short (around 0.5 to 1 s) feels snappy and follows every word. Long (3 s or more) feels calm and ignores quick interjections. 1.5 s is a natural middle.">i</button></div>
      <div class="tune"><label for="t_both">Both talking for</label><input type="range" id="t_both" min="0" max="5000" step="100"><output id="o_both"></output>
        <button type="button" class="info" data-tip="Both talking for|How long you two have to talk over each other before it cuts to the Both layout. Higher stops quick laughs and 'yeah's from triggering it.">i</button></div>
      <div class="tune"><label for="t_idle">Gameplay after silence</label><input type="range" id="t_idle" min="1000" max="30000" step="500"><output id="o_idle"></output>
        <button type="button" class="info" data-tip="Gameplay after silence|How long it has to be quiet before it cuts to the Quiet / gameplay layout.">i</button></div>
    </div>
  </section>

  <section class="panel">
    <h2>Guest audio <button type="button" class="info" data-tip="Guest audio|With separate audio layers on, the guest's mic and game sound arrive as two sources in your OBS: Multicram Guest Feed (their video and mic) and Multicram Guest Game Audio. Add filters, change volume or assign tracks on each like any source. The sliders here adjust levels inside the guest's own OBS before anything is sent, and they work in both modes. You hear the guest through Discord, which these don't affect.">i</button></h2>
    <div id="layersBox" class="notice" style="margin:0 0 10px" hidden>
      <div id="layersText"></div>
      <div class="row" style="margin-top:8px" id="ffRow" hidden><button class="btn primary" id="getff">Download FFmpeg</button>
        <button type="button" class="info" data-tip="FFmpeg|A free, widely used video tool. Multicram uses it to split the guest's mic and game audio into separate OBS sources. It's a one-time download (100 to 150 MB) saved in a folder next to Multicram. Without it, turn off separate audio layers in Settings.">i</button>
        <span class="small dim" id="ffPct"></span></div>
    </div>
    <div class="vol"><span>Mic</span><input type="range" min="-40" max="10" step="0.5" id="gv_mic" aria-label="Guest mic volume"><output id="go_mic">-</output>
      <div class="row" style="flex-wrap:nowrap"><button class="btn" id="gm_mic">Mute</button><button type="button" class="info" data-tip="Guest mic|Volume of the guest's microphone on your stream, in dB. 0 is unchanged. Mute silences their voice on stream only.">i</button></div></div>
    <div class="vol"><span>Game</span><input type="range" min="-40" max="10" step="0.5" id="gv_game" aria-label="Guest game volume"><output id="go_game">-</output>
      <div class="row" style="flex-wrap:nowrap"><button class="btn" id="gm_game">Mute</button><button type="button" class="info" data-tip="Guest game audio|Volume of the game audio sources the guest picked in their app's Setup. Turn it down if their game drowns out your voices.">i</button></div></div>
  </section>
</div>

<div>
  <section class="panel">
    <h2>Show <button type="button" class="info" data-tip="Show|Start and end your stream from here, without switching to OBS. The clock shows how long you've been live, and your guest sees the same clock. Countdown & go live gives you both a few seconds of warning (it shows big on the guest's screen) and then starts the stream.">i</button></h2>
    <div class="show">
      <span class="clock" id="sh_clock">Offline</span>
      <button class="btn primary" id="sh_count">Countdown &amp; go live</button>
      <select id="sh_secs" style="width:auto" aria-label="Countdown length"><option value="5">5 s</option><option value="10">10 s</option><option value="15">15 s</option><option value="30">30 s</option></select>
      <button class="btn" id="sh_now">Go live now</button>
      <button class="btn" id="sh_cancel" hidden>Cancel countdown</button>
      <button class="btn" id="sh_end" hidden>End stream</button>
      <button type="button" class="info" data-tip="Buttons|Countdown & go live: shows a countdown to both of you, then starts streaming in OBS. Go live now: starts streaming right away. End stream: stops streaming in OBS (it asks first). Your OBS stream settings (YouTube key etc.) are used as normal.">i</button>
    </div>
  </section>

  <section class="panel">
    <h2>Chat <button type="button" class="info" data-tip="Chat|Us is a private chat between you and your guest; viewers never see it. Viewers shows your stream's YouTube and Twitch chat together, read-only. Reply in the real chat as usual.">i</button></h2>
    <div id="chatbox"></div>
  </section>

  <section class="panel">
    <h2>Recordings <button type="button" class="info" data-tip="ISO recordings|Separate copies for editing the VOD later. Without audio layers, the guest saves a full-quality MKV in their own OBS recording folder. With separate audio layers on, the guest's feed is recorded here on your PC instead, in Videos/Multicram with mic and game on separate tracks. It's at internet quality, the same as what you see live.">i</button></h2>
    <div class="row"><button class="btn primary" id="recstart">Start recordings</button><button class="btn" id="recstop">Stop recordings</button>
      <button type="button" class="info" data-tip="Start and stop by hand|Starts or stops the guest's recording (and yours, if 'Also record on my PC' is on). By default this already happens automatically when you start and stop streaming.">i</button></div>
    <div class="recstate"><span id="r_host">You: not recording</span><span id="r_guest">Guest: not recording</span></div>
  </section>

  <section class="panel">
    <h2>Layouts <button type="button" class="info" data-tip="Layouts|The four scenes Multicram Live switches between. Each one is its own scene in OBS (Multicram Layout - Host, - Guest, - Both, - Gameplay), so you can open and edit any of them there. Pick a style and click Apply to rebuild just that one. Choose Leave as is to keep your own arrangement. If you change a layout in OBS yourself, Multicram notices within about 10 seconds and switches it to Leave as is, so Fill all four never overwrites your edits. The thumbnails show each layout live.">i</button></h2>
    <div class="lrows" data-lrows="room"></div>
  </section>

  <section class="panel">
    <h2>Invite code <button type="button" class="info" data-tip="Invite code|The guest pastes this into their Multicram app once. It holds your address, ports and a secret key that encrypts their video. Only share it with them.">i</button></h2>
    <code class="invite" id="invite"></code>
    <div class="row" style="margin-top:8px"><button class="btn primary" id="copy">Copy code</button><button class="btn" id="newinv">Make a new code</button>
      <button type="button" class="info" data-tip="Make a new code|Use this if the code leaked. The old code stops working right away and the guest has to paste the new one.">i</button></div>
  </section>

  <section class="panel">
    <details id="settings"><summary>Settings</summary>
      <div class="fieldrow"><label class="f" for="s_public_host">Your public address</label><button type="button" class="info" data-tip="Public address|Your internet IP or a DDNS name (like yourname.ddns.net). It's detected automatically. Change it if you use DDNS or the detected one is wrong. Then send the guest a fresh copy of the invite.">i</button></div>
      <input type="text" id="s_public_host" autocomplete="off">
      <div class="grid2">
        <div><div class="fieldrow"><label class="f" for="s_latency_ms">SRT latency (ms)</label><button type="button" class="info" data-tip="SRT latency|Safety buffer for the guest's video crossing the internet. Higher is smoother but more delayed. 300 is a good start. Go up to 600 to 1000 on bad Wi-Fi.">i</button></div><input type="number" id="s_latency_ms" min="80" max="3000"></div>
        <div><div class="fieldrow"><label class="f" for="s_guest_av_delay_ms">Guest video delay (ms)</label><button type="button" class="info" data-tip="Guest video delay|The guest's talk signal arrives faster than their video. Multicram waits this long before cutting to them so the cut lands as their lips move. Start at SRT latency + 150.">i</button></div><input type="number" id="s_guest_av_delay_ms" min="0" max="3000"></div>
        <div><div class="fieldrow"><label class="f" for="s_hold_ms">Hold a shot for (ms)</label><button type="button" class="info" data-tip="Hold a shot|Shortest time a layout stays up before auto switching can cut again. Higher feels calmer, lower feels snappier. 1500 is natural.">i</button></div><input type="number" id="s_hold_ms" min="0" max="10000"></div>
        <div><div class="fieldrow"><label class="f" for="s_both_min_ms">Both talking for (ms)</label><button type="button" class="info" data-tip="Both talking for|How long you must talk over each other before it cuts to Both. Stops quick 'yeah's and laughs from triggering the split.">i</button></div><input type="number" id="s_both_min_ms" min="0" max="10000"></div>
        <div><div class="fieldrow"><label class="f" for="s_idle_ms">Gameplay after silence (ms)</label><button type="button" class="info" data-tip="Gameplay after silence|After this much silence from both of you, it cuts to the Gameplay layout. 5000 is 5 seconds.">i</button></div><input type="number" id="s_idle_ms" min="0" max="60000"></div>
        <div><div class="fieldrow"><label class="f" for="s_host_switch_delay_ms">Your cut delay (ms)</label><button type="button" class="info" data-tip="Your cut delay|Delay before cutting to you when you start talking. Leave at 0 unless you delayed your own cam below. Then match that number.">i</button></div><input type="number" id="s_host_switch_delay_ms" min="0" max="3000"></div>
        <div><div class="fieldrow"><label class="f" for="s_host_threshold_db">Your talk threshold (dB)</label><button type="button" class="info" data-tip="Your talk threshold|How loud your mic must be to count as talking. If keyboard clicks trigger it, go higher (toward 0, like -30). If it misses quiet talking, go lower (like -45).">i</button></div><input type="number" id="s_host_threshold_db" min="-80" max="0" step="1"></div>
        <div><div class="fieldrow"><label class="f" for="s_guest_threshold_db">Guest talk threshold (dB)</label><button type="button" class="info" data-tip="Guest talk threshold|Same as yours but for the guest's mic. The change is sent to their app instantly.">i</button></div><input type="number" id="s_guest_threshold_db" min="-80" max="0" step="1"></div>
      </div>
      <div class="row" style="flex-wrap:nowrap;margin-top:10px"><label class="check"><input type="checkbox" id="s_audio_layers">Separate guest audio layers (mic and game as their own OBS sources)</label><button type="button" class="info" data-tip="Separate guest audio layers|On: the guest's mic and game audio arrive as separate sources you can filter, mix and put on different tracks. Their full-quality recording then happens on your PC (Videos/Multicram, all tracks kept), because their OBS's recording output is busy sending the layers. Off: one mixed guest track, and they record full quality on their own PC. Changing this reconnects the guest automatically.">i</button></div>
      <div class="row" style="flex-wrap:nowrap"><label class="check"><input type="checkbox" id="s_share_preview">Let the guest see a preview of the stream</label><button type="button" class="info" data-tip="Stream preview for the guest|The guest's app can show a small picture of what's on your Program, up to 8 times a second, so they know when they're on. It only runs while they're watching it, and costs you about 2 to 3 Mbps of upload at 8 fps. Untick to turn it off.">i</button></div>
      <div class="fieldrow"><label class="f" for="s_host_mic">Your mic</label><button type="button" class="info" data-tip="Your mic|The OBS audio source Multicram listens to for when you're talking. Pick your microphone.">i</button></div>
      <select id="s_host_mic"></select>
      <div class="row" style="flex-wrap:nowrap"><label class="check"><input type="checkbox" id="s_iso_with_stream">Start and stop recordings with the stream</label><button type="button" class="info" data-tip="Recordings follow the stream|When you click Start Streaming in OBS, the guest's recording starts too. When you stop, it stops.">i</button></div>
      <div class="row" style="flex-wrap:nowrap"><label class="check"><input type="checkbox" id="s_record_host_too">Also record on my PC</label><button type="button" class="info" data-tip="Also record on my PC|Starts your own OBS recording alongside the guest's. It records what's on your Program (the finished show).">i</button></div>
      <div class="fieldrow"><label class="f">Guest tally lights up on</label><button type="button" class="info" data-tip="Tally|Which layouts count as the guest being on camera. Their app shows a red LIVE bar during those layouts so they know when they're seen.">i</button></div>
      <div class="row"><label class="check"><input type="checkbox" class="gl" value="guest">Guest</label><label class="check"><input type="checkbox" class="gl" value="both">Both</label><label class="check"><input type="checkbox" class="gl" value="idle">Gameplay</label><label class="check"><input type="checkbox" class="gl" value="host">You</label></div>
      <div class="row" style="margin-top:10px"><button class="btn primary" id="save">Save settings</button><button class="btn" id="setup">Repair OBS scenes</button>
        <button type="button" class="info" data-tip="Repair OBS scenes|Recreates any Multicram scenes or sources you deleted and re-applies the settings that prevent blank frames. Your own layouts stay as they are.">i</button></div>

      <div class="row" style="flex-wrap:nowrap;margin-top:14px"><label class="check"><input type="checkbox" id="s_auto_delay">Line up automatically from the guest's ping (recommended)</label><button type="button" class="info" data-tip="Automatic sync|Multicram measures the ping to your guest and works out how late their picture reaches you: SRT latency + half the ping + about 120 ms for encoding and buffering. It then delays your Multicram Host scene, your mic and your game audio by the same amount (max 500 ms, an OBS limit), and times the camera cuts to match. It never changes a delay while you're live; it waits until the stream ends.">i</button></div>
      <div class="small" id="syncLine" style="margin:2px 0 6px"></div>
      <button class="btn" id="useSync" hidden>Use the suggested delay now</button>
      <h2 style="margin-top:18px">Line up your side <button type="button" class="info" data-tip="Line up your side|Manual version of automatic sync above. The guest's video reaches you a bit late. Delaying your own cam and mic by the same amount keeps your conversation in sync on stream, so their answers don't look slow. Video gets a Render Delay filter (max 500 ms) and audio gets a sync offset.">i</button></h2>
      <div class="fieldrow"><label class="f" for="s_host_delay_ms">Delay my sources by (ms)</label><button type="button" class="info" data-tip="How much?|Start at SRT latency + 150 (450 with the defaults). Clap on camera together and nudge it until both claps land at the same time on stream.">i</button></div>
      <input type="number" id="s_host_delay_ms" min="0" max="500">
      <div class="fieldrow"><label class="f" for="s_delay_sources">Sources to delay</label><button type="button" class="info" data-tip="Sources to delay|Pick your cam and mic (Ctrl+click to choose several). Usually leave your gameplay out so it stays in time with what you're doing.">i</button></div>
      <select id="s_delay_sources" multiple size="5"></select>
      <div class="row" style="margin-top:8px"><button class="btn primary" id="applydelay">Apply delay</button><button class="btn" id="refin">Refresh source list</button></div>
      <h2 style="margin-top:18px">Hosting <button type="button" class="info" data-tip="Turn off hosting|Closes the guest connection and stops Multicram from controlling this PC's OBS. Your Multicram scenes stay in OBS for next time. Use this if this PC is going to be a guest instead.">i</button></h2>
      <button class="btn" id="disableHosting">Turn off hosting</button>
    </details>
  </section>

  <section class="panel" id="activity">
    <h2>Activity <button type="button" class="info" data-tip="Activity|What Multicram has done recently, newest first. Handy when something doesn't look right.">i</button></h2>
    <div class="log" id="log"></div>
  </section>
</div>
</div>
</div>
"""

PAGE_JS = r"""
let ws,S=null;
const $=id=>document.getElementById(id);
const send=o=>ws&&ws.readyState===1&&ws.send(JSON.stringify(o));
const pct=db=>Math.max(0,Math.min(100,(db+60)/60*100));
function chip(id,text,cls){const c=$(id);if(c.textContent!==text)c.textContent=text;c.className='chip '+(cls||'')}
function connect(){
  ws=new WebSocket(`ws://${location.host}${BASE}/ws`);
  ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.type==='guide_items'){HG.items[m.role]=m;if(S)render();return}
    if(ChatUI.handle(m))return;S=m;render()};
  ws.onclose=()=>{chip('c_obs','Multicram Host isn’t running','bad');setTimeout(connect,1500)};
}
function meter(id,db,th,talk,name){const w=$(id);w.classList.toggle('talking',talk);
  w.querySelector('i').style.width=pct(db)+'%';w.querySelector('b').style.left=pct(th)+'%';
  w.querySelector('.state').textContent=talk?'talking':'quiet';if(name)w.querySelector('.name').textContent=name}
function render(){
  const s=S,gs=s.guest_stats||{},st=s.settings;
  if(s.theme&&s.theme!==Theme.pref)Theme.apply(s.theme);
  renderGuide(s);renderLayouts(s);renderShow(s);
  {const sy=s.sync||{},st2=s.settings;const L=$('syncLine');
   L.textContent=!s.guest?'Connect a guest to measure their ping.':(sy.suggested?`Ping ${sy.rtt} ms, so the guest's picture is about ${sy.suggested} ms behind. `+
     (sy.capped?'That\u2019s more than OBS\u2019s 500 ms Render Delay limit, so your side is delayed 500 ms. Lower SRT latency to close the gap. ':'')+
     (st2.auto_delay?(sy.pending?'Your side will be lined up when the stream ends.':`Your side is delayed ${st2.host_delay_ms} ms.`):'Automatic sync is off.'):'Measuring ping\u2026');
   L.className='small '+(sy.capped?'badline':'dim');
   $('useSync').hidden=!(s.guest&&sy.suggested&&(!st2.auto_delay||sy.pending))}
  $('hostMain').hidden=!s.enabled||htab!=='room';$('roomOff').hidden=s.enabled||htab!=='room';$('hostGuide').hidden=htab!=='guide';
  if(!s.enabled)return;
  if(s.preview_fps&&s.preview_fps!==vfps&&document.activeElement!==$('vfps')){vfps=s.preview_fps;$('vfps').value=String(vfps)}
  chip('c_obs',s.obs==='connected'?'OBS':'OBS: '+s.obs,s.obs==='connected'?'ok':'bad');
  chip('c_guest',s.guest?(s.guest_name||'Guest')+' connected':'Guest offline',s.guest?'ok':'wait');
  const feedOk=s.feed==='playing';chip('c_feed',feedOk?'Guest video':'Guest video: '+(s.guest?'waiting':'off'),feedOk?'ok':(s.guest?'wait':''));
  $('c_watch').hidden=$('c_watch_i').hidden=!s.guest_watching;
  const sy=s.sync||{};$('c_sync').hidden=$('c_sync_i').hidden=!(s.guest&&sy.suggested);
  if(sy.suggested){const cur=st.host_delay_ms;$('c_sync').textContent=st.auto_delay?(sy.pending?`Sync ${sy.suggested} ms after the stream`:`Sync ${cur} ms (auto)`):`Suggested sync ${sy.suggested} ms`;
    $('c_sync').className='chip '+(st.auto_delay&&!sy.pending?'ok':'wait')}
  chip('c_ping',s.guest&&s.rtt!=null?s.rtt+' ms ping':'Ping: -','plain');
  const cg=gs.congestion;chip('c_net',s.guest&&cg!=null?'Guest upload '+Math.round(cg*100)+'%':'Guest upload: -',
    !s.guest||cg==null?'':(cg>0.3?'bad':(cg>0.1?'wait':'ok')));
  $('programWarn').hidden=s.program_ok||s.obs!=='connected';
  $('lamp').className='lamp'+(s.guest_live||s.layout?(s.streaming?' live':' ready'):'');
  document.querySelectorAll('[data-l]').forEach(b=>{const l=b.dataset.l;
    b.classList.toggle('on',s.layout===l);b.classList.toggle('locked',s.forced===l);
    b.classList.toggle('talk',(l==='host'&&s.host_talk&&!s.guest_talk)||(l==='guest'&&s.guest_talk&&!s.host_talk)||(l==='both'&&s.host_talk&&s.guest_talk));
    b.disabled=!s.layouts_available.includes(l)});
  $('k_guest').textContent=s.guest_name||'Guest';
  const L=(s.guest_layers||[]).join('+');
  $('layers').textContent=!L?'':(L==='game+cam'?'The guest is sending gameplay and facecam.':
    (L==='game'?'The guest is sending gameplay only, no facecam. Guest Cam shows their gameplay too, so no layout goes blank.':
    'The guest is sending facecam only, no gameplay. Guest Gameplay shows their cam too, so no layout goes blank.'));
  $('auto').classList.toggle('toggled',s.auto&&!s.forced);
  $('auto').textContent=s.forced?'Locked: click for auto switching':(s.auto?'Auto switching is on':'Auto switching is off');
  fillTune(st);
  meter('w_host',s.host_db,st.host_threshold_db,s.host_talk);
  const mw=[];if(s.host_mic_side==='one_sided')mw.push('Your mic only plays on one side. In OBS: Audio Mixer, \u22ee next to your mic, Advanced Audio Properties, tick Mono.');
  if(s.guest&&s.guest_mic_side==='one_sided')mw.push(s.audio_layers?'The guest\u2019s mic is one-sided, but Multicram turns it to mono for you here.':'The guest\u2019s mic only plays on one side. Their Multicram app shows them how to fix it.');
  $('monoWarn').hidden=!mw.length;$('monoWarn').textContent=mw.join(' ');$('monoWarn').className='notice '+(s.host_mic_side==='one_sided'||(!s.audio_layers&&s.guest_mic_side==='one_sided')?'err':'good');
  meter('w_guest',s.guest_db,st.guest_threshold_db,s.guest_talk,s.guest_name||'Guest');
  for(const w of ['mic','game']){const r=$('gv_'+w);
    if(document.activeElement!==r&&gs[w+'_db']!=null)r.value=gs[w+'_db'];
    $('go_'+w).textContent=gs[w+'_db']!=null?(+r.value).toFixed(1):'-';
    const m=$('gm_'+w);m.classList.toggle('toggled',!!gs[w+'_muted']);m.textContent=gs[w+'_muted']?'Muted':'Mute';
    r.disabled=m.disabled=!s.guest}
  $('r_host').textContent='You: '+(s.recording?'recording':'not recording');$('r_host').className=s.recording?'on':'';
  if(s.audio_layers){$('r_guest').textContent='Guest: '+(s.guest_rec_here?'recording on this PC':'not recording');$('r_guest').className=s.guest_rec_here?'on':'';
    $('r_guest').title=s.guest_rec_path||''}
  else{$('r_guest').textContent='Guest: '+(gs.recording?'recording':'not recording');$('r_guest').className=gs.recording?'on':''}
  $('layersBox').hidden=!s.audio_layers;
  if(s.audio_layers){const sp=s.splitter;
    $('layersText').textContent=sp==='missing'?'Separate audio layers need FFmpeg on this PC.':
      sp==='downloading'?'Downloading FFmpeg\u2026':
      sp==='receiving'?'Separate layers are coming in. In OBS, Multicram Guest Feed is the guest\u2019s video and mic, and Multicram Guest Game Audio is their game sound.':
      sp==='error'?'The audio-layer splitter hit a problem. Check Activity below.':
      'Separate audio layers are ready and waiting for the guest.';
    $('layersBox').className='notice '+(sp==='receiving'?'good':(sp==='missing'||sp==='error'?'err':''));
    $('ffRow').hidden=!(sp==='missing'||sp==='error'||sp==='downloading');
    $('getff').disabled=sp==='downloading';$('ffPct').textContent=sp==='downloading'?s.ffmpeg_pct+'%':''}
  if($('invite').textContent!==s.invite)$('invite').textContent=s.invite;
  const log=(s.messages||[]).slice().reverse().map(m=>`<div>${esc(m)}</div>`).join('');
  if($('log').dataset.v!==log){$('log').dataset.v=log;$('log').innerHTML=log||'<div>Nothing yet.</div>'}
  if(!$('settings').open)fillSettings();
}
/* ---------- live tuning (saved instantly) ---------- */
const secs=v=>+(v/1000).toFixed(2)+' s';
const TUNE={t_host:['host_threshold_db',v=>v+' dB'],t_guest:['guest_threshold_db',v=>v+' dB'],
  t_hold:['hold_ms',secs],t_both:['both_min_ms',secs],t_idle:['idle_ms',secs]};
const tuneT={};
function tuneSend(id,val){const k=TUNE[id][0];clearTimeout(tuneT[id]);tuneT[id]=setTimeout(()=>send({cmd:'settings',settings:{[k]:+val}}),120)}
for(const id in TUNE){$(id).oninput=e=>{$('o'+id.slice(1)).textContent=TUNE[id][1](+e.target.value);tuneSend(id,e.target.value)}}
function fillTune(st){for(const id in TUNE){const el=$(id),v=st[TUNE[id][0]];
  if(document.activeElement!==el&&v!=null){el.value=v;$('o'+id.slice(1)).textContent=TUNE[id][1](+v)}}}
function meterClick(row,id){const m=$(row).querySelector('.meter');m.classList.add('settable');m.title='Click to set the talk threshold here';
  m.onclick=e=>{const r=m.getBoundingClientRect();const db=Math.round(Math.max(-60,Math.min(-10,(e.clientX-r.left)/r.width*60-60)));
    $(id).value=db;$('o'+id.slice(1)).textContent=db+' dB';send({cmd:'settings',settings:{[TUNE[id][0]]:db}})}}
meterClick('w_host','t_host');meterClick('w_guest','t_guest');
function fillSettings(){
  const st=S.settings;
  for(const k in st){const el=$('s_'+k);if(!el||el.tagName==='SELECT')continue;
    if(el.type==='checkbox')el.checked=!!st[k];else el.value=st[k]}
  const names=(S.inputs||[]).map(i=>i.name);const sig=names.join('|');
  for(const id of ['s_host_mic','s_delay_sources']){const el=$(id);
    if(el.dataset.sig!==sig){el.dataset.sig=sig;el.innerHTML=names.map(n=>`<option>${esc(n)}</option>`).join('')}}
  $('s_host_mic').value=st.host_mic;
  [...$('s_delay_sources').options].forEach(o=>o.selected=st.delay_sources.includes(o.value));
  document.querySelectorAll('.gl').forEach(c=>c.checked=st.guest_live_layouts.includes(c.value));
}
function collect(){
  const st={};
  for(const k of ['latency_ms','guest_av_delay_ms','hold_ms','both_min_ms','idle_ms','host_switch_delay_ms','host_threshold_db','guest_threshold_db','host_delay_ms'])st[k]=+$('s_'+k).value;
  st.public_host=$('s_public_host').value.trim();st.host_mic=$('s_host_mic').value;
  st.iso_with_stream=$('s_iso_with_stream').checked;st.audio_layers=$('s_audio_layers').checked;st.auto_delay=$('s_auto_delay').checked;st.share_preview=$('s_share_preview').checked;st.record_host_too=$('s_record_host_too').checked;
  st.guest_live_layouts=[...document.querySelectorAll('.gl')].filter(c=>c.checked).map(c=>c.value);
  st.delay_sources=[...$('s_delay_sources').selectedOptions].map(o=>o.value);
  return st}
function flash(btn,text){const t=btn.textContent;btn.textContent=text;setTimeout(()=>btn.textContent=t,1300)}
$('themeSwitch').outerHTML=THEME_SWITCH;
Theme.init(p=>send({cmd:'theme',value:p}));Tips.init();
document.querySelectorAll('[data-l]').forEach(b=>b.onclick=e=>{if(e.target.closest('.info'))return;send({cmd:'force',layout:b.dataset.l})});
$('auto').onclick=()=>send({cmd:'auto',on:true});
$('copy').onclick=()=>{const t=$('invite').textContent;
  (navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).catch(()=>{const r=document.createRange();r.selectNode($('invite'));getSelection().removeAllRanges();getSelection().addRange(r);document.execCommand('copy')});
  send({cmd:'guide_flag',key:'invite_copied',value:true});flash($('copy'),'Copied')};
$('newinv').onclick=()=>{if(confirm('Make a new invite code? The old one stops working and the guest has to paste the new one.'))send({cmd:'new_invite'})};
$('recstart').onclick=()=>send({cmd:'record',action:'start'});
$('recstop').onclick=()=>send({cmd:'record',action:'stop'});
for(const w of ['mic','game']){let t;$('gv_'+w).oninput=e=>{$('go_'+w).textContent=(+e.target.value).toFixed(1);clearTimeout(t);t=setTimeout(()=>send({cmd:'guest_volume',which:w,db:+e.target.value}),80)};
  $('gm_'+w).onclick=()=>send({cmd:'guest_mute',which:w,muted:!((S&&S.guest_stats||{})[w+'_muted'])})}
$('save').onclick=()=>{send({cmd:'settings',settings:collect()});flash($('save'),'Saved')};
$('setup').onclick=()=>{send({cmd:'setup'});flash($('setup'),'Repairing…')};
$('applydelay').onclick=()=>{send({cmd:'settings',settings:collect()});send({cmd:'apply_delay'});flash($('applydelay'),'Applied')};
$('refin').onclick=()=>send({cmd:'refresh_inputs'});
$('useSync').onclick=()=>{if(!S.streaming||confirm('You\u2019re live. Changing the delay now causes a short hiccup on stream. Do it anyway?')){send({cmd:'apply_suggested_delay'});flash($('useSync'),'Applied')}};
$('getff').onclick=()=>send({cmd:'get_ffmpeg'});
$('enableHosting').onclick=()=>{send({cmd:'enable_hosting'});flash($('enableHosting'),'Starting\u2026')};
$('disableHosting').onclick=()=>{if(confirm('Turn off hosting? Your guest gets disconnected.'))send({cmd:'disable_hosting'})};
document.querySelectorAll('.key .info').forEach(i=>i.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopPropagation();i.click()}}));
let vsrc='cam',vpaused=false,lastUrl=null,vfps=8;
const FPS_MAXW={4:1280,8:1280,15:960,30:640};
$('vfps').onchange=e=>{vfps=+e.target.value;send({cmd:'preview_fps',value:vfps})};
document.querySelectorAll('[data-src]').forEach(b=>b.onclick=()=>{vsrc=b.dataset.src;
  document.querySelectorAll('[data-src]').forEach(x=>x.setAttribute('aria-pressed',x===b));$('vbadge').dataset.name=b.textContent});
$('vbadge').dataset.name='Cam';
$('pause').onclick=()=>{vpaused=!vpaused;$('pause').textContent=vpaused?'Resume':'Pause';$('pause').classList.toggle('toggled',vpaused)};
$('popout').onclick=()=>{send({cmd:'popout',src:vsrc});flash($('popout'),'Opened in OBS')};
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function previewLoop(){
  for(;;){
    const live=S&&S.enabled&&S.guest&&S.feed==='playing';
    if(vpaused||document.hidden||!live){
      if(!live)$('screen').classList.remove('has-frame');
      $('vempty').textContent=!S||!S.guest?'Waiting for the guest\u2019s video. It shows up here once they click Connect.':
        (S.feed!=='playing'?'The guest is connected but no video is arriving yet. If this lasts, check that UDP port 9000 is forwarded to this PC.':'Preview paused.');
      if(vpaused&&live)$('screen').classList.remove('has-frame');
      await wait(400);continue}
    const w=Math.min(FPS_MAXW[vfps]||960,Math.round($('screen').clientWidth*(devicePixelRatio||1)/16)*16||640);
    const t0=performance.now();
    try{const r=await fetch(`${BASE}/preview?src=${vsrc}&w=${w}`,{cache:'no-store'});
      if(r.ok){const u=URL.createObjectURL(await r.blob());$('frame').src=u;if(lastUrl)URL.revokeObjectURL(lastUrl);lastUrl=u;$('screen').classList.add('has-frame')}
    }catch(e){}
    const b=$('vbadge');const onAir=S.guest_live&&vsrc!=='game';
    b.textContent=onAir?(S.streaming?'On air: ':'On program: ')+b.dataset.name:b.dataset.name;b.classList.toggle('live',onAir&&S.streaming);
    await wait(Math.max(0,1000/vfps-(performance.now()-t0)));
  }
}
previewLoop();

/* ---------- host setup guide ---------- */
let htab=null;
function showHtab(t){htab=t;document.querySelectorAll('[data-htab]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.htab===t));if(S)render()}
const NEEDS_PICK={game_window:1,window:1,display:1,cam:1,mic:1,app_audio:1,desktop_audio:1};
const MODE_NOTE={game:'Captures whatever full-screen game you’re playing. Nothing to pick.',
  game_window:'Pick your game. It has to be running to show up. Click the mode again to refresh the list.',
  window:'Pick the window to show. Click the mode again to refresh the list.',display:'Pick which screen to show.',
  cam:'Pick your webcam. It sits in the bottom-right corner of Multicram Host.',
  none_game:'Fine. Put your own gameplay into the Multicram Layout scenes in OBS.',none_cam:'No facecam.',
  app_audio:'Pick your game. It has to be running to show up.',desktop_audio:'Heads up: this includes Discord, so your guest\u2019s voice may play twice on stream.',
  none_audio:'OK. Make sure your game sound is in Multicram Live or one of the layouts in OBS.'};
const MONO_MSG={one_sided:'Your mic only plays on one side (left or right). In OBS: Audio Mixer, the \u22ee menu next to your mic, Advanced Audio Properties, then tick Mono. This line goes green once it\u2019s fixed.',
  ok:'Mono check: your mic plays on both sides.',unknown:'Mono check: say something to test it.'};
const HG={items:{},loaded:{}};
function hmode(role){return role==='mic'?'mic':((S.guide||{})['src_'+role+'_mode']||(role==='cam'?'none':''))}
function monoLine(id,state){const e=$(id);if(!e)return;e.textContent=MONO_MSG[state]||'';e.className='small '+(state==='one_sided'?'badline':(state==='ok'?'okline':'dim'))}
function hask(role,mode,value){HG.loaded[role]=true;send({cmd:'guide_source',role,mode,value})}
function hpick(role){const sel=document.querySelector(`#hostGuide select.pick[data-role=${role}]`);const mode=hmode(role),it=HG.items[role];
  if(role!=='mic')sel.hidden=!NEEDS_PICK[mode];
  if(!it||it.mode!==mode)return;
  const sig=mode+'|'+it.items.map(i=>i.name+'='+i.value).join('|');
  if(sel.dataset.sig!==sig){sel.dataset.sig=sig;sel.innerHTML=`<option value="">${it.items.length?'Pick one…':'Nothing found. Is it open or plugged in?'}</option>`+
    it.items.map((i,k)=>`<option value="${k}">${esc(i.name)}</option>`).join('')}
  const k=it.items.findIndex(i=>i.value!==null&&i.value!==''&&i.value===it.value);if(document.activeElement!==sel)sel.value=k>=0?String(k):''}
function setStatus(id,text,cls){const e=$(id);e.textContent=text;e.className=cls||''}
function renderGuide(s){
  const g=s.guide||{},st=s.settings;
  if(htab===null)showHtab(g.guide_done&&s.enabled?'room':'guide');
  const obsOk=s.enabled?s.obs==='connected':s.obs_seen;
  setStatus('hg_obs',obsOk?'OBS is open':(/turned off/.test(s.obs)?'OBS’s connection is turned off':'Waiting for OBS'),
    obsOk?'okline':(/turned off/.test(s.obs)?'badline':'wait'));$('hg_fix').hidden=obsOk||!/turned off/.test(s.obs);
  $('enableHosting').hidden=s.enabled;setStatus('hg_start',s.enabled?'Hosting is on':'','small okline');
  // mic
  const aud=(s.inputs||[]).filter(i=>/wasapi_input|wasapi_output|wasapi_process|coreaudio|pulse|dshow/.test(i.kind||''));
  const ms=$('hg_mic'),sig=aud.map(i=>i.name).join('|');
  if(ms.dataset.sig!==sig){ms.dataset.sig=sig;ms.innerHTML='<option value="">Pick your mic…</option>'+aud.map(i=>`<option>${esc(i.name)}</option>`).join('')}
  if(document.activeElement!==ms)ms.value=st.host_mic||'';ms.disabled=!s.enabled;$('hg_addmic').disabled=!s.enabled;
  hpick('mic');document.querySelector('#hostGuide select.pick[data-role=mic]').hidden=!HG.items.mic;
  const w=$('hg_meter');w.classList.toggle('talking',s.host_talk);w.querySelector('i').style.width=pct(s.host_db)+'%';
  w.querySelector('b').style.left=pct(st.host_threshold_db)+'%';w.querySelector('.state').textContent=s.host_talk?'talking':'quiet';
  // gameplay + cam
  monoLine('hg_mono',s.host_mic_side);
  $('hg_refresh_apps').hidden=hmode('audio')!=='app_audio';
  for(const role of ['game','cam','audio']){const mode=hmode(role);
    document.querySelectorAll(`#hostGuide .modes[data-role=${role}] button`).forEach(b=>{b.setAttribute('aria-pressed',b.dataset.mode===mode);b.disabled=!s.enabled});
    const n=document.querySelector(`#hostGuide .note[data-role=${role}]`),it=HG.items[role];
    if(it&&it.error){n.textContent=it.error;n.className='small badline note'}else{n.className='small dim note';n.textContent=mode?(MODE_NOTE[mode==='none'?'none_'+role:mode]||''):''}
    if(s.enabled&&s.obs==='connected'&&NEEDS_PICK[mode]&&!HG.loaded[role])hask(role,mode);
    hpick(role)}
  $('hg_build').disabled=!s.enabled;$('hg_own').disabled=!s.enabled;
  $('hg_layouts').textContent=g.layouts_built?'Layouts are set. Fine-tune them in OBS any time (scenes starting with Multicram Layout).':'';
  // ports
  $('hg_p1').textContent=`UDP ${st.srt_port}  (video)`;$('hg_p2').textContent=`TCP ${st.control_port}  (control)`;
  $('hg_ip').textContent='Your public address: '+(st.public_host||'detecting…');
  if(document.activeElement!==$('hg_ports'))$('hg_ports').checked=!!g.ports_ok;
  // audio
  document.querySelectorAll('[data-amode]').forEach(b=>b.setAttribute('aria-pressed',(b.dataset.amode==='1')===!!s.audio_layers));
  const sp=s.splitter,needFF=s.audio_layers&&(sp==='missing'||sp==='error');
  $('hg_ff').hidden=!(needFF||sp==='downloading');$('hg_ff').disabled=sp==='downloading';
  setStatus('hg_ffs',!s.audio_layers?'One mixed track. Nothing extra needed.':sp==='downloading'?`Downloading FFmpeg ${s.ffmpeg_pct}%`:
    needFF?(s.enabled?'Needs FFmpeg, a free one-time download.':'Start hosting first.'):'FFmpeg is ready.',
    'small '+(needFF?'':(sp==='downloading'?'wait':'okline')));
  // invite + program
  $('hg_code').textContent=s.invite;$('hg_prog').disabled=!s.enabled||s.obs!=='connected';
  setStatus('hg_progs',s.program_ok?'Multicram Live is on Program':'', 'small okline');$('hg_prog').hidden=!!s.program_ok;
  // step states
  const done={obs:obsOk,start:s.enabled,mic:!!st.host_mic,game:!!g.src_game_mode&&(!NEEDS_PICK[g.src_game_mode]||(HG.items.game&&HG.items.game.value)),
    cam:hmode('cam')!=='cam'||(HG.items.cam&&HG.items.cam.value),layouts:!!g.layouts_built,ports:!!g.ports_ok,
    audio2:!!g.src_audio_mode&&(!NEEDS_PICK[g.src_audio_mode]||(HG.items.audio&&HG.items.audio.value)),
    audio:!s.audio_layers||!(needFF||sp==='downloading'),invite:!!g.invite_copied,program:!!s.program_ok,done:false};
  let now=null;
  for(const k of ['obs','start','mic','game','audio2','cam','layouts','ports','audio','invite','program','done']){const li=$('h_'+k);
    const d=!!done[k];li.classList.toggle('done',d);const isNow=!d&&now===null;if(isNow)now=k;
    li.classList.toggle('now',isNow);li.classList.toggle('later',!d&&!isNow)}
  $('hg_finish').disabled=!s.enabled;$('hg_wait').textContent=now==='done'?'You’re all set.':'You can open it now and finish the rest later.';
}
document.querySelectorAll('[data-htab]').forEach(b=>b.onclick=()=>showHtab(b.dataset.htab));
document.querySelectorAll('#hostGuide .modes').forEach(g=>g.querySelectorAll('button').forEach(b=>b.onclick=()=>{
  const role=g.dataset.role;HG.items[role]=null;hask(role,b.dataset.mode)}));
document.querySelectorAll('#hostGuide select.pick').forEach(sel=>sel.onchange=()=>{const role=sel.dataset.role,it=HG.items[role];
  if(!it||sel.value==='')return;hask(role,hmode(role),it.items[+sel.value].value)});
$('hg_mic').onchange=e=>{if(e.target.value)send({cmd:'settings',settings:{host_mic:e.target.value}})};
$('hg_addmic').onclick=()=>hask('mic','mic');
$('hg_refresh_apps').onclick=()=>hask('audio','app_audio');
$('hg_fix').onclick=()=>send({cmd:'fix_obs'});
$('hg_build').onclick=()=>{if(confirm('Fill all four Multicram Layout scenes with the styles picked above? Layouts set to "Leave as is" are not touched.')){send({cmd:'build_layouts'});flash($('hg_build'),'Filling…')}};

/* ---------- per-layout styles ---------- */
/* ---------- show controls + chat ---------- */
ChatUI.init($('chatbox'),{me:'host',usLabel:'Us',otherName:'your guest',emptyUs:'Messages between you and your guest show up here. Viewers never see them.',
  usTip:'Us is private between you and your guest. Viewers shows your YouTube and Twitch chat (read-only). Your guest sees both too.',
  setupHint:'add it below',send:t=>send({cmd:'chat',text:t})});
document.querySelector('#chatbox [data-vextra]').innerHTML=`<div class="srcs">
  <div><div class="fieldrow"><label class="f" for="cs_yt">YouTube channel ID</label>${info('YouTube channel ID','Your channel ID (starts with UC, from youtube.com/account_advanced), your @handle, or your channel link. Multicram finds your live stream by itself whenever you go live, and follows its chat. You can also paste one stream\u2019s link instead.')}</div>
    <input type="text" id="cs_yt" placeholder="UC... or @yourhandle" autocomplete="off" spellcheck="false"></div>
  <div><div class="fieldrow"><label class="f" for="cs_tw">Twitch channel</label>${info('Twitch channel','Your Twitch username, if you also stream there. Leave it empty if you don\u2019t.')}</div>
    <input type="text" id="cs_tw" placeholder="optional" autocomplete="off" spellcheck="false"></div>
  <button class="btn primary" id="cs_save">Save</button></div>`;
$('cs_save').onclick=()=>{send({cmd:'settings',settings:{chat_youtube:$('cs_yt').value.trim(),chat_twitch:$('cs_tw').value.trim()}});flash($('cs_save'),'Saved')};
$('sh_count').onclick=()=>send({cmd:'countdown',secs:+$('sh_secs').value,go_live:true});
$('sh_now').onclick=()=>{if(confirm('Start streaming now?'))send({cmd:'stream',action:'start'})};
$('sh_end').onclick=()=>{if(confirm('End the stream? This stops streaming in OBS.'))send({cmd:'stream',action:'stop'})};
$('sh_cancel').onclick=()=>send({cmd:'countdown',cancel:true});
function renderShow(s){const c=$('sh_clock');
  if(s.countdown){c.textContent='Live in '+s.countdown;c.className='clock count'}
  else if(s.streaming){c.textContent='LIVE '+fmtTime(s.uptime||0);c.className='clock live'}
  else{c.textContent='Offline';c.className='clock'}
  const busy=!!s.countdown;$('sh_count').hidden=s.streaming||busy;$('sh_secs').hidden=s.streaming||busy;$('sh_now').hidden=s.streaming||busy;
  $('sh_cancel').hidden=!busy;$('sh_end').hidden=!s.streaming;
  if(document.activeElement!==$('sh_secs')&&!$('sh_secs').dataset.touched)$('sh_secs').value=String(s.settings.countdown_secs||10);
  ChatUI.status(s.chat_status);
  const st=s.settings;if(document.activeElement!==$('cs_yt')&&!$('cs_yt').dataset.dirty)$('cs_yt').value=st.chat_youtube||'';
  if(document.activeElement!==$('cs_tw')&&!$('cs_tw').dataset.dirty)$('cs_tw').value=st.chat_twitch||''}
$('sh_secs').onchange=e=>{e.target.dataset.touched=1;send({cmd:'settings',settings:{countdown_secs:+e.target.value}})};
/* keyboard shortcuts (when this window is focused and you're not typing) */
document.addEventListener('keydown',e=>{if(e.ctrlKey||e.altKey||e.metaKey||/INPUT|SELECT|TEXTAREA/.test((document.activeElement||{}).tagName||''))return;
  const map={'1':'host','2':'guest','3':'both','4':'idle'};
  if(map[e.key]){send({cmd:'force',layout:map[e.key]});e.preventDefault()}
  else if(e.key==='a'||e.key==='A'){send({cmd:'auto',on:true});e.preventDefault()}});
const LNAMES={host:['You','Shown when only you are talking.'],guest:['Guest','Shown when only the guest is talking.'],
  both:['Both talking','Shown when you talk over each other.'],idle:['Quiet / gameplay','Shown after a few seconds of silence.']};
function renderLayouts(s){
  document.querySelectorAll('[data-lrows]').forEach(box=>{
    const sig=(s.styles||[]).map(x=>x[0]).join('|');
    if(box.dataset.sig!==sig){box.dataset.sig=sig;
      box.innerHTML=['host','guest','both','idle'].map(k=>`<div class="lrow" data-key="${k}"><img class="thumb" alt="">
        <div><div class="lname">${LNAMES[k][0]}${info(LNAMES[k][0],LNAMES[k][1]+' It’s the OBS scene “'+esc((s.layout_scenes||{})[k]||'')+'”, so you can also edit it there directly.')}</div>
        <select class="lstyle" aria-label="Style for ${LNAMES[k][0]}">${s.styles.map(x=>`<option value="${x[0]}">${esc(x[1])}</option>`).join('')}</select></div>
        <button class="btn lapply">Apply</button></div>`).join('');
      box.querySelectorAll('.lrow').forEach(r=>{const k=r.dataset.key;
        r.querySelector('.lstyle').onchange=e=>send({cmd:'layout_style',key:k,style:e.target.value,apply:false});
        r.querySelector('.lapply').onclick=()=>{const st=r.querySelector('.lstyle').value;
          if(confirm('Rebuild this layout? Whatever is in that scene now gets replaced.')){send({cmd:'layout_style',key:k,style:st,apply:true});flash(r.querySelector('.lapply'),'Applied')}}})}
    box.querySelectorAll('.lrow').forEach(r=>{const sel=r.querySelector('.lstyle'),k=r.dataset.key;
      if(document.activeElement!==sel)sel.value=(s.layout_styles||{})[k]||'custom';
      r.querySelector('.lapply').disabled=!s.enabled||sel.value==='custom'})})
}
async function thumbLoop(){
  for(;;){
    await wait(1500);
    if(!S||!S.enabled||document.hidden)continue;
    for(const box of document.querySelectorAll('[data-lrows]')){
      if(!box.offsetParent)continue;
      for(const r of box.querySelectorAll('.lrow')){
        try{const res=await fetch(`${BASE}/preview?src=layout:${r.dataset.key}&w=224`,{cache:'no-store'});
          if(res.ok){const u=URL.createObjectURL(await res.blob());const im=r.querySelector('.thumb');const old=im.src;im.src=u;if(old.startsWith('blob:'))URL.revokeObjectURL(old)}}catch(e){}}}
  }
}
thumbLoop();
$('hg_own').onclick=()=>send({cmd:'guide_flag',key:'layouts_built',value:true});
$('hg_ports').onchange=e=>send({cmd:'guide_flag',key:'ports_ok',value:e.target.checked});
document.querySelectorAll('[data-amode]').forEach(b=>b.onclick=()=>send({cmd:'settings',settings:{audio_layers:b.dataset.amode==='1'}}));
$('hg_ff').onclick=()=>send({cmd:'get_ffmpeg'});
$('hg_copy').onclick=()=>{const t=$('hg_code').textContent;(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).catch(()=>{
  const r=document.createRange();r.selectNode($('hg_code'));getSelection().removeAllRanges();getSelection().addRange(r);document.execCommand('copy')});
  send({cmd:'guide_flag',key:'invite_copied',value:true});flash($('hg_copy'),'Copied')};
$('hg_prog').onclick=()=>send({cmd:'set_program'});
$('hg_finish').onclick=()=>{send({cmd:'guide_flag',key:'guide_done',value:true});showHtab('room')};
connect();
"""

HOST_HTML = ("<!DOCTYPE html><html lang=\"en\" data-theme=\"dark\"><head><meta charset=\"utf-8\"><title>Multicram Host</title>"
             "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><style>" + THEME_CSS + PAGE_CSS +
             "</style></head><body>" + BODY + "<script>" + THEME_JS + PAGE_JS + "</script></body></html>")
