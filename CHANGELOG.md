# Changelog

## v11.12

### New options

- *Japanese name* in the Studio, Lively and Wallpaper Engine: shows the name of the eye in Japanese, for example 写輪眼 for the
  Sharingan, above the title or upright at the right or left edge of the screen, in the size you choose. With two eyes each
  name stands on the side of its eye. Off by default.
- The title can be put together: *Title: name*, *Title: second line* and *Title: counter* turn its lines on and off, *Title
  size* makes it smaller or larger, and *Own title*, *Own second line* and *Own text* put your own words in their place.
- Clock: the seconds and the date can be turned off, and it can be made up to four times as large.
- Six character sets. *Hand seals* writes the picture with the twelve signs of the zodiac, the hand seals of a jutsu. *Hiragana*,
  *Runes*, *Blocks* and *Manga dots* (round dots as in print) are drawn like the sets before. With *Own text* the whole
  picture, also every jutsu, is written with a text of yours, for example your name. Without one each eye is written with its
  own Japanese name.
- *Glitch effect* in the Studio, Lively and Wallpaper Engine: turns off the short disturbance of the picture that comes every
  few seconds, when the eye changes, after four quick clicks and with G. On by default, as before.

### RGB keyboard and LED sync

- No longer marked as beta.
- Razer: when the Windows service *Razer Chroma SDK Service* is not running, Synapse takes the colors but does not show
  them. The window of the bridge now says so, and `README-RGB.md` explains what to do.

### Android app and old browsers

- A browser or *Android System WebView* that is too old for the page now gets a message. Before, the screen stayed black.
- The README explains how to install the app where Google's new check of developers refuses it.

## v11.11

### Fixed

- Shisui: a thin red square showed in the middle of the black star, along the joints of its parts.
- Izuna, Obito / Kakashi and Madara's Eternal Mangekyo: a faint red line showed between the arms and the black rim.
- Sasuke's Rinnegan, Urashiki's blue Rinnegan and the Rinne Sharingan: a light line showed between a ring and the tails of the tomoe on it.

## v11.10

### New download

- Lively: `DOJUTSU-STUDIO-Lively-Rename-Fix.zip`, a small program for a problem of Lively on recent versions of Windows 11.
  *Rename* on a desktop icon closed again at once, because the browser in the wallpaper took the keyboard focus with every
  click. With the program, icons can be renamed again, clicks on the wallpaper still work, and one click is enough to type
  in a text field of the Studio. It also ends the selection frame that the desktop draws while something is dragged in
  the Studio. The program is optional; the README also names two ways without it.

### New

- Touch screens: touching with two fingers at the same time casts the jutsu. On Android's home screen this does not open
  the menu that covers the jutsu when one finger is held.

### Fixed

- Android app: after a long press the eye could change while its jutsu was still shown, because the home screen reports a
  tap when the finger is lifted or the menu is closed. The eye now stays until the jutsu is over.
- When another eye is shown during a jutsu, the jutsu now fades out with the eye that cast it. Before, it went on over the
  new eye.
- Lively with *Disk cache* off: the first click after a search in the eye library could land on the wrong row, because the
  note about *Disk cache* appeared at that moment and moved the panel. A search no longer counts as a change.

## v11.9

### Fixed

- Lively and Wallpaper Engine: the lists and the color picker of the Studio closed again before a choice counted, and the
  click could press the option behind them. They now open with one click and stay open until you choose something or click
  elsewhere.
- Lively and Wallpaper Engine: the sliders of the Studio can be dragged. Before, they only followed clicks.
- Lively: the note about *Disk cache* is gone for good once the Studio has seen that its changes survive a restart. Before,
  it came back after *Reset Studio settings*, also with the setting on.
- Lively: the notes about sound and CPU / GPU load no longer appear in the Reactive edition while its first reading is still
  on the way. A note you close stays closed, and closing one no longer hides the others.

## v11.8

### New eyes and jutsu

- Kokushibo (Demon Slayer): three eyes on each side of the face, with the kanji of his rank. His jutsu is Moon
  Breathing: a crescent moon, three sword strokes and a vortex of crescent blades.
