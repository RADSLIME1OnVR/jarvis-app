# Jarvis

Say **"Jarvis, open Vesktop"** and Vesktop opens. It runs on your own PC, is free to use, and doesn't send your voice anywhere.

## The app

Save `Jarvis-x86_64.AppImage` in your Downloads folder, then allow it to run and open it:

```sh
chmod +x ~/Downloads/Jarvis-x86_64.AppImage
~/Downloads/Jarvis-x86_64.AppImage
```

Click **Add** on the home page to put him in the app menu. That copies the app to `~/Applications`, so the download can go. In a terminal, `jarvis` then starts the app's version too.

- **Turn on** makes him listen. Close the window whenever you like, because he keeps listening. Open it again to change him or turn him off.
- Every setting is in the window, so nobody has to open the config file. If you want to anyway, click **Config file...** at the bottom left, or say "Jarvis, open your config". Changes work from your next command.
- **Updates** gets the newest version. It downloads it from this project's public page, so it needs no Git and no account. Your settings stay, and there is a button to go back.
- **Start him with my PC** is on the home page.

Settings, memory and downloaded voices are the same ones the terminal version uses. To open the window from a copy made with git, run `jarvis app`.

To build the AppImage yourself: `packaging/build.sh <empty folder>` (needs `squashfs-tools`). Raise `engine` in `pyproject.toml` when a library changes, because then everybody needs a new AppImage instead of the small update.

### In the background

He runs without the window. The first time you turn him on, he also starts with your PC from then on (there is a switch for that on the home page). If he crashes, or gets stuck, he starts again by himself. When you turn him off, he stays off. The window is only for changing him.

A small picture next to the clock shows whether he listens. Click it to open the window, or middle-click it to mute him. On Linux he is a systemd service of your user: `systemctl --user status jarvis` shows it, and what he prints is in `~/.local/state/jarvis/output.log`.

## Install (CachyOS)

```
sudo pacman -S --needed git
git clone https://github.com/RADSLIME1OnVR/jarvis-app ~/jarvis
bash ~/jarvis/install.sh
```

The installer may ask for your password so pacman can add missing tools.

## Windows

Run `Jarvis-Setup.exe`. It installs him for your account only, puts **Jarvis** in the Start menu, and doesn't need an administrator. Windows may say "Windows protected your PC", because the installer isn't signed: click **More info**, then **Run anyway**.

Then click **Set everything up**. That one button gets his speech models, installs Ollama from its own site without any questions, and downloads a brain that fits the PC. He turns on by himself when it's done. It is up to 6 GB of downloads and needs up to 12 GB of free space.

The setup looks at the graphics card (NVIDIA, AMD or another), the memory and the processor. A PC with a big enough card gets the 4B brain, others get the 2B one, and a very small PC gets none. If the bigger brain turns out slow, it is swapped for the smaller one. Afterwards the home page asks how he should act. You can change that later on the **Personality** page.

The rest of the window works the same as on Linux. A few things differ:

- "Discord" opens Discord itself instead of Vesktop. Muting and deafening use Discord's own shortcuts (Ctrl+Shift+M and Ctrl+Shift+D).
- Recordings use the Xbox Game Bar, so it has to be on in Windows' settings.
- Settings are in `%APPDATA%\jarvis\config.toml`. The files in the app's own folder are replaced by every update.
- When an update needs new libraries, he tells you to get a new `Jarvis-Setup.exe`. Open it over the old one: settings, memory and the brain stay.

The Windows version is new. Installing and the setup work on a real PC, but volume, music controls, notifications and apps from the Microsoft Store are barely tested.

To build the installer on Linux: `packaging/build-windows.sh <empty folder>` (needs `nsis` and `mingw-w64`).

## Use

| Run this | What it does |
| --- | --- |
| `jarvis on` | Turns him on in the background, now and whenever the PC starts. |
| `jarvis off` | Turns him off until the next start of the PC, or until you turn him on. |
| `jarvis` | Listens for "Jarvis" or "Hey Jarvis". Press Ctrl+C to stop. |
| `jarvis do "open vesktop"` | Does a typed command, without the microphone. |
| `jarvis apps` | Lists the apps it can open. |
| `jarvis mute` | Mutes or unmutes the running Jarvis. |
| `jarvis config` | Opens the settings in your text editor. |
| `jarvis update` | Gets the newest version from GitHub. |

You can open two apps at once: "Hey Jarvis, open Discord and Steam". On KDE Plasma, Jarvis switches to an app that is already open. Say "open a new Firefox" to get another window.

Search and play:

- "Jarvis, search YouTube for castle builds" (also Google, Twitch, Reddit, Wikipedia, Amazon, GitHub, Modrinth, CurseForge and Steam)
- "Jarvis, search for the Zorchard group chat on Discord" jumps to that chat
- "Jarvis, open Spotify and play Just Monika by Random Encounters"
- "Jarvis, play my gym playlist". He can't look inside your Spotify account, so save each playlist once: in Spotify, click its three dots, Share, Copy link, and say "Jarvis, save this playlist as gym". The Routines page of the app lists them.
- Music starts without Spotify coming onto your screen, also when it was closed. "Open Spotify" still shows it. If you want to see it every time: "Show Spotify when he plays something" on the Routines page.
- "Jarvis, play the playlist lofi beats" or "play the album Meteora" finds a public one
- In other apps, Jarvis presses Ctrl+F and types the words

