# Build More Naval AI Fast with OpenCiv4 on Apple Silicon

The native build compiles only this fork's arm64 game core
(`libCvGameCoreDLL-arm64.dylib`) against `openciv4/gamecore` using the
`ReleaseFast` preprocessor definitions, and drops it into the mod's `Assets/`
folder. Your normal `oc4core` binary then loads it automatically at runtime via
`--mod` or OpenCiv4's **Load a Mod** menu.

## Requirements

- An Apple Silicon Mac, Xcode or its Command Line Tools, CMake 3.28 or newer,
  Ninja, and Python 3.9 or newer.
- A complete Beyond the Sword 3.19 installation (`Assets`, `Warlords`,
  `Beyond the Sword`).
- The installed More Naval AI 2.9.3u mod folder with its full `Assets`
  directory (needed on the first staging run).
- An OpenCiv4 checkout with its `gamecore` submodule and `external/`
  dependencies populated (`pybind11-2.9.2` and native `python27`), built with
  `build/macos/bin/oc4core`.

## Build and stage

On the first run, pass `--mod-from` pointing at your installed More Naval AI
2.9.3u folder so base assets (such as `Pak0.FPK` and `sounds/`) are copied into
`build/openciv4/More Naval AI` before this checkout's `Art`, `Config`, `XML`,
`python`, `PrivateMaps`, `More Naval AI.ini`, and `libCvGameCoreDLL-arm64.dylib`
are layered on top:

```sh
python3 scripts/build_openciv4.py \
  --openciv4 /path/to/openciv4 \
  --mod-from "/path/to/Beyond the Sword/Mods/More Naval AI"
```

On subsequent rebuilds after editing `CvGameCoreDLL/` or Python/XML overlays,
omit `--mod-from` to rebuild the arm64 core and refresh the staged folder in
place:

```sh
python3 scripts/build_openciv4.py --openciv4 /path/to/openciv4
```

The script:
1. Stages LF copies of the live `CvGameCoreDLL` sources under
   `build/openciv4/source/CvGameCoreDLL` and applies `scripts/openciv4/gamecore.patch`.
2. Builds `CvGameCoreDLL_mod` via `<openciv4>/gamecore` into
   `build/openciv4/mod-core/mod/libCvGameCoreDLL-arm64.dylib`.
3. Rewrites the dylib's `libpython2.7.dylib` install name to
   `@rpath/libpython2.7.dylib` so it works with both repo `oc4core` and
   packaged `.app` bundles.
4. Verifies every game-core symbol imported by `oc4core` is exported.
5. Copies `libCvGameCoreDLL-arm64.dylib` and the fork's overlays into
   `build/openciv4/More Naval AI`.

Pass `--lto` to enable link-time optimization on the mod core, or `--mod-dir`
to stage directly into another path (for example,
`~/Documents/My Games/openciv4/Mods/More Naval AI`).

## Run and verify

To expose the staged mod in OpenCiv4's **Load a Mod** menu (and `oc4-mcp`):

```sh
mkdir -p "$HOME/Documents/My Games/openciv4/Mods"
ln -sfn "$PWD/build/openciv4/More Naval AI" \
  "$HOME/Documents/My Games/openciv4/Mods/More Naval AI"
```

Launch directly from the command line:

```sh
/path/to/openciv4/build/macos/bin/oc4core \
  --civ4 "/path/to/Civilization IV Complete/Civ4" \
  --mod "$PWD/build/openciv4/More Naval AI" \
  --menu
```

Headless Erebus autoplay + save/load smoke test (isolated documents folder):

```sh
export OC4_DOCUMENTS="$PWD/build/openciv4/Documents"
engine="/path/to/openciv4/build/macos/bin/oc4core"
mod="$PWD/build/openciv4/More Naval AI"
save="$PWD/build/openciv4/smoke.CivBeyondSwordSave"

"$engine" --civ4 "/path/to/Civilization IV Complete/Civ4" --mod "$mod" \
  --map Erebus --size SMALL --players 4 --seed 7 --turns 30 --save "$save" --no-control
"$engine" --civ4 "/path/to/Civilization IV Complete/Civ4" --mod "$mod" \
  --load "$save" --turns 5 --no-control
```

## Maintaining the port

`scripts/openciv4/gamecore.patch` carries the C++ portability changes applied to
the staged fork sources. No separate `engine.patch` or custom `oc4core` binary
is needed: OpenCiv4 loads `Assets/libCvGameCoreDLL-arm64.dylib` directly from
the mod folder.