- Shukaku, the One-Tail: a golden eye with a black star. Sand Burial: two hands of sand close around the eye and crush it.
- Sung Jinwoo (Solo Leveling): an eye of blue and white light with fire at its corner. Arise: an army of shadows rises
  behind the eye.
- Shiki Ryougi (Kara no Kyoukai): a blue eye with a ring of red light around the pupil, which sees the lines of death.
  Lines of Death: the picture is cut along these lines and falls apart.

### New option

- *Automatic jutsu* in the Studio, Lively and Wallpaper Engine: the eye casts its jutsu by itself, every 30 seconds to
  every 10 minutes. Off by default. It also works while clicks are turned off.
- Auto-evolve waits until a running jutsu has ended.

## v11.7

### Android app

- New: a live wallpaper for Android 8 or newer, `DOJUTSU-STUDIO-Android.apk`, with the same eyes, jutsu and Studio. A tap on
  an empty place of the home screen shows the next eye. The app has no permissions and no internet access, and it draws
  only while the home screen is visible. It is not in the Play Store; the README has the installation steps.

### Phones, tablets and other browsers

- On a phone the Studio opens as a sheet at the bottom, or beside the picture when the phone is held sideways. The eye
  moves into the free part, so changes are visible while the Studio is open.
- The whole eye fits on narrow and portrait screens. Before, its corners were cut off. On a monitor
  with 1080 x 1920 the eye is 10 % smaller than before.
- The characters are smaller on a phone, so the pattern of the eye is easier to see. *Look → Character size* still changes
  them.
- The title no longer touches the *CONFIG* button on narrow screens, the buttons are larger on touch screens, and
  nothing is hidden under a phone's camera or home bar.
- All of this also works while a phone's browser shows the page as a "desktop site". The picture then has no more pixels than
  the screen.
- Full screen: a button next to *CONFIG* and the key F, in the browser and the standalone window. The display stays on
  during full screen.
- The web page can be added to the home screen. It then opens without the browser's bars and also without a connection.
- Lists in the Studio showed only half of their text in Safari.
- Every eye and jutsu is now also tested in Firefox and in WebKit, the engine of Safari.

The picture does not change in Lively and Wallpaper Engine on landscape screens.

### Clicks and taps

- New option *React to clicks and taps* (*Playlist* in the Studio, and in the Lively and Wallpaper Engine panels), on by
  default. When it is off, a click, a tap, a long press or a right-click on the picture does nothing. The eye still
  follows the mouse, and keys, the Studio and automatic changes still work.
- The click order *Single* is now called *No change on click* and stops only that. Before, it also stopped *Auto-evolve when
  idle*, so both together showed the same eye forever. Your setting stays as it is.

### Web gallery

- Below the eyes the page now says what the project is, how to get it on each system, and names every eye.

### Fixed

- The picture could stay black after the browser or the graphics driver had dropped the page's graphics more than once,
  or while the page was hidden. The page now starts again by itself every time.
- After opening a link to a look, one click or Auto-evolve saved the look over your own settings. Now only a change in the
  Studio saves it, as the README says.
- With the Day/Night schedule on, a link to an eye (also from the gallery) showed the scheduled eye instead.
- After a scene or a link with an eye that your playlist does not have, clicks and Auto-evolve no longer changed the eye.
- The key R and *Reload config.json* deleted your favorites, combos and scenes, because the file in the package has none.
  An empty list in the file now leaves yours as they are.
- After a reset, an old second page or window could bring all settings back.
- Turning a phone or resizing the window during a *6s Mobile 9:16 WebM* left the picture squashed.
- In dual-eye mode the title reached under the *CONFIG* button in windows between 600 and 1000 pixels wide.
- Typing the letter C in a list of the Studio closed the Studio.
- J, the arrow keys and the other keys now wake an eye that sleeps.
- *Import JSON* reported success for files without any settings.
- The picture could stay blurry after moving the window to a monitor with another scaling.
- Screen saver: when the main monitor was switched off or unplugged meanwhile, the desktop could be seen on the next one.

### RGB bridge (beta)

- Linux: `start-rgb-bridge.sh` starts the bridge, and Razer devices work through OpenRazer.
- New, off until you give an address: Hyperion and HyperHDR (`--hyperion`), the light behind a TV or monitor, and lamps in
  Home Assistant (`--home-assistant`).