Games and websites:

- "Jarvis, open Terraria" starts any installed Steam game by name
- "Jarvis, open Firefox and go to YouTube", or "go to speedrun dot com"
- "Jarvis, search for creeper farm designs" searches the web in your browser

Talk to him the way you talk (none of this needs the brain):

- "Crank it up", "it's too loud", "mute", "skip this one", "play that again", "turn the music off"
- "Hop on Discord", "fire up Steam", "quit Discord", or only "Terraria"
- "What song is this?", "what time is it?", "say that again"
- "New tab", "close this tab", "bring back that tab", "refresh the page", "go back", "undo that", "copy this", "save the file", "zoom in"
- "Pause the music and close Discord": several short requests in one sentence
- "Close everything" asks you first
- With the brain, a hint is enough: "I can't hear the game", "this screen is burning my eyes"

Going on from the last command:

- "Jarvis, open YouTube", then "Jarvis, search for castle builds". For three minutes, a search goes to the site or app you just opened (YouTube, Twitch, Reddit, Spotify, Steam and others). Say "search the web for" if you don't want that.
- "Jarvis, open the second result", "play the first video", "open the next one". This works after a search on YouTube or Google. He says the title he opens, because the page can show another order than the one he gets.
- "Jarvis, put it in full screen" and "exit full screen". For a YouTube video that he opened, only the video gets bigger.
- In one go: "Jarvis, search YouTube for castle builds and open the first video"

What you copied:

- "Jarvis, what's on my clipboard?"
- "Jarvis, summarize this", "translate this to Spanish", "fix the spelling of what I copied" (needs the brain). Copy the text first with Ctrl+C.
- "Jarvis, copy that" copies his last answer.
- "Jarvis, paste that" or "paste that into Discord". He never sends it by himself.

He only looks at what you copied when you ask, and leaves it out of his history.

Timers, alarms and reminders:

- "Jarvis, set a timer for 10 minutes", "set a pizza timer for 12 minutes", "add 5 minutes to the pizza timer"
- "Wake me up at 7", "set an alarm every weekday at 6:30 AM"
- "Remind me in 20 minutes to check the oven", "remind me to call Robin tomorrow at 5 PM"
- "How much time is left?", "what alarms do I have?", "cancel the pizza timer", "cancel all alarms"
- Say his name to stop the ringing. It also rings in gaming mode. They survive a restart, but only ring while Jarvis is on and the PC is awake. If he was off, he tells you as soon as he is back. Don't use him as your only alarm for something important.

Your day:

- "Good morning, Jarvis" or "brief me" gives you the date, the weather, today's reminders and the games Epic gives away this week. "Good morning" does it once a day, before noon.
- "Jarvis, what games are free on Epic?"
- The weather needs your city, on the Brain page. `jarvis set briefing false` makes "good morning" a simple hello again, and `jarvis set free_games false` leaves out the games.

Using your apps for you:

- "Jarvis, click Save", "click the second Reply", "tick dark mode", "scroll down". "What can I click?" reads out what he sees.
- "Type castle in the search box and press enter", "fill in the name with Tony"
- More at once: "open Kate, then click New", "click Save, then click Close"
- He finds things by their name, in the window in front, and the mouse doesn't move. Before anything that sends, pays, deletes, installs or agrees to something, he asks, and only a "yes" does it. He never fills in passwords.
- Some apps, such as Steam, don't show their buttons to other programs. On Linux, an app that was open before you first asked may have to be closed and opened once. To turn this off: `jarvis set hands false`

Typing to him:

- On the **Chat** page of his window you see everything you two said since he started, and you can type to him. He remembers the conversation, and doesn't say typed answers out loud. The page is empty again after he closes.
- Long answers start right away: he says and shows each sentence as soon as it is ready.

Focus mode:

