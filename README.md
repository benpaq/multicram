# Multicram

Two-person remote multicam for OBS, in **one app** (`Multicram.exe`) with a **Host** tab and a **Guest** tab. Your guest clicks **Connect**. Their gameplay and facecam scenes show up in your OBS, and the cameras switch automatically based on who's talking. Everything happens inside one scene, so a switch never shows an empty frame.

```
 GUEST PC                                         HOST PC (you)
 ┌──────────────────────────┐   SRT (UDP 9000)    ┌────────────────────────────────────┐
 │ guest's OBS              │ ──────────────────▶ │ Multicram Guest Feed (media source)│
 │  [Gameplay | Facecam]    │   encrypted video   │   ├─ Multicram Guest Gameplay       │
 │  packed side by side     │   + their audio     │   └─ Multicram Guest Cam            │
 │                          │                     │                                    │
 │ Multicram, Guest tab     │ ◀───── control ───▶ │ Multicram, Host tab (+ OBS dock)   │
 │  talk detect, tally,     │   (TCP 9001)        │  switcher, preview, tally, ISO rec │
 │  ISO record, volumes     │                     │  Multicram Live (only live scene)  │
 └──────────────────────────┘                     └────────────────────────────────────┘
          Discord = you two talking to each other (NOT captured on stream)
```

## What you need
- OBS 30 or newer on both PCs. The websocket server and SRT are built in.
- Windows 10 or 11 on both PCs. The windows use Edge WebView2, which Windows already has.
- On the host: port forwarding for **UDP 9000** (video) and **TCP 9001** (control) to your PC.
- Guest upload speed: about 18 Mbps for 1080p60, 12 for 1080p30, 10 for 720p60, 7 for 720p30.

## Setup (one time): just follow the guide
Both tabs have a **Setup guide**: a numbered checklist that ticks itself off as you go, with live status (for example "Waiting for OBS" turning into "OBS is open") and dropdowns filled from OBS itself (your mics, cameras, windows, screens and running apps).

**Host tab → Setup guide**
1. **Open OBS.** It waits until OBS is open. If OBS's connection is off, click **Fix OBS connection**, then restart OBS.
2. **Start hosting.** This adds the Multicram scenes to your OBS. Your existing scenes aren't touched.
3. **Your mic.** Pick it from your OBS sources, or add one from your recording devices. Watch the test meter and the mono check.
4. **Your gameplay.** Choose Any full-screen game, A specific game, A window, or A whole screen. It's built into a new scene called **Multicram Host**.
5. **Your game audio.** Pick the game app (recommended), or choose Everything on my PC or None. It goes straight into Multicram Live, so it plays whichever layout is on screen.
6. **Your facecam** (optional). Leave it on None or pick a camera. It goes in the corner of Multicram Host.
7. **Layouts.** Pick a style per layout and apply them one at a time or all four.
8. **Open your ports.** Shows exactly what to forward (UDP 9000 and TCP 9001) and your public address.
9. **Guest audio.** Separate mic and game (downloads FFmpeg once) or one mix.
10. **Invite your guest.** Copy the code and send it to them.
11. **Go-live scene.** One click puts **Multicram Live** on Program.

**Guest tab → Setup**
1. **Open OBS.** Same waiting check and Fix button as the host.
2. **Paste the invite code.** It checks right away that it can reach the host and tells you plainly if it can't.
3. **Your gameplay.** Any full-screen game, a specific game, a window, a screen, or None.
4. **Your facecam** (optional). None or a camera.
5. **Your mic.** Pick from your recording devices, with a live test meter.
6. **Game audio.** From an app (pick the game), Everything on my PC (not recommended because of Discord echo), or None.
7. **Quality.** Pick the video quality and encoder.
8. **Connect.**

Everything the guest's guide builds goes into new scenes called **Multicram Guest** (and **Multicram Guest - Facecam** if they add a cam). Their own scenes stay as they are. While they're connected, OBS's global audio devices (Settings → Audio: Desktop Audio and Mic/Aux) are muted so nothing plays twice or echoes, and they're unmuted on Disconnect. If the guest would rather send scenes they designed themselves, there's **Use my own OBS scenes instead (advanced)** at the bottom.

**OBS dock (optional, host):** in OBS go to **Docks → Custom Browser Docks**, add `http://127.0.0.1:8787/host/`, and the Host tab sits inside OBS.

## Separate guest audio layers (on by default)
The guest's mic and game audio arrive in your OBS as **two sources** you can filter, mix and assign to tracks separately:
- `Multicram Guest Feed`: the guest's video **plus their mic**, kept together so lip sync is exact.
- `Multicram Guest Game Audio`: their game and any other sounds from their scenes.