- OpenRazer, Hyperion and Home Assistant were only tested with stand-in programs so far, not with real devices.
- The window of the bridge says why one of these three does not work.
- On Linux and macOS the devices also get their own lighting back when the terminal is closed or the bridge is ended with
  `kill`, and on Windows when you sign out or shut down.
- When giving a WLED device its own state back fails, the bridge tries again and does not forget the state.
- WLED devices that need more than a third of a second to answer now follow the colors.
- OpenRGB: when it found new devices while the bridge connected, the colors went to the wrong devices.
- While OpenRGB did not answer, the other devices stopped too, and `--stop` and `Autostart-Off.bat` did not find the bridge.
- `Autostart-On.bat` and `Autostart-Off.bat` also work in folders with `^` or `%` in the path. A token file given with a relative
  path is now found after the next logon.

## v11.6

### Performance settings

The Studio has a new section *Performance*. Its settings are also in the Lively and Wallpaper Engine panels. All of them
are off or at full quality by default, so the wallpaper looks and runs as before.

- *Resolution* (50 to 100 %): the picture is drawn with fewer pixels and enlarged. The layout stays the same, the
  characters get softer, and at 75 % a frame needs about half the graphics power.
- *Automatic resolution* lowers the resolution only while the graphics card cannot keep up and raises it again afterwards.
  It remembers what each jutsu needed. On integrated graphics at a high resolution, the Nine-Tails ran at 35 to 41 FPS
  before and runs at 55 FPS in the first cast and 60 FPS in the next ones.
- *Calm FPS* draws fewer frames while the mouse has not moved for 2 seconds and no jutsu runs. The next movement brings
  the full rate back at once.
- *Power saver on battery* uses the profile *Power saver* while the PC runs on battery.
- *Performance profile* sets all of this together: *Power saver*, *Balanced* or *Best quality*. Changing a single value in
  the Studio keeps the others and goes back to *Own settings*.
- *FPS limit* goes up to 144 for fast monitors. Before, the panels ended at 60.
- The line *Now* in the Studio shows the frames per second, the time the graphics card needs for a frame and the size at
  which the picture is drawn.

### Studio panel

- The panel was one long page. Now each tab shows one section: *Eyes*, *Playlist*, *Look*, *Jutsu*, *Screen*, *Perf*,
  *More* and *Export*. It opens with the eye library. *Export* is only in the browser and the standalone window.
- Settings that belong to a switch are hidden while the switch is off, and values that a performance profile or the eye's
  own colors decide are dimmed.
- The buttons for `config.json` and the help are in *More*. No setting was removed or renamed in `config.json`.

### Fixed

- A jutsu that was cast in the first seconds after the start could freeze the wallpaper for about 5 seconds while its
  shader was prepared. The eye now keeps moving, and the jutsu starts when it is ready. Changing the eye before that
  cancels it.
- An empty frame next to *FPS limit* in the Studio is gone.
- The eye no longer blinks while a jutsu runs. A double blink together with the light of a jutsu could flash more than
  three times in a second. For the same reason the strands of wind in Sage Art: Rasenshuriken are a little darker.
- The Windows start files and the RGB bridge now say what to do when they are started from inside the ZIP. Before, they
  asked for files or for Python that the extracted ZIP already has.

## v11.5

### Fifteen new jutsu

These eyes shared a jutsu with others until now. Each has its own:

- Sarada casts Ohirume: four black spheres with their own gravity pull the picture in, collapse and burst.
- Shin casts Object Manipulation: his mark appears around the eye, its rays become blades, circle the eye and
  fly to the mouse pointer.
- The Ketsuryugan casts Blood Dragon Ascension: dragons of blood rise from the lower edge and fall apart. Its second jutsu
  is a genjutsu of its own: the view is pulled into a blood vessel where blood cells stream past with the heartbeat, until
  it bursts. Before, it cast the genjutsu of the Sharingan.
- The Jougan casts Dimensional Path: the tunnel of blue strands that Boruto sees, with a bright thread that marks the way.
- Ranmaru casts Chakra Ghosts: red dust in which figures made of a blue chakra network vanish and appear elsewhere.
- Shion casts Shrine Seal: the oval seal of the shrine with its four lights holds back the dark smoke around it.
- Kogan casts Clairvoyance, a design of this project: a ring with a scale opens around the eye, and a far landscape comes
  closer in two steps.