- "Jarvis, focus for 30 minutes" (25 if you don't say how long). He closes Discord, Steam and Epic (or Heroic) if they are open. Pick other apps on the Routines page, or empty the box to close nothing. He asks KDE Plasma to hold back notifications, and tells you when the time is up. Until then he doesn't open those apps by voice.
- "How long left in focus mode?" and "stop focusing"

Games to play with him:

- "Jarvis, let's play trivia", or trivia about games, movies, animals or space. Ten questions, and he keeps score.
- "Let's play would you rather", "guess my number", or "20 questions", where he thinks of something (that one needs the brain, and it can get an answer wrong).
- You don't have to say his name for each answer. Say "skip" if you don't know, and "stop the game" to end it.

Experimental (new, may still change; each has a switch on the Experimental page):

- Blender: select your character and say "rig this character". He finds the joints, puts bones in and attaches them, for models with two arms and two legs and for blocky ones made of separate boxes. Then "make him walk", "run", "wave" or "jump" to try it, "rest pose" to stop, "remove the rig" to start over. "Make a mannequin" gives you a test character, and "make me a rig" one for a person without a character. The feet follow the foot controls; "turn on the arm controls" does the same for the hands. Hands are one bone, so no fingers yet, and animals with four legs don't work. For building: "add a cube", "make it bigger", "make it red", "turn it 30 degrees", "smooth it", "mirror it", "undo", "save", "render", "export it for Unity", "import my newest model", each with "in Blender" unless Blender is in front. The first time he puts a small starter into Blender's own startup folder (`jarvis_start_here.py`), so an open Blender has to start once more.
- Lists: "Jarvis, add milk and eggs to my shopping list", "what's on my to-do list?", "cross off milk from my shopping list", "clear my shopping list"
- Math and units: "what's 15 percent of 80?", "12 times 7", "how many ounces in 2 pounds?", "70 fahrenheit in celsius"
- Let him pick: "flip a coin", "roll two dice", "pick pizza or tacos", "what should I play?" (one of your installed Steam games, rather one you left alone for a while)
- Dictation: "start dictation", and he types every sentence into the window you are using. "Press enter" on its own presses Enter. He says "Go ahead" and types from then on, also if you started it on the Chat page. Say "stop" when you're done; after a quiet minute he stops by himself.
- Voice notes: "take a note", "note that the boss is weak to fire", "what did I write down today?", "read my last note", "delete that note". They are in `Jarvis notes.md` in your Documents folder.
- Reading: "read this to me" reads the text you selected, or what you copied. Selected text needs `wl-clipboard` on Linux; on Windows, copy it first.
- Days: "how many days until Christmas?", "what day is July 4th?"
- Downloads: "tell me when my download is done", "how far is my download?" If it hasn't started yet, he waits ten minutes for one. He watches your Downloads folder and Steam.
- Files: "find my file called castle", "find the video named boss fight in downloads". He asks before he opens it. For programs he only opens the folder.
- Game news: "what's new in Terraria?" reads the latest announcement for an installed Steam game.
- Clocks: "what time is it in Tokyo?", "start a stopwatch", and then just "stop", without his name
- Game coach: "I'm stuck" or "give me a hint". He looks at your screen, looks the spot up and gives a small hint without spoilers. "Another hint" gives a clearer one, and "I give up" the solution. It needs the brain, and he can be wrong.
- Watching: "watch my screen", and then "what just happened?", "what should I do?" or "who is that?" He looks at the last ten seconds and not only at one picture. "Recap" tells you what happened in the last three minutes. "Comment on my game" makes him say something by himself, and "just watch" stops that. "Tell me when you see a victory screen" speaks up once. The pictures are only in memory, and are gone when you say "stop watching", or by themselves after three hours. In a game he uses the graphics card for this if about 7 GB of its memory is free; otherwise his answers take longer. On Linux it is lightest with `gpu-screen-recorder` and `ffmpeg` installed. It needs the brain, and he can be wrong.
- Notifications (Linux): "who just messaged me?", "what did Robin say?", "what did I miss?" He keeps the notifications that came in while he was on, in memory only, and never writes them down. "Tell me when Robin messages me" speaks up once, and "read my new messages out loud" does it for all of them, until "stop reading my messages".
- Recording helper: "start recording" uses OBS if it is installed. The first time he asks before he turns on OBS's WebSocket server, which lets programs with its password control OBS. Say "that was funny" while recording, without his name, and he writes the time into a text file next to the video. "Title ideas for my video about a boss fight" needs the brain.
- Batteries: "how much battery does my controller have?", for devices that tell the PC. "Log out" and "empty the trash" ask first.
- Study: "quiz me on my history notes" asks five questions from a document in Downloads, Documents or Desktop, or from your library, and checks your answers. It needs the brain, and he can make mistakes.
- YouTube: "learn what I like from my YouTube" (or "from my YouTube history", or "my subscriptions"). He opens the page in your browser, scrolls through it, reads the titles and tells you what he thinks you are into. Only if you say yes does he remember it, on the Memory page. It takes half a minute or more, needs the brain, and works best if you are signed in to YouTube. He looks at what you watched first, and at the front page if that is empty. "Yes, but not the football" leaves one out.
- "What should I watch?" picks something he learned from your YouTube, and brings it up there if you say yes.
- Breaks: pick how long you want to play before he suggests one. Off until you choose a time.
- Screen time: "what's my screen time today?", "how long did I use Discord this week?" Off until you turn it on. He writes down only the names of the apps, on this PC, and deletes them after 30 days.

Your documents (needs the brain, and stays on your PC):

- "Jarvis, summarize my history essay", "summarize the latest PDF in my downloads", "read the document homework"
- "What does my homework say about the poster?", then "what does it say about the due date?"
- He looks in Downloads, Documents and Desktop, or the folder you name. He reads PDF, Word, OpenDocument, PowerPoint, text and web pages. He can't read a PDF that only has pictures of pages. He only reads, and changes nothing.

Your notes and other folders of files (stays on your PC):

- "Jarvis, add my school folder to your library", then "what do my notes say about castles?" or "according to my notes, when did the war start?"
- He says which files he looked in. He only knows the folders you add, reads new and changed files when you ask, and never changes them. "What's in your library?" lists them, and "remove school from your library" makes him forget them. They are also on the Brain page.
- Check anything important in the file itself, because the brain can get things wrong.

Bigger jobs. He shows the plan first and does nothing until you say yes:

- "Jarvis, organize my desktop" (or downloads, or any folder) puts loose pictures, videos, music, documents and archives into folders there. Shortcuts, programs and folders stay. He never deletes or overwrites anything. "Show me the list" opens the whole plan, and "put the files back" undoes it for a week.
- "Jarvis, make a plan to record a video" lets the brain pick steps out of a fixed list: opening and closing apps, volume, searches, websites, folders, screenshots, recordings and workspaces. It can't send messages, type, delete, install or shut down anything.

Workspaces, which are the apps you have open and where their windows are:

- "Jarvis, save my workspace as editing"
- "Jarvis, restore my editing workspace" opens the apps that are missing and puts the windows back
- "What workspaces do I have?", "forget my editing workspace". Games are left out. Browsers and editors decide themselves which tabs and files come back.

Headset, brightness and power:

- "Jarvis, switch to my headset", "switch to my speakers", or "switch the sound to" and a word from the device's name
- "Jarvis, switch my microphone to the Yeti", "what sound devices do I have?"
- "Jarvis, turn on Bluetooth", "connect my headphones" (on Windows this only opens the Bluetooth settings)
- "Jarvis, set the brightness to 60", "make the screen darker" (a monitor needs DDC/CI turned on in its own menu)
- "Jarvis, lock my PC", "put my PC to sleep"
- "Jarvis, shut down my PC" or "restart my PC". He asks first, and only a "yes" within 30 seconds does it.

Folders:

- "Jarvis, open my downloads" or "open the clips folder"
- "Jarvis, create a folder called clips in videos" (on your desktop if you don't say where)

Several steps in one sentence:

- "Jarvis, open Discord, go to the group chat Zorchard and type W Oscar and send it"
- "Jarvis, open Steam and then create a folder called mods"

Before Jarvis sends a message in a chat it went to, it checks that the window title names that chat. If not, it types the message but leaves sending to you.

"Jarvis, shut down" closes Jarvis (not your PC). "Jarvis, kill yourself" does the same. It works even if somebody goes on talking after it. Without his name it does nothing, so a video can't turn him off.

Jarvis can also type into the window you are using (KDE Plasma 6.8 or newer):

- "Hey Jarvis, type hello everyone"
- "Hey Jarvis, type good game and press enter"
- "Hey Jarvis, press enter"

It only presses Enter when you ask. Check which window is active first, because pressing Enter in a terminal runs the command.

### When he says something odd

Say "Jarvis, that was weird", or press the button on the Chat page. He saves the last six messages in a file on this PC. "Copy odd chats" on the Chat page copies all of them at once, so you can paste them to whoever works on him. Look through them first, because they are your words.

### When he hears you wrong

- "No, I said weak to fire", right after a mistake, does the last thing again with the right words, and he remembers the word he got wrong. It only works within a few seconds, or with his name in front.
- "I'm sick" (or the switch on the Voice page) is for a cold or a hoarse voice: he waits longer, listens a second time when something makes no sense, checks your notes for misheard words, and asks "Did you mean ...?" Say "I'm better" to go back.
- If he cuts you off, set "When you pause while talking" on the Voice page to "He waits longer", or `jarvis set wait patient`.
- "Dravis", "Travis" and similar at the start count as his name when it sounded like it.
- What he learned from your corrections is in `heard.json` next to your config. Delete the file to forget it.

You can also say his name last: "Open Discord, Jarvis" or "What time is it, Jarvis?" Stop talking after his name. It only works for things that begin like a request or a question, so "I told him about Jarvis" does nothing. For this he keeps the last 12 seconds of sound in memory and checks each sentence for his name when you stop talking. That happens on your PC only, and he never shows or saves a sentence that wasn't for him. In gaming mode he only checks when something sounded like his name, to leave the processor to the game, so there it is safer to say his name first. To turn it off: `jarvis set name_last false`, or the switch on the Voice page.

For a reminder of what it can do, ask "Hey Jarvis, what can you do?"

The first start downloads about 800 MB of speech models. After that it works offline.

### Teach him your voice

On the **Voice** page of the app, press **Start** under "Teach him your voice" and read 12 short sentences out loud. He tries eight ways of listening, such as a bit faster or with clearer high sounds, and keeps the one that gets you right most often. He also remembers what he tends to write down for his name when you say it. Do it again when you have a cold or a new microphone. He doesn't save the recordings.

Outside gaming mode he also listens to a sentence in three ways when it isn't clearly a command, and takes the one that agrees most with the others.

## The brain (optional)

```
jarvis brain
```

This sets up a free AI model that runs on your PC through [Ollama](https://ollama.com). It checks your graphics card, picks a model that fits, and asks before downloading it. After that you can use your own words:

- "Hey Jarvis, I want to listen to music"
- "Hey Jarvis, what's a good name for a cat?"
- "Hey Jarvis, type a birthday message for my friend"

**A smarter brain:** with 11 GB of graphics memory or more, click "Make him smarter..." on the Brain page, or run `jarvis brain`. That gets Qwen3.5 9B, a free 6.6 GB download. It takes about 8 GB of graphics memory while you talk to him. In games he goes back to the small one, so your game keeps the card, unless you turned on "Use the graphics card in games too".

Simple commands such as "open Vesktop" still work instantly without it. The model uses about 4 GB of graphics memory while you talk to it and frees it after one quiet minute. It looks up news, facts and the weather online, and it can still get things wrong. Only the search words or the city are sent, to a search engine or [Open-Meteo](https://open-meteo.com). He knows where you are only from the city you fill in on the Brain page, and uses it for the weather, "where am I?" and questions such as "a good pizza place near me". Text from web pages can never make Jarvis open or type anything. It only presses Enter if you say "enter", "send" or "submit".

When he offers to check something and you say yes, he says "Checking", looks it up and tells you what he found.

After Jarvis answers a question, it keeps listening for six seconds, so you can reply without saying "Jarvis". Say "that's all" or stay quiet to end the conversation.

In a chat he sometimes asks something back: "I finally beat that boss" may get "Nice, how many tries did it take?" You then have ten seconds to answer. He never does it for commands or in games, and stops after two questions in a row. To turn it off: `jarvis set asks_back false`, or the switch on the Personality page.

Jarvis can also look at your screen: "Jarvis, what's on my screen?" To have him look for sure, start with **analyze**: "Jarvis, analyze, which of these should I pick?" or only "Jarvis, analyze". It takes one screenshot when you ask, looks at it on your PC, and deletes it straight away. In a game he knows which one you are playing, and looks up online who is in it, so only the name of the game is sent. He is told to describe what he sees and to say when he isn't sure, but he can still get things wrong, above all in games he knows little about.

To change how it works, add any of these to `~/.config/jarvis/config.toml`. Jarvis uses it from your next command:

```toml
[brain]
city = "London"          # for "what's the weather?"
state = "England"        # or the country, if more than one place has that name
internet = false         # never go online
sight = false            # never look at the screen
keep_loaded = "10m"      # how long the brain stays loaded; "10m" answers faster but uses more
graphics_card = false    # leave the graphics card alone; answers take longer
graphics_card_in_games = true   # use it in gaming mode too: quicker answers, but games may stutter while he thinks
```

`jarvis brain off` turns the brain off.

To see if it works, ask "Jarvis, how is your brain?" He gives it a quick test and says how it went.

## Modes

There are two: `jarvis` for normal use, and `gamingjarvis` for the lowest use while you play.

| | `jarvis` | `gamingjarvis` |
| --- | --- | --- |
| Brain in graphics memory | about 4 GB, for one quiet minute | none; it runs on the processor, with at most 4 threads |
| Web searches | open in your browser | he looks it up and says the answer; the browser stays closed |
| Speaking | greets you and says what he does | only answers questions; the rest is a small popup |
| Reply without saying "Jarvis" | yes, for six seconds | no, so teammates aren't mistaken for you |
| Listening | most sensitive | checks less while you talk to others |

Gaming mode turns on by itself when a game starts, and off when it closes. He knows games from Steam, from Epic, GOG and Amazon when Heroic runs them, from Lutris, and Minecraft. Bongo Cat doesn't count. You can also switch by starting the other command, or by saying "Jarvis, gaming mode" or "Jarvis, normal mode". If you switch yourself, Jarvis leaves it that way until the next game starts.

To ignore more games or turn the automatic switch off, run `jarvis config`:

```toml
[games]
ignore = ["Wallpaper Engine"]
automatic = false
```

In both modes, Jarvis runs on the processor's efficiency cores if it has them, which leaves the fast cores to games. If the brain has to run on the processor, it uses at most a third of it.

## Settings

Change one with `jarvis set`, for example:

```
jarvis set name Tony
jarvis set city London
jarvis set state England
jarvis set volume 0.2
```

`jarvis config` opens the file with all of them. In the file, a line only counts once you remove the `#` in front of it. Jarvis uses changes from your next command, without a restart. When he starts, he shows which personality is on and points out settings that do nothing.

## Personality

- **classic**: polite and calm with a little dry wit, like the film. This is the normal one.
- **funny**: jokes and light teasing.
- **serious**: short answers and nothing else.
- **unhinged**: dramatic, chaotic and full of roasts.
- **tenna**: a loud, corny TV show host.
- **ultron**: a grand, sarcastic machine that helps you anyway.

Each theme remembers its own personality. Tenna acts like Tenna, Jarvis like Jarvis and Ultron like Ultron, until you pick something else for one of them.

Say "Jarvis, be funny", "be serious" or "be unhinged" to change the one of the theme that is on. He keeps it, also after a restart. "Be yourself" brings back the usual one. A description of your own is never replaced this way, so then he only plays the other one until you close him. In a terminal it is `jarvis set personality funny`, or `tenna_personality` and `ultron_personality` for the others. You can also describe your own:

```toml
[voice]
personality = "a tired pirate who secretly loves his job"
tenna_personality = "a tired quiz show host"
```

The personality changes how Jarvis talks, never what he does. Every personality, your own included, is told to keep it clean. Your own description needs [the brain](#the-brain-optional).

## Memory

- "Remember that my favorite game is Terraria"
- "What do you remember?"
- "What have we talked about?", "forget this chat"
- "Forget my favorite game", "forget that", or "forget everything"

To see everything he knows about you, run `jarvis context`. To remove one thing, run `jarvis context forget 2` with its number from that list.

With the brain set up, Jarvis also learns from chats. When you mention something lasting about yourself, he saves it about twenty seconds later and shows a small popup. He doesn't do this in gaming mode, and he skips passwords, addresses and other private things. To turn learning off: `jarvis set learn false`

He keeps up to 80 facts in `~/.config/jarvis/memory.json`, on your PC only. When he looks something up online, the search words he picks can be based on them.

## Your own instructions

Tell Jarvis what to know about you and how to answer:

```
jarvis set instructions "I mostly play Minecraft. Keep answers short. Call me boss."
```

To make him say something after every single answer, set an ending. It doesn't depend on the brain, so it also comes after things like typing. He leaves it out for Spotify, so he doesn't talk over your music.

```
jarvis set ending "I'm being watched."
```

He works it into what he just said, a bit different each time: "Opening Cheese Rolling. The rolling kinda reminds me of how I'm being watched." To hear it word for word instead: `jarvis set casual_ending false`, or the switch on the Personality page. He skips it when he asks you something.

You can also write your instructions in the file that `jarvis config` opens, under `[brain]`. For several lines, put three quotes around them. Only the brain reads them, so quick commands such as "open Discord" don't change.

## Where am I in Discord?

Ask "Jarvis, what channel am I in?", "what server is this?" or "who am I talking to?" He reads it from the title of Discord's window, so he only knows the chat that is open.

## His animated screen

Say **"Jarvis, turn on your screen"** for an animated panel that shows when he is listening, what he heard and what he answers. "Turn off your screen" hides it again. He remembers your choice. **How often he pops up** on the Look page is on "Less" at first: he shows answers, questions and problems, but not that he is listening or that he opened an app.

- It only appears while something is happening, and clicks go straight through it. Only the X in its corner can be clicked: it turns him off completely and closes his window too. "Close" at the bottom left of his window does the same, while the X of the window itself leaves him listening. Older KDE versions (Plasma 5) don't show the X on the bar.
- It replaces his normal popups while it is on.
- In gaming mode it closes completely, so it doesn't use anything. To keep it in games: `jarvis set animated_in_games true`
- To move or resize it: on the Look page, drag him to any spot in the small picture of your screen, and use the slider "How big he is". By voice: "Jarvis, move the chat bar to the top left", "Jarvis, make yourself smaller", "make yourself normal size". In a terminal: `jarvis set place "top right"` or `"30% 10%"` (from the left and from the top), and `jarvis set size 0.75`.

### His themes

Say **"Jarvis, change into Tenna"**, **"Jarvis, change into Ultron"** or **"Jarvis, change into Jarvis"** to switch themes. A theme changes everything about him, and he remembers it.

| | Tenna | Jarvis | Ultron |
| --- | --- | --- | --- |
| Wake word | "Tenna" or "Hey Tenna" ("Jarvis" still works too) | "Jarvis" or "Hey Jarvis" | "Ultron" or "Hey Ultron" ("Jarvis" still works too) |
| Look | a TV show host from Deltarune, with the text box of the game | an Iron Man style reactor | a robot with red eyes |
| Voice | talking sounds, and you read the answers | words | words, in a deep robot voice |
| Personality | a loud, corny showman | a polite butler | a grand, sarcastic machine |

You can also pick one on the **Themes** page of the app, or run `jarvis set theme jarvis`.

In the Tenna theme he talks in sounds instead of words, and you read his answers (see [His voice](#his-voice)). To use your own, run `jarvis blips ~/Downloads/talking.mp3` (WAV, OGG, MP3, FLAC or Opus). A recording with many sounds in a row is cut into separate ones, so they fit answers of any length. `jarvis blips off` goes back to the built-in sounds. To turn the sounds off: `jarvis set blips false`

Without pictures of his own, he is the drawing made for this project. To use other pictures, put PNG files with a see-through background in a zip file. Then click **Pick pictures...** on the **Themes** page, or run `jarvis sprites ~/Downloads/pictures.zip`. Their names decide when they show: `listening.png`, `thinking.png`, and `talking-1.png`, `talking-2.png` and so on, which take turns. `jarvis sprites off` goes back to the usual ones.

The host and the text box are original drawings made for this project. The letters are the free font VT323. Deltarune and Tenna belong to Toby Fox. This is a fan tribute and contains nothing from the game. Ultron's face is our own drawing too, and his voice is a changed free voice, not the actor's. Ultron and Iron Man belong to Marvel.

It uses Qt, which comes with KDE Plasma. If something is missing, run `sudo pacman -S --needed qt6-declarative layer-shell-qt`.

## Seasons

At Christmas, New Year, Valentine's Day, Easter, Halloween and in every season, his screen and the home page of the app are decorated, he is in the mood for it, and he counts the days. "Tell me a Christmas joke" works too. "Turn off the decorations", or "put up the Halloween decorations" in the middle of summer. The setting is "Seasonal decorations" on the Look page.

## Moving to a new PC

On the Updates page, "Save a backup..." makes one file with his settings, what he remembers, your lists, workspaces, timers, corrections, Tenna pictures, sounds and plugins. "Jarvis, make a backup" puts one in Documents. Install him on the other PC, and press "Load a backup..." there. It works between Linux and Windows. Plugins come along turned off, because they can do anything. "Undo loading" brings back what was there before. Nothing goes online, and the file holds personal things, so keep it to yourself.

## His voice

Ask "Jarvis, what voices do you have?" and then "change your voice to Ryan". The choices are blips, alan, northern, ryan, joe, norman, amy, alba, jenny, host and ultron.

Blips is the usual one: while his Tenna screen is on, he only makes talking sounds and you read his answers. When you can't read them there, such as in gaming mode, with the Jarvis theme or with the screen off, he uses the alan voice. For words all the time, say "change your voice to Alan". To go back, say "talk like Tenna".

 "Talk like a game show host" picks the last one, which suits the Tenna theme. A new voice is downloaded the first time, which can take a minute. After that it works without internet.

## Routines

Say **"Jarvis, get me ready to play"** and he turns on gaming mode and opens Spotify, Discord and Minecraft. Change it, or make your own, by voice:

- "Jarvis, when I say get me ready to play, open Spotify, open Discord, open Terraria and turn on gaming mode"
- "Jarvis, when I say good night, pause the music and close Discord"
- "Jarvis, what routines do I have?" and "Jarvis, delete the good night routine"

Each step is a command you could also say by itself. You can edit them under `[routines]` in `jarvis config`.

You can also have things happen by themselves when a game starts or closes:

- "Jarvis, when I play Terraria, set the volume to 40 and open Spotify"
- "Jarvis, when I close Terraria, set the volume to 70"
- "Jarvis, delete the Terraria settings"

## Plugins

You can teach him new commands with small Python files. They are off until you turn them on on the Routines page.

1. Click "Open the plugins folder", or say "Jarvis, open my plugins". It has an `example.py` to start from.
2. Write a function with the words to listen for above it. What it returns is what he answers.

```python
import random
from jarvis.plugins import command, do

@command("roll (?:a|the) dice")
def roll():
    return f"You rolled a {random.randint(1, 6)}."
```

`(?P<name>.+)` in the words becomes the argument `name`, and `do("open spotify")` gives him any other command. He notices when you save. "What plugins do I have?" lists them, and mistakes are in `jarvis history`.

**A plugin can do anything on your PC that you can. Only use ones you wrote yourself or fully understand.**

## Messages on Discord

- "Say goodbye to Alex", "tell Alex I'm on my way", "message Alex saying good game"
- "Go to Alex and say hello" sends it too. "Go to Alex and type hello" only types it, unless you add "and send it"

Before he sends anything, he checks that the title of Discord's window has the name you said. If it doesn't, he types the message but leaves the sending to you: check the chat, then say "Jarvis, press enter".

## Mute and deafen on Discord

- "Mute me on Discord", "mute my mic", "unmute me"
- "Deafen me", "undeafen me"

This presses Discord's own buttons without leaving your game. It needs Vesktop 1.7 or newer. Vesktop doesn't tell Jarvis whether you are muted, so both "mute me" and "unmute me" press the same button. If you were already muted, "mute me" unmutes you. Listen for Discord's sound, or look at the button when it matters.

This is not the mute key further down, which stops Jarvis himself from listening. "Mute the sound" turns off your PC's sound.

## Volume, music and windows

- "Volume up", "turn the volume down by 20", "set the volume to 40", "mute the sound", "unmute the sound"
- "Pause the music", "resume the music", "skip this song", "previous song"
- "Close Discord", "minimize this window", "maximize Firefox", "move Discord to the left", "fullscreen this"
- "Next desktop", "previous desktop", "show the desktop"

Say "Jarvis, stop" to interrupt him while he is talking.

## When something goes wrong

- "Jarvis, run diagnostics" tests his hearing, voice, brain, microphone, permissions and the programs he needs, and says what is wrong. There is a button for it on the Updates page, and `jarvis check` does it in a terminal. It only looks and changes nothing.
- `jarvis history` shows the last things he heard and answered, and any errors. It stays on your PC, in `~/.local/state/jarvis/history.log`, and includes the words you dictate. To turn it off: `jarvis set history false`
- `jarvis update --undo` goes back to the version from before the last update. If a new version can't start at all, that happens by itself.

## Screenshots, recordings and playtime

- "Take a screenshot", "screenshot this window", "open my screenshots". They go to `Pictures/Screenshots`, in a folder for the game you are playing.
- "Start recording", "start recording with my mic", "stop recording", "open my recordings". They go to `Videos/Recordings`. This records your whole screen and your PC's sound, and needs one more program: `sudo pacman -S gpu-screen-recorder`. Closing Jarvis also stops and saves a recording.
- "How long have I played Terraria?", "what's my most played game?", "what have I played lately?" The times come from Steam's own files, so they only cover Steam games that are installed.
- "How long have I been playing?" tells you about the game that is running.

## In a game

- "Jarvis, open the folder of Geometry Dash", or "open the game folder" while you play it. For Steam games, first letters work too: "open my GD folder".
- "Open my Geometry Dash settings" opens the game's settings in Steam. The settings inside the game are out of his reach.
- "Open my Terraria saves" looks for the save folder. Games can put it anywhere, so he doesn't always find it.
- "Press H", "press control and F5", "press space twice" presses keys in the window you are using.
- Your own commands for one game: "Jarvis, in Terraria, when I say heal me, press H". They only work in that game. They are also on the Games page. Some online games don't allow programs that press keys, so check their rules.
- When a game closes, he says how long you played and how many clips, recordings and screenshots you made. "How was my last session?" and "what did I play today?" work later too. The Games page can turn this off.
- "Show my last clip", "show my Terraria clips from yesterday", then "play the second one". "How many clips did I make this week?" He looks in your Videos folder and in a folder called Medal. If your clips are somewhere else, set the clip folder on the Games page.

## Clips

Say "Jarvis, clip that" and he presses your clip key, so a clipping program such as Medal saves the last moments. He presses F8, which is Medal's usual key. If yours is different:

```
jarvis set clip_key Alt+F10
```

## Is Jarvis slowing my PC down?

When something else keeps your PC busy, such as a render or a game he doesn't know, his brain holds back: it stays off a busy graphics card and uses fewer processor threads. His answer then takes longer. He only looks when the brain is about to load, so checking costs nothing in between. To turn this off: `jarvis set gentle false`

Run `jarvis usage` in another terminal while he is running. It measures for ten seconds and lists what Jarvis, his brain, the graphics card and the busiest programs are using. If it says the brain runs on the processor, click **Fix it** on the Brain page of the app, or run `sudo pacman -S --needed ollama-cuda && sudo systemctl restart ollama`.

## A mute key

In KDE, open System Settings > Keyboard > Shortcuts, choose Add New > Command or Script, and enter `/home/YOUR_USERNAME/.local/bin/jarvis mute`. Then give it a key. Press it once to mute Jarvis and again to unmute. While muted, Jarvis doesn't record anything.

## Can he hear me?

Click **Test him** on the Home page. You say "Hey Jarvis", he makes a sound, and the window tells you what to check if one of them doesn't work. On Windows this also comes by itself after the setup.

On Windows he doesn't react when a friend in a call or a video says his name. For that he keeps the last 40 seconds of what the PC plays in memory, and compares it when he hears his name or an answer. It is never saved or sent anywhere.

## Your own names for apps

Create `~/.config/jarvis/config.toml`. Updates never change this file.

```toml
[aliases]
"music" = "spotify"
"my game" = ["minecraft launcher", "steam"]
```

With a list, Jarvis opens the first one you have installed. Two are already built in: "Discord" opens Vesktop, and "Minecraft" opens Lunar Client, or Prism Launcher if you don't have Lunar.

Jarvis also finds AppImages in `~/Applications`, `~/AppImages`, `~/.local/bin`, `~/Downloads` and `~/Desktop`, as long as they are allowed to run.

## Talking back

By default Jarvis greets you, tells you what it opens, answers questions and tells you about problems. It stays quiet after typing. To change that, add this to `~/.config/jarvis/config.toml`. Jarvis uses it from your next command:

```toml
[voice]
speak = "sometimes"    # "always" also speaks after typing, "never" is silent
name = "Tony"          # what Jarvis calls you
volume = 0.35      # from 0 (silent) to 1 (loudest)
conversation = false     # always wait for "Jarvis"
robotic = 0.5          # from 0 (natural voice) to 1 (very robotic)
words = ["Zorchard"]     # unusual names Jarvis should recognize
```

## For developers

Run the tests with `uv run pytest`.

PDF files are read with [pypdf](https://github.com/py-pdf/pypdf) (BSD license, included in `jarvis/pypdf.whl`).
