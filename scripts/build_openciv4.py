#!/usr/bin/env python3
"""Build the More Naval AI Fast native arm64 game core for OpenCiv4."""

import argparse
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile


REPO = Path(__file__).resolve().parents[1]
PORT = REPO / "scripts/openciv4"
OUTPUT = REPO / "build/openciv4"
CORE_FILENAME = "libCvGameCoreDLL-arm64.dylib"


def run(*command, **kwargs):
    return subprocess.run(command, check=True, **kwargs)


def find_tool(name, *fallbacks):
    found = shutil.which(name)
    if found:
        return Path(found)
    for candidate in fallbacks:
        path = Path(candidate)
        if path.is_file():
            return path
    raise ValueError(f"{name} is required (install via Homebrew or place on PATH).")


def apply_patch(tree, name):
    run("patch", "-p1", "-F", "0", "-t", "-i", PORT / name, cwd=tree)


def sync(source, destination, *options):
    destination.mkdir(parents=True, exist_ok=True)
    run("rsync", "-a", *options, f"{source}/", f"{destination}/")


def stage_gamecore_sources():
    """Create LF copies of live CvGameCoreDLL sources with portability patch applied."""
    with tempfile.TemporaryDirectory(prefix="stage-core-", dir=OUTPUT) as directory:
        stage = Path(directory)
        gamecore = stage / "CvGameCoreDLL"
        gamecore.mkdir()
        for source in (REPO / "CvGameCoreDLL").iterdir():
            if source.is_file() and source.suffix.lower() in {".cpp", ".h", ".hpp", ".inc", ".inl"}:
                gamecore.joinpath(source.name).write_bytes(source.read_bytes().replace(b"\r\n", b"\n"))
        apply_patch(stage, "gamecore.patch")
        sync(gamecore, OUTPUT / "source/CvGameCoreDLL", "--checksum", "--delete")


def release_defines():
    batch = (REPO / "CvGameCoreDLL/build-releasefast-manual.bat").read_bytes()
    match = re.search(rb"(?m)^set DEFINES=(.+)", batch)
    if not match:
        raise ValueError("Could not find the ReleaseFast compiler definitions.")
    flags = re.findall(rb"/D(LOG_AI|MNAI_[A-Z0-9_]+)\b", match[1])
    return ";".join(flag.decode("ascii") for flag in flags)


def normalize_python_install_name(dylib):
    """Point libpython2.7 at @rpath so both repo oc4core and packaged .app bundles work."""
    out = subprocess.check_output(["otool", "-L", str(dylib)], text=True)
    for line in out.splitlines()[1:]:
        dep = line.strip().split(" ", 1)[0]
        if dep.endswith("libpython2.7.dylib") and dep != "@rpath/libpython2.7.dylib":
            run("install_name_tool", "-change", dep, "@rpath/libpython2.7.dylib", str(dylib))
            break


def verify_exports(oc4core_bin, dylib):
    """Verify every game-core symbol imported by oc4core is exported by the mod dylib."""
    if not oc4core_bin.is_file():
        return
    vanilla_core = oc4core_bin.parent.parent / "gamecore" / CORE_FILENAME
    if not vanilla_core.is_file():
        return
    core_exports = set(
        subprocess.check_output(["nm", "-gU", "--defined-only", "-j", str(vanilla_core)], text=True).splitlines()
    )
    exe_imports = set(
        subprocess.check_output(["nm", "-u", "-j", str(oc4core_bin)], text=True).splitlines()
    )
    needed = exe_imports & core_exports
    mod_exports = set(
        subprocess.check_output(["nm", "-gU", "--defined-only", "-j", str(dylib)], text=True).splitlines()
    )
    missing = sorted(needed - mod_exports)
    if missing:
        preview = "\n  ".join(missing[:20])
        raise ValueError(f"{dylib} is missing {len(missing)} symbol(s) required by {oc4core_bin}:\n  {preview}")
    print(f"Verified all {len(needed)} game-core symbols required by {oc4core_bin.name}.")