- Sasuke's six-tomoe Rinnegan casts Amenotejikara: the eye and his sword change places three times, then the sword,
  with lightning running along the blade, cuts through the picture. It also casts Chibaku Tensei and Susanoo.
- Momoshiki absorbs ninjutsu: fire, lightning and water are pulled into the iris and break out again many times as large.
- Urashiki throws his fishing line at a person and pulls the chakra out of the body.
- Orochimaru casts Eight Branches: eight white serpents with spiked crowns rise around the eye, open their
  jaws and strike.
- The Tenseigan casts Golden Wheel Reincarnation Explosion: a blade of golden light cuts the moon in half. Truth-Seeking
  Balls stay its second jutsu.
- Kaguya's Rinne-Sharingan casts Amenominaka as its second jutsu: the world around the eye changes to lava, ice, desert
  and a sea of acid.
- The snake sage casts White Rage, Kabuto's jutsu: a white dragon winds around the eye and lets go of a dark ball, which
  grows spines and bursts into light that turns the picture into its negative. Before, it cast the jutsu of the toad sage.

Some eyes cast a jutsu that is not theirs. This is corrected: the Jougan and Ranmaru no longer cast Byakugan, Orochimaru
no longer Sage Mode, Momoshiki and Urashiki no longer Shinra Tensei, Kaguya no longer Tsukuyomi and Sasuke's Rinnegan no
longer Amaterasu. In Izanami the white of the blind iris no longer runs over the lower lid.

Truth-Seeking Balls (Hagoromo, Six Paths, Tenseigan) is drawn anew: nine black spheres that mirror the eye orbit it. Two
of them become the sage's staff. When the staff strikes the ground, the others shoot through the eye as lances, and what
they touch turns to dust and grows back.

Three more are drawn anew. In the Tailed Beast Bomb (Nine-Tails, Six Paths) the view draws back from the eye until it is an
eye of the Nine-Tails, who crouches in the dark with its head low between its shoulders and its nine tails behind it. It
stares, bares its teeth, gathers the ball in its open mouth and fires it at the viewer; the blast burns away until the
eye is back. With two eyes on screen they become both of its eyes. The toad sage no longer only gathers natural energy: a
Rasenshuriken forms over the eye, comes down on it and opens into a sphere of wind full of needles.
In Susanoo ribs of chakra close around the eye, then the view draws back: the eye sits in the chest of a skeleton. Chakra
climbs up the bones and turns them into the armored giant with the face of a tengu, a crown of flames and wings. It cuts
the picture in two and burns away. Its color and its weapons belong to the eye's owner: a burning sword and a round mirror
for Itachi, a sword and black flames for Sasuke, two swords for Madara, a lance for Shisui.

The Hyuga Byakugan now casts its 360-degree vision first and Kaiten second. The dark notch above the eye, which stood for
the blind spot of the Byakugan, is gone from the 360-degree vision. *Signature Jutsu type* lists Eight Trigrams Palm
Rotation with the name Kaiten.

In Amaterasu and Getsuga Tensho the flames had a seam, a short straight line to the left of the middle. It is closed.

All of the new jutsu are also in *Signature Jutsu type* in the Studio, Lively and Wallpaper Engine. Jutsu that are
not named here look the same, and those drawn in characters need less graphics power than before.

### Studio

- *Copy link to this look* (section *Export*, browser and standalone window) copies a link that opens the web page with the
  eye and the look on screen. Opening such a link does not change your own settings.
- New URL parameters: `look`, `main`, `hot`, `hudpos` and `clockpos`. The README lists all of them.

### Gallery

- Every eye is shown with a picture.
- Links to the gallery and to the Studio show a picture, a title and a description in chats and on social networks.

### Screen saver

- New option *Show the eye on every monitor* in the screen saver's *Settings* window, off by default. When it is off, the
  eye is on the main monitor and the others are black, as before.

### Performance

Measured on an Intel UHD graphics chip at 1920 x 1080. The pictures are the same as before, apart from single pixels at
the edges of a few characters.