How it works:
- **Guest side:** the guest's OBS sends through its custom FFmpeg output, the only OBS output that can carry several audio tracks. The mic goes on track 1 and everything else on track 2. Their track settings are put back on Disconnect. OBS's Recording light is on while they're connected, which is expected.
- **Host side:** Multicram receives the stream with FFmpeg and splits the tracks into those two sources without re-encoding. The first time, the Host tab asks you to **Download FFmpeg** (one time, 100 to 150 MB, saved next to Multicram).

The trade-off:
- The guest's recording now happens **on your PC**, in `Videos\Multicram`, with mic and game on separate tracks, at the same quality you see live.
- If you'd rather have one mixed guest track and a full-quality recording on the guest's own PC, untick **Separate guest audio layers** in Settings. The guest reconnects in the other mode automatically.

## Optional layers (no facecam? no problem)
- **Guest:** send gameplay + facecam, gameplay only, or facecam only. With one layer the feed is normal width, which also halves the upload. On the host, `Multicram Guest Cam` and `Multicram Guest Gameplay` both fall back to whatever the guest sends, so no layout ever goes blank. The Host tab says which layers are coming in.
- **Host:** your layout scenes hold whatever you put in them. No cam? Put your gameplay and overlay in `Multicram Layout - Host`.
- **No mic** on either side just means that person doesn't trigger camera switches.
- One PC can't host and be a guest at the same time. Each tab tells you if the other one is in use.

## The window
- **Host and Guest tabs** at the top. The first launch asks which one you are. The dot on each tab is green while that side is running and red while it's on air.
- **Light, Dark or Auto** (follows Windows), switched in the top right. It applies to the whole app and the OBS dock.
- **An (i) button on just about everything.** Hover or tap it to learn what that control does and when to change it. Press Esc to close one you pinned open.
- **Guest video** (Host tab): a live preview of the guest's feed.
  - Tabs: **Cam**, **Gameplay** and **Both halves**.
  - Frame-rate menu: 4 fps (lightest), 8 (balanced), 15 (smooth) or 30 (heaviest).
  - **Pause** stops the preview.
  - **Pop out** opens OBS's own projector window at full frame rate, ready to drag to a second monitor.
  - The preview pauses by itself while the window is minimized.
- **Tally bar** (Guest tab): red "You're live", amber "On camera" while you're not streaming yet, grey "Off camera".

## What happens on Connect (guest side)
- The guest's OBS switches to its own **"Multicram" profile**, so their normal profile's resolution, stream key and encoder are never touched.
- It builds a `Multicram Feed` scene that sends the gameplay scene (and the facecam scene, side by side, if there is one). These are the `Multicram Guest` scenes from the guide, or the guest's own scenes in advanced mode.
- It connects to the host first. If the host can't be reached, nothing in OBS is changed.
- It sends that scene over encrypted SRT to the host, either as one mixed track or as separate mic and game tracks, depending on the host's setting.
- It mutes OBS's global Desktop Audio (and with the guide, Mic/Aux too) while connected. Otherwise Discord, meaning the host's voice, would echo into the stream, or the mic would play twice.
- **Disconnect** (or closing Multicram) puts everything back: their profile, program scene and mutes. If the app crashes, it restores everything the next time it opens.
- The very first Connect makes the guest's OBS flicker once while it loads the new profile settings.

## Host controls
- **Camera:** the switcher keys. The red bar shows what's on stream, and a green ring shows who's talking. Click a key to lock that layout. **Auto switching** hands control back. Clicking the eye icon in OBS also works.
- **Guest audio:** volume and mute for the guest's mic and game audio, applied in their OBS.
- **Recordings:** started and stopped with your stream (or by hand). With audio layers on, the guest's feed records on your PC with separate tracks. With them off, the guest saves a full-quality MKV locally. Tick "Also record on my PC" if you want your own copy too.
- **Tally:** you choose which layouts count as the guest being on camera.

## How it avoids the black frame
- All four layouts stay **on** in `Multicram Live` all the time, stacked on top of each other. A switch is a single OBS action that moves the chosen layout to the top. Nothing turns on, restarts or wakes up, so there's no gap for a black frame to appear in.
- Every layout has a solid black `Multicram Backdrop` at the bottom, so the layouts underneath never show through gaps.
- The guest feed never closes or restarts, and it holds its last frame if the connection drops.
- Setup also turns off "Deactivate when not showing" on webcams, and "Shutdown when not visible" and "Refresh when active" on browser sources.
- Because every layout is always running, the audio of anything inside a layout always plays, whichever layout is on screen.
- Switches are cuts. Show/Hide transitions on the layouts aren't used in this mode.

