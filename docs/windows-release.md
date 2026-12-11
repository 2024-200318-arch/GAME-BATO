# GAME BA'TO Windows executable

Distribute `dist/GAME BA'TO.exe` as the single Windows release asset. Build on 64-bit Windows with 64-bit Python and the project dependencies.

```powershell
python -m pip install -r PROTOTYPE/requirements.txt PyInstaller==6.22.3
python PROTOTYPE/verify.py
.\build_windows.ps1
```

The build includes the Pygame runtime, its default font, and the assets used by the game. It excludes source recordings, unused map revisions, tests, and personal saves. The owner cleared the game media for redistribution inside the executable. Supply the separately provided Malupiton WAV at `PROTOTYPE/AUDIO/SFX/official/captor_red_alert.wav` for full release builds. The raw recording stays outside source control.

The game saves progress and audio preferences in `%LOCALAPPDATA%\GAME BATO` as `progress.json` and `audio.json`. If you already played from source, launching the updated Python game or launching the executable from the repository's `dist` folder imports existing saves into empty slots. For other installations, copy any existing save files to that directory before the first run. Existing files in the destination stay in place.

The windowed build records launch errors and asset warnings in `%LOCALAPPDATA%\GAME BATO\game-bato.log`. To check portability, copy the executable alone to another folder and run it from there as a regular Windows user. Menu shortcuts, game controls and saves work from that copy. Windows may show a SmartScreen prompt for unsigned builds.

## Bundled software

The executable includes the CPython, PyInstaller, and Pygame license texts under `licenses/` in its embedded archive. The repository's build recipe can rebuild the executable with a replacement Pygame wheel. The following upstream projects provide the original source and license information.

- [CPython source and license](https://github.com/python/cpython) and [Python licenses](https://docs.python.org/3.13/license.html).
- [Pygame 2.6.1 source and LGPL](https://github.com/pygame/pygame/tree/2.6.1), [Pygame Windows dependency build](https://github.com/pygame/pygame/tree/2.6.1/buildconfig), and [GNU FreeFont](https://www.gnu.org/software/freefont/).
- [SDL](https://github.com/libsdl-org/SDL), [SDL_image](https://github.com/libsdl-org/SDL_image), [SDL_mixer](https://github.com/libsdl-org/SDL_mixer), [SDL_ttf](https://github.com/libsdl-org/SDL_ttf), and their dependency sources and notices.
- [PyInstaller license and bundling exception](https://pyinstaller.org/en/stable/license.html).

Attach only the executable when preparing a GitHub Release. Publish after the project owner approves the release.