- Amaterasu needs about 45 % less graphics power, Byakugan 60 % and Kaiten 50 %: their shapes are worked out once per
  character instead of once per pixel. They also start about twice as fast the first time.
- The red moon needs 35 % less and the embers 25 % less. Tsukuyomi, Chakra Ghosts and Dimensional Path need 20 to 30 %
  less, five other jutsu about 10 to 20 %.
- The new Susanoo needs about 9 ms per frame on that chip, twice as much as the old one and less than the Nine-Tails.
- With two different eyes the first picture appears about a third earlier, because their shaders compile side by side.

## v11.4

### Dual-eye mode

Dual-eye mode is no longer marked as beta.

- The right eye changes with the same morph as the left one. Before, it switched at once, and in mirror mode the new
  pattern appeared at the end of the left eye's morph.
- The wave of a click starts where you click. Before, it started beside the eyes.
- The right eye casts its own jutsu, in its own colors: hold the left button on the eye that should cast. J and *Cast
  Jutsu* let the two eyes take turns. Izanagi and Izanami blind only the eye that casts them.
- On a portrait screen the two eyes are one above the other and almost twice as large.
- *Right eye* in the Lively and Wallpaper Engine panels lists every eye.
- The eyes follow the pointer together. Before, they looked cross-eyed while the pointer was between them. An eye still
  looks straight at a pointer that is on it, and narrows when the pointer comes close.
- Turning the mode on or off closes the eyes, changes the layout behind the lids and opens them again. Before, the
  picture jumped and could stop for a moment while the second eye was prepared.
- Both eyes are whole at every *Dual-eye spacing*: they get smaller when they are very close together or close to the
  edges. Before, they cut each other off in the middle or left the screen. Eyes above 100 % size move apart.
- When both eyes change, their morphs start together.
- With *Dual-eye independent click*, the right eye continues from its place in the playlist, *Single* click mode keeps
  it as it is, and *Auto-evolve when idle* changes the two eyes in turn.
- Izanagi ends when the eye that cast it is no longer shown.
- Kotoamatsukami and Izanami are centered on the two eyes. The dark halo of the red moon follows each eye.
- New option *Dual-eye combo click*, off by default: a click changes both eyes to the next combo, in the order of the
  click mode. ← / → and *Auto-evolve when idle* go through the combos too. With *Dual-eye independent click* on, each
  half still changes its own eye.
- *Add this combo* in the Studio keeps the two eyes on show as a combo of your own. Your combos are saved, are part of
  `config.json` (`dualPairs`) and come after the built-in ones when you click.
- The title names both eyes, each in its own color.
- A click after a combo whose left eye is not in the playlist goes back to the playlist. Before, the left eye no longer
  changed.
- Scripting: `castJutsu('left')` and `castJutsu('right')`; the `jutsuCast` event has a `side`.

### Audio reaction

Audio reaction is no longer marked as beta.

- It works at any volume. Levels are measured against the loudest ones of the last seconds. Before, a fixed limit was
  used: quiet music gave no beats, and in Wallpaper Engine even loud music gave few.
- A beat is a quick rise of the bass. A steady loud bass no longer gives a beat three times a second, and voices give
  none.
- Voices and melody drive the flames, bass the spin, the glow and the shock waves.
- New option *Audio sensitivity* (25 to 200 %) in the Studio, Wallpaper Engine and the Lively Reactive edition.
- The Studio shows below this option whether sound arrives, with one bar for the bass and one for voices and melody.
- The levels rise and fall smoothly at every frame rate, also when the option is turned off.
- The effect ends when the sound ends, also when the host keeps sending its last reading.
- The shock waves of beats are at least 0.7 s apart and no longer cut off the wave of a click. With reduced motion or
  while the eye sleeps there are none.
- Browser microphone: speech filters are off, so music comes through, and a microphone that is unplugged turns itself
  off. In a browser, a message says that the microphone has to be turned on too.

### CPU / GPU reaction

CPU / GPU reaction is no longer marked as beta.

- The effect rises and falls slowly. Before, it jumped with every reading, and Lively sends one only every few seconds.
- Only load above the usual level counts, for the CPU and the GPU separately, because drawing the wallpaper is part of the
  GPU load. A single busy reading does not count.