## Layouts (each one separately)
Host tab → Control room → **Layouts** shows each of the four layouts with a live thumbnail and its own style:
- You, full screen
- Guest, full screen (cam, or gameplay if they have no cam)
- Guest gameplay, full screen
- Side by side: you | guest gameplay
- Side by side: you | guest cam
- You big, guest in the corner
- Guest big, you in the corner
- **Leave as is** (arrange it yourself in OBS)

**Apply** rebuilds just that one layout, and asks first. Layouts set to **Leave as is** are never touched, even by Fill all four. Each layout is a normal OBS scene (`Multicram Layout - …`), so you can always edit it in OBS directly.

**Your edits are safe.** If you move, resize, add or remove anything in a layout in OBS, Multicram notices within about 10 seconds and switches that layout to **Leave as is** automatically. The only thing it keeps adding is the black `Multicram Backdrop` at the very bottom of each layout.

What Multicram does change, and when:
- **Multicram Host** (host) and **Multicram Guest** (guest): only the source a guide step sets up, and only when you redo that step (for example picking a different game). Anything else you add stays as it is.
- **Multicram Guest Gameplay / Multicram Guest Cam** (host): Multicram re-crops the guest feed in these whenever the guest connects. Treat them as ready-made sources and do your arranging in the layouts.
- **Multicram Live:** add overlays (alerts, chat) on top freely. Multicram only manages the four layouts and its hidden audio/feed helpers in there.

## Mono mics
- **Guest mic (separate audio layers):** Multicram converts it to mono automatically, so it plays on both sides.
- **Your mic, and the guest's in one-mix mode:** Multicram can't flip OBS's Mono checkbox remotely, because OBS doesn't allow that. Instead it **detects** a mic that only plays on one side, which is common with audio interfaces where input 1 is "left". It then shows exactly where to click: Audio Mixer → ⋮ next to the mic → Advanced Audio Properties → **Mono**. The warning turns green once it's fixed.

## Guest can watch the stream
On the Guest tab → Go live, **Host's stream** shows a small preview of what's on the host's Program, at 2, 4 or 8 fps.
- It only runs while the guest has it open. It costs the host about 2–3 Mbps of upload at 8 fps.
- The host sees "Guest is watching" and can turn it off in Settings.

## Automatic sync (on by default)
The guest's picture reaches you a little late. Multicram measures your ping to the guest and works out the lag as **SRT latency + half the ping + about 120 ms** for encoding and buffering. For example, 300 + 30 + 120 = 450 ms. It then does two things:
- It times the auto camera cuts to land on the guest's lips.
- It delays **your** side by the same amount: the Multicram Host scene (gameplay + cam), your mic and your game audio. Both of you then line up on stream.

Details:
- The status bar shows a **Sync** chip.
- Changes are never made while you're live, because changing a delay mid-stream causes a hiccup. They're applied when the stream ends, or right away with **Use the suggested delay now**.
- OBS's Render Delay tops out at 500 ms. Above that, Multicram caps it and tells you to lower SRT latency.
- Turn it off in Settings to set the numbers by hand.