def build_mod_core(checkout, python_dir, lto):
    cmake = find_tool("cmake", "/opt/homebrew/bin/cmake", "/usr/local/bin/cmake")
    ninja = find_tool(
        "ninja",
        "/opt/homebrew/bin/ninja",
        "/usr/local/bin/ninja",
        checkout / "external/ninja/bin/ninja",
    )
    sdk = subprocess.check_output(["xcrun", "--sdk", "macosx", "--show-sdk-path"], text=True).strip()
    source = OUTPUT / "source/CvGameCoreDLL"
    build_dir = OUTPUT / "mod-core"
    resolved_python = python_dir or (checkout / "external/python27")
    pybind11_dir = checkout / "external/pybind11-2.9.2"

    options = [
        f"-DCMAKE_MAKE_PROGRAM={ninja}",
        "-DCMAKE_BUILD_TYPE=Release",
        "-DCMAKE_OSX_ARCHITECTURES=arm64",
        f"-DCMAKE_OSX_SYSROOT={sdk}",
        f"-DOC4_LTO={'ON' if lto else 'OFF'}",
        f"-DOC4_PYTHON27_DIR={resolved_python}",
        f"-DOC4_PYBIND11_DIR={pybind11_dir}",
        f"-DOC4_MOD_SOURCE_DIR={source}",
        f"-DOC4_MOD_DEFINITIONS={release_defines()}",
    ]

    run(cmake, "-S", checkout / "gamecore", "-B", build_dir, "-G", "Ninja", *options)
    parallel = os.environ.get("CMAKE_BUILD_PARALLEL_LEVEL") or str(os.cpu_count() or 1)
    run(cmake, "--build", build_dir, "--target", "CvGameCoreDLL_mod", "--parallel", parallel)

    dylib = build_dir / "mod" / CORE_FILENAME
    normalize_python_install_name(dylib)
    return dylib


def overlay_mod_files(mod_dir, dylib):
    excludes = ("--exclude=*.dll*", "--exclude=*.exe", "--exclude=*.pyc", "--exclude=*.pyo", "--exclude=*.bak")
    for layer in ("Art", "Config", "XML", "python"):
        sync(REPO / layer, mod_dir / "Assets" / layer, *excludes)
    sync(REPO / "PrivateMaps", mod_dir / "PrivateMaps", *excludes)
    shutil.copy2(REPO / "More Naval AI.ini", mod_dir / "More Naval AI.ini")
    shutil.copy2(PORT / "CvAltRoot.py", mod_dir / "Assets/python/CvAltRoot.py")
    shutil.copy2(dylib, mod_dir / "Assets" / CORE_FILENAME)


def stage_mod(source, dylib, destination):
    excludes = ("--exclude=*.dll*", "--exclude=*.exe", "--exclude=*.pyc", "--exclude=*.pyo", "--exclude=*.bak")
    if source is not None:
        sync(source, destination, "--delete", *excludes)
    elif not (destination / "Assets/XML").is_dir():
        raise ValueError(f"{destination} has no staged base Assets/XML yet; pass --mod-from <installed MNAI folder>.")
    overlay_mod_files(destination, dylib)

    profile = OUTPUT / "Documents/My Games/Beyond the Sword"
    for folder in ("single/auto", "multi", "WorldBuilder"):
        (profile / "Saves" / folder).mkdir(parents=True, exist_ok=True)
    ini = profile / "CivilizationIV.ini"
    if not ini.exists():
        ini.write_text("[CONFIG]\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--openciv4", type=Path, required=True, help="OpenCiv4 checkout with gamecore and external/")
    parser.add_argument("--python27-dir", type=Path, help="Python 2.7 shared-library prefix (defaults to <openciv4>/external/python27)")
    parser.add_argument("--mod-from", type=Path, help="installed More Naval AI folder containing base Assets")
    parser.add_argument(
        "--mod-dir",
        type=Path,
        default=OUTPUT / "More Naval AI",
        help="destination mod folder to stage/update (defaults to build/openciv4/More Naval AI)",
    )
    parser.add_argument("--lto", action="store_true", help="enable link-time optimization on the mod core")
    parser.add_argument("--skip-stage", action="store_true", help="only build libCvGameCoreDLL-arm64.dylib")
    args = parser.parse_args()

    if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        parser.error("Run this build on Apple Silicon in a native arm64 shell.")

    checkout = args.openciv4.expanduser().resolve()
    if not (checkout / "gamecore/CMakeLists.txt").is_file() or not (checkout / "external").is_dir():
        parser.error(f"OpenCiv4 gamecore or external/ dependencies are missing under {checkout}.")

    mod_dir = args.mod_dir.expanduser().resolve()
    mod_from = None
    if args.mod_from:
        mod_from = args.mod_from.expanduser().resolve()
        if not (mod_from / "Assets/XML").is_dir() or mod_from == mod_dir:
            parser.error("--mod-from must be an installed mod folder with Assets/XML distinct from --mod-dir.")

    OUTPUT.mkdir(parents=True, exist_ok=True)
    try:
        stage_gamecore_sources()
        dylib = build_mod_core(
            checkout,
            args.python27_dir.expanduser().resolve() if args.python27_dir else None,
            args.lto,
        )
        verify_exports(checkout / "build/macos/bin/oc4core", dylib)
        if not args.skip_stage:
            stage_mod(mod_from, dylib, mod_dir)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"OpenCiv4 mod core build failed: {error}\n")

    print(f"Mod game core: {dylib}")
    if not args.skip_stage:
        print(f"Staged mod:    {mod_dir}")
        print(f"Run with:      {checkout / 'build/macos/bin/oc4core'} --mod \"{mod_dir}\" --menu")


if __name__ == "__main__":
    main()