- The effect ends when the readings stop. A broken reading is ignored; before, it could stop the pattern until a restart.

### RGB sync (beta)

- The bridge comes in its own package with its own copy of Python, `DOJUTSU-STUDIO-RGB-Bridge.zip`. Nothing needs to be
  installed. `Autostart-On.bat` starts it with Windows, without a window; `Autostart-Off.bat` undoes this.
- The devices get their own lighting back when the wallpaper pauses or closes, or when the sync is turned off. Before,
  OpenRGB and WLED devices kept the last color, and Razer and SteelSeries devices kept it for about 15 seconds.
- The Studio shows below the option whether the bridge runs and whether a program takes the colors.
- New option *RGB brightness* (10 to 100 %) in the Studio, Lively and Wallpaper Engine.
- OpenRGB, Synapse and SteelSeries GG can be opened and closed in any order. Before, the bridge stopped looking once it
  had found one.
- Razer keyboards and mice show the two eyes on their two halves.
- With one wallpaper on each screen, the one you clicked last sets the colors. Before, the colors jumped between the two.
- The LEDs flash at most three times per second, and less strongly with reduced motion.
- While the eyes sleep in dual-eye mode, both keep their own color.
- The sync no longer stops for a few seconds when the computer is busy.
- A slow device no longer delays the others, and a selection in the console window no longer stops the lights.
- In the standalone window and the screen saver the LEDs follow without pauses. Before, the browser discarded the
  bridge's answers there, so the page sent a color only every few seconds.

### Clicks and jutsu

- Fast clicks no longer stop the picture while the shader of the next eye is compiled: the eye on screen stays until it is
  ready. The first time an eye or a jutsu is shown on a computer, the graphics driver can still pause the picture for 0.1
  to 0.3 s.
- *Random* click mode always shows another eye. Before, a click sometimes changed nothing when the playlist was short.
- Jutsu that follow the gaze, such as Amaterasu, keep their place when the size of the screen changes and in the 4K
  desktop PNG.

## v11.3

### Eyes

- Fourteen eyes are drawn again with shapes closer to the anime.
  - Obito / Kakashi: three blades that bend into hooks along the outer ring.
  - Madara: three rings joined by a circle.
  - Madara's Eternal Mangekyo: Madara's rings with three short bars out to the rim.
  - Izuna: three broad blades from a large black center, with a red dot in the middle.
  - Shisui: a four-pointed star around a square, with a red center and a black pupil.
  - Fugaku: three curved arms from a ring around the pupil, each with a dot beside it.
  - Shin: three triangle points around a large black center.
  - Sarada: eight points on the outer half of the iris around the pupil.
  - Naka: three curved red blades around a red center on a black iris.
  - Baru: a red triangle with a black outline and three red rounded lobes on a black iris.
  - Rai: three curved red blades, split by thin seams, around a red center on a black iris.
  - Senrigan: a light blue iris, white in the middle, with a dark crescent along one side.
  - Ketsuryugan: the glow around the slit pupil is softer and the edge of the iris is darker.
  - Geass: the red bird-shaped sigil.
- Indra and the other red Mangekyo above have a deeper red iris with a dimmer center, like Itachi's since v11.1.
- Madara's Eternal Mangekyo has a white sclera instead of a black one, like Sasuke's.

### Previews

- The Geass image in the README shows the new sigil.
- The README preview and the Lively preview show the new Shisui pattern. Only Shisui's frames changed; the rest
  of both previews is unchanged.

## v11.2

### Studio

- Text export: *ASCII Text .txt*, *ASCII Color .html* and *ASCII ANSI .ans* in *Capture & Export* save the frame on
  screen as characters. Each character cell is matched against the glyphs of the current character set, so the text
  shows what the screen shows, a running jutsu and the background included. The HTML keeps each glyph's color; the
  ANSI file uses 24-bit color codes for terminals. The plain text has no color, so it picks each character by the
  brightness of the glyph on screen, from ` .:-=+*#%@`: a red iris and its dark pattern stay apart from the white
  around them. A blink caught mid-way is left out, so the eye is open. Scripts can call
  `DOJUTSU.exportAscii(format)`.