## Chat
Both tabs have a **Chat** panel with two tabs:
- **Us:** a private chat between host and guest. Viewers never see it. There are quick buttons (Ready?, Going live!, BRB, Mute your mic, Can't hear you, Wrap it up, 👍, 😂), a short sound for new messages (switch it off with **Sound off**), and unread counts.
- **Viewers:** your stream's chat from **YouTube** and/or **Twitch** in one read-only list. It shows Super Chats, new members and mod/member badges, plus native emojis and emotes and **BTTV/7TV** emotes. The guest sees it too, so they don't need another window open.

Setting up viewer chat (host, Chat → Viewers):
- **YouTube channel ID:** paste your channel ID (starts with `UC`, find it at youtube.com/account_advanced), or your **@handle** or channel link. Multicram finds your live stream by itself whenever you go live and follows its chat. When the stream ends it goes back to watching for the next one. No API key is needed. You can also paste a single stream's link.
- **Twitch channel:** your Twitch username, if you also stream there. Leave it empty otherwise.

This is read-only. You reply in YouTube/Twitch as usual.

## Show controls
Host Control room → **Show**:
- **Countdown & go live** (5/10/15/30 s): the countdown shows big on the guest's screen, then the stream starts in OBS.
- **Go live now** and **End stream** start and stop the stream (End stream asks first). They use your normal OBS stream settings.
- A **LIVE** clock shows how long you've been streaming. The guest sees it too.
- **Keyboard shortcuts** while the Multicram window is focused: **1** You, **2** Guest, **3** Both, **4** Gameplay, **A** back to auto switching.

## Tuning (Settings)
The most-used settings are also live sliders in Control room → **Who's talking**. They save the moment you move them:
- **Your talk threshold** and **Guest talk threshold.** You can also just click a meter to put the line there.
- **Time between switches:** the shortest time a shot stays up.
- **Both talking for** and **Gameplay after silence.**

The rest are in Settings:
| Setting | What it does | Start at |
|---|---|---|
| Talk thresholds | Level that counts as talking. Put a noise gate or suppression filter on each mic first. | -38 dB |
| Hold a shot for | Minimum time on a shot | 1500 ms |
| Both talking for | How long you have to overlap before cutting to Both | 900 ms |
| Gameplay after silence | When it falls back to the gameplay layout | 5000 ms |
| Guest video delay | The talk signal arrives before the video. This waits so the cut lands on their lips. | SRT latency + 150 |
| SRT latency | Network safety buffer. Raise it if the guest feed stutters. | 300 ms |
| Line up your side | Delays *your* cam and mic so the conversation timing matches on stream | SRT latency + 150 |

## Audio rules (important)
- You talk over **Discord**, but Discord is **never** captured on stream.
- Host OBS: capture your game with Application Audio Capture, not Desktop Audio. If Desktop Audio picks up Discord, the guest's voice will play twice.
- The guest's voice and game audio reach your stream inside their feed, in sync with their video.

## Record tab (offline multicam recordings)
Everyone records locally at full quality, with up to 5 guests plus the host. Nothing is streamed, so quality doesn't depend on anyone's internet.

**Host:**
1. Pick the format: **Single screen** (just the game, 1920x1080) or **Double screen** (game on the left, webcam on the right, 3840x1080), and the frame rate. Every guest gets the same settings.
2. Fill in **Your setup**: how to capture your game (Game capture, Window capture or Whole screen), webcam (double screen only), mic, and recording folder. Your game doesn't need to be open yet.
3. Click **Open the room** and send the `MCRR-…` invite to your guests.
4. When every tile under **Everyone** says *ready*, click **Record**. Everyone (you included) gets asked **"Which game are you recording?"** with a list of what's running. Open your game now if it isn't already; it appears in the list within a couple of seconds. The game you picked last time is at the top. **Any full-screen game** is there as a fallback.
5. As soon as everyone has picked, every PC shows (and beeps) a **3-2-1 countdown**, then recording starts on every PC at the same moment. **Cancel** backs out while people are still picking. **Stop** stops everyone.

**Guest:** go to the Record tab, click **Join a recording**, paste the invite, then fill in your setup. Your format settings come from the host. When the host presses Record, pick your game.

With **Whole screen** and *Record the game's sound*, the question picks which game's sound goes on the GAME track.

**What each PC gets:**
- One MP4 per person in their own recording folder, with **MIC on track 1 and GAME on track 2** (AAC). Nothing else is recorded: Discord and other desktop sounds are left off.
- Recording settings (OBS Advanced output): NVENC H.264, Constant QP 18, 2 s keyframes, P5 Slow, High Quality tuning, two passes (quarter resolution), high profile, look-ahead off, adaptive quantization on, 2 B-frames, no rescale. PCs set to AMD or Intel get the same settings as closely as their encoder allows (Constant QP 18); CPU (x264) uses CRF 18 on the veryfast preset. The encoder details are written into the Multicram Record profile's own folder in OBS's settings.
- Mics are recorded mono. The app checks every mic and, if one is only on one side, it shows exactly which box to tick in OBS.
- A separate **Multicram Record** profile and scene, so your stream settings aren't touched. Your previous profile, scene and audio tracks are restored when you leave the room.

**While recording, the host sees** a small low-fps preview of everyone (1, 2 or 4 fps), MIC and GAME meters for each person (about a quarter second behind), free disk space, ping, and dropped frames. Anyone who isn't ready is listed with the reason.

**How the sync works:** right before the countdown the app re-measures each guest's clock against the host's with 10 quick pings, using the fastest round trip, so ping doesn't shift anyone's start. The countdown is aimed at one shared moment converted into each PC's own clock, and each PC presses Start in OBS within about a millisecond of it. After starting, each PC asks OBS how long it has been recording to work out exactly when its first frame was taken. That is the start time written to the session log, so encoder warm-up differences are measured rather than guessed. Expect starts within about one frame of each other (17 ms at 60 fps). The log's `start_spread_ms` shows how close each take was. Turn off **Countdown beeps** in your setup if you don't want them; wear headphones so your mic doesn't pick them up.

**After Stop**, the host's folder gets a `Multicram session ….json` file listing everyone's file, which game they recorded, and how many milliseconds after the first person each recording started. Use those numbers to line up the files in your editor (normally 0 to a few ms).

**Ports:** only TCP 9001 on the host, the same port live mode uses. The Record room and live hosting can't run at the same time.

## OBS plugin (installed with Multicram)
Multicram comes with a small OBS plugin, **Multicram for OBS**, and copies it into OBS's plugin folder by itself (`C:\ProgramData\obs-studio\plugins\multicram-obs`). Restart OBS once and it's on. It needs OBS 31 or newer; without it, everything works the way it did before.

What it adds:
- **A Multicram dock in OBS** (Docks menu): shows what's happening (who's on screen when you're live, the recording timer, who's still picking a game) with buttons for it: Show me / Show guest / Show both / Show quiet layout / Auto switching when live, Start / Stop / Cancel for recordings. When Multicram isn't open, it offers to open it.
- **OBS hotkeys** (Settings → Hotkeys, search "Multicram"): show a layout, go back to automatic switching, start/stop the group recording. OBS hotkeys work while you're in a game.
- **Automatic mono mics**: it ticks OBS's Mono box on your mic for live shows and recordings.
- **Its own recording output** for Record mode: your exact settings (MP4, NVENC Constant QP 18, P5, two passes, 2 B-frames, AAC on tracks 1 MIC and 2 GAME) without touching OBS's Record button or profile files. It starts at the shared countdown moment itself and notes exactly when each file's first frame was rendered, so the session log lines everyone up to the frame (`start_measured_by` says which PCs had it).