- *Text width* and *Text framing* set the size of the text export: the screen's width or 160 to 40 characters, the
  whole screen or the eye cropped close as 16:9, a 3:1 banner or a square. A smaller size draws the frame again at
  that size, so the eye is drawn with fewer characters instead of losing characters from the full-size text.

## v11.1

### Eyes

- Six eyes are drawn again with shapes closer to the anime: Itachi, Sasuke, Shisui and Naori (Mangekyo Sharingan),
  Sasuke's Eternal Mangekyo and the Nine-Tails.
  - Itachi: three curved blades around a red center with a dark pupil.
  - Sasuke: a six-pointed star made of three long petals.
  - Shisui: four curved blades.
  - Naori: three round petals.
  - Sasuke's Eternal Mangekyo: Sasuke's star with a three-pointed shape in the middle.
  - Nine-Tails: a slit pupil that is pointed at both ends.
- Sasuke's Eternal Mangekyo has a white sclera instead of a black one.
- The red center of Itachi's eye narrows when the mouse pointer comes close, like the pupils of the other eyes.

### Jutsu

- Tsukuyomi shows the whole pattern of the eye pale, also when its blades are wide like Itachi's new ones. Before,
  the red sky showed through parts of the blades.
- The light reflection on the eye fades out during Tsukuyomi. In the negative image it showed as a dark spot on the
  pale pattern.

### RGB bridge

- On Windows the bridge no longer refuses requests when many arrive at the same moment.

### Previews

- The Lively thumbnail and preview, the Wallpaper Engine Workshop preview, the demo video, the still images and the
  README images show the new eyes.
- The Lively thumbnail and the Amaterasu and Unlimited Void clips in the README are sharper, at the same size as
  before. The Unlimited Void clip no longer turns into the Nine-Tails' eye at the end.
- In the demo video and the Lively preview, Gojo's Unlimited Void runs to its end before the eye changes to the
  Nine-Tails. The demo is now 29.5 seconds long.

## v11: first public release

Packages on the Releases page: `DOJUTSU-STUDIO-Lively.zip`, `DOJUTSU-STUDIO-Lively-Reactive.zip`,
`DOJUTSU-STUDIO-WallpaperEngine.zip`, `DOJUTSU-STUDIO-Windows.zip` and `SHA256SUMS.txt`, plus a demo video and still
images.

### Eyes and jutsu

- Animated eyes from Naruto, Boruto and other series, drawn live in ASCII characters with WebGL2. Each eye has its own
  pattern, colors and movement; a click moves to the next eye in the playlist with a short morph.
- Each eye casts its own jutsu in turn, for example Itachi casts Tsukuyomi, Amaterasu and Susanoo, and the eyes from
  other series cast their own techniques (Unlimited Void, Malevolent Shrine, Geass, Getsuga Tensho and others).
  *Signature Jutsu type* picks one jutsu for every eye instead.
- Hold the left mouse button or a finger for half a second, press J, or use *Cast Jutsu* in the Studio. Right-click
  is an extra option in the browser and the standalone window, off by default; Lively and Wallpaper Engine keep
  right-click for the desktop menu. Amaterasu and Kamui happen where the
  mouse pointer is.
- Each jutsu has a build-up, a peak and an end, and returns to the normal image without a jump. Jutsu are compiled in
  the background for the eye on screen.
- 60 FPS by default; the FPS limit goes down to 15 to save power. Every jutsu was measured on Intel UHD integrated
  graphics at 1920x1080.

### Studio panel

- A settings panel inside the wallpaper, opened with the *CONFIG* button in the top-right corner (or C): playlists,
  presets, search, favorites, saved scenes, and import / export of `config.json`. It uses the same option names as the
  Lively and Wallpaper Engine panels.
- *Jump to* tabs, ▲ ▼ page buttons and a scroll rail for the playlist, so the panel works with clicks alone; it can
  also be dragged.
- Checkboxes, sliders, lists and scrollbars take the eye's color.
- Options: each eye's own colors, color themes or two custom colors; two different eyes side by side with combo
  presets; backgrounds; eye movement styles; character sets and a manga filter; a 24-hour or 12-hour clock; title and
  clock positions; how visible the CONFIG button is; a day eye and a night eye; a sleep mode that drops to 12 FPS
  while the mouse is idle; an OLED care mode (a slow pixel shift and a dimmer title and clock); sound effects; 4K PNG
  and WebM capture in the browser and the standalone window.