If Windows won't let Multicram write to OBS's plugin folder, a bar at the top of the window offers an **Install** button (Windows asks once). If OBS is open during an update, the bar tells you to restart OBS.

The plugin's code is in `obs-plugin/` (C and Qt, built with OBS's official plugin template; GPL-2.0).

## Updates
Click **Check for updates** at the top of the window. If there's a newer build, you'll see what's new and an **Install and restart** button: Multicram downloads the new installer, runs it silently, and reopens with your settings. It also checks the moment the app opens (and every few hours while it's open); when there's a newer build, a pop-up shows what's new with **Install and restart** and **Later**. Later hides it until the next time you open Multicram; the button stays green so you can install whenever. The pop-up waits while you're live or in a recording room. Stop any live show or leave the recording room first. Everything is also at https://downloads.armeniabot.com

## Troubleshooting
- **Guest video says "waiting" while the guest is connected:** UDP 9000 isn't forwarded, or Windows Firewall is blocking it.
- **Guest tab says "can't reach host":** TCP 9001 isn't forwarded, or the host hasn't clicked Start hosting.
- **The guest's video won't start:** pick a different encoder in Setup, for example CPU (x264) if there's no NVIDIA GPU.
- **Invite code leaked:** click **Make a new code**. The old one stops working right away.
- **Remove everything:** delete the `Multicram …` scenes. On the guest side, also delete the `Multicram Feed` scene and the `Multicram` profile.

## Building the .exe files
**Option A, on GitHub (no Python needed):** every push to `main` builds Multicram on GitHub's Windows machines (`.github/workflows/build.yml`), wraps it in an installer, and publishes `Multicram-Setup.exe` as the newest release, along with a source zip. The installer puts Multicram in your user folder (no admin prompt), adds a Start menu entry, and keeps your settings across updates. This link always gets the newest build (the repository must be public for downloads without signing in):
`https://github.com/benpaq/multicram/releases/latest/download/Multicram-Setup.exe`

**Option B, on your PC:** double-click `build_windows.bat` on any Windows 10/11 PC. If Python isn't installed, it offers to install Python 3.12 for you (per-user, through winget), then builds. It makes `dist\Multicram.exe`, one self-contained file. Send the same file to your guest.

To run from source instead: `pip install -r requirements.txt`, then `python multicram.py`. Without pywebview installed, it opens in your browser instead.

## Tests
`python tests\test_e2e.py` runs both apps against two fake OBS instances. `python tests\shell_shots.py` and `python tests\guide_shots.py` save screenshots. The test covers both setup guides (device lists, built scenes, global audio muting and restore, invite check), the role chooser, hosting opt-in, setup, connecting, packing and cropping, switching, tally, preview and pop out, ISO recording, host controls, delay matching, theme and fps settings, reconnects, restoring the guest's OBS, no-facecam and no-scene cases, the host/guest role guard, and rejecting a bad invite code.