- A *Jutsu* switch turns jutsu on or off. Options that belong to a switch (Dual-eye mode, Jutsu) only show while it is
  on.
- In Lively and Wallpaper Engine, which block downloads and the microphone, the capture buttons, the config.json export
  and the microphone button are hidden.
- Keyboard shortcuts work on any keyboard layout and are ignored while typing in a text field.
- Dual-eye mode, audio reaction and CPU / GPU reaction are marked as beta: they work, and later versions will improve
  them.
- Accessibility: every control has a name for screen readers, the library, playlist and gallery work with the
  keyboard, and with "reduce motion" on in the system, flashes, shake and lightning are much weaker.

### Lively Wallpaper

Tested with Lively 2.2.1 on Windows 11.

- Two editions. The standard edition receives the playing track and pause events and uses no extra CPU. The Reactive
  edition also receives system audio and CPU / GPU load; Lively's audio capture and hardware monitor then run for as
  long as the wallpaper is shown (about one CPU core).
- The main options are in Lively's Customise panel, with a *Reset Studio settings* button.
- The Lively panel and the Studio share the same settings; the most recent change wins. When Lively's Disk cache is
  off, the Studio explains how to keep its changes after a restart.

### Wallpaper Engine

Tested with Wallpaper Engine 2.9.72.

- The main options are in Wallpaper Engine's properties panel; audio reaction uses Wallpaper Engine's audio feed, and
  its global FPS setting is respected as an upper limit.
- Wallpaper Engine passes only the mouse to wallpapers, so jutsu are cast with a long press and the Studio panel
  scrolls with its tabs, buttons and rail.
- Square animated Workshop preview recorded from the wallpaper: 25 fps, with a loop that starts over without a jump.

### Windows screen saver and standalone window

Tested on Windows 11.

- `Install-ScreenSaver.bat` installs the screen saver and keeps your wait time; `--uninstall` removes it.
- The browser behind the screen saver receives no input: any key, click, wheel or touch ends the screen saver at once,
  also when it is password-protected. Other monitors are covered in black.
- The screen saver and `Launch-Dojutsu-Studio.bat` share the Studio settings.
- Graphics card choice for computers with integrated and dedicated graphics: *Settings* in the screen saver dialog, or
  `--gpu high`, `--gpu low` or `--gpu auto` for the launcher.
- Chrome and Edge are found in their usual install locations, including per-user installs.
- `build-scr.bat` builds the `.scr` from source with the C# compiler included with Windows.

### RGB keyboard and LED sync (optional)

- A local bridge sends the eye colors to OpenRGB, Razer Chroma, SteelSeries GG (GameSense) or WLED. In dual-eye mode
  the left and right halves of the keyboard show the two eyes; jutsu and clicks flash the LEDs. RGB sync is marked as
  beta.
- SteelSeries GG: keyboards with per-key RGB show the two eyes on the left and right halves; mice, headsets, mousepads
  and zoned keyboards show the main color. The bridge removes itself from GG when it stops.
- It listens on `127.0.0.1` only and accepts colors only from the wallpaper itself.

### Privacy and security

- Nothing is sent over the network. A Content-Security-Policy blocks every external address; the only network access
  is the optional RGB bridge on `127.0.0.1`.
- Settings stay in the browser storage on your PC. The microphone, the playing track and system data are only used in
  memory.
- Release packages are built by GitHub Actions from the tagged source, with `SHA256SUMS.txt` and a signed build
  provenance attestation. Security problems can be reported privately (see SECURITY.md).

### Repository

- README, CONTRIBUTING, CODE_OF_CONDUCT and SECURITY, issue forms, a pull request template, CI with the full test
  suite, a release workflow, Dependabot updates and a web gallery on GitHub Pages.
- Everything is generated from `dojutsu-studio/index.html` by `scripts/build.py`, and `scripts/verify_all.py` checks
  the packages and runs the tests in Chrome.
- Released under the GNU General Public License v3.0 or any later version.
