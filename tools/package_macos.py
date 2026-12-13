#!/usr/bin/env python3
"""Make the macOS build's Vecto.app self-contained and optionally install it.

The build-tree bundle loads OCIO, OIIO and the Vulkan loader through absolute
rpaths into the SDK cache and keeps its helper processes beside it in the build
directory. This copies the bundle, adds the helpers (which the app finds next to
its own executable) and the SDK dylibs, rewrites every rpath to bundle-relative
ones, verifies that each @rpath dependency resolves inside the bundle, and signs
the result ad hoc.

  python3 tools/package_macos.py --build-dir <build> [--output dist/Vecto.app]
                                 [--install ~/Applications]
"""
import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

HELPERS = ("vecto-preview-worker", "vecto-output-verify", "vecto-depth-worker")
SDK_LIBRARIES = {  # SDK cache receipt directory -> dylib install names to bundle
    "installed/image/oiio-3.1.17.0-macos-arm64-shared-release":
        ("libOpenImageIO.3.1.dylib", "libOpenImageIO_Util.3.1.dylib"),
    "installed/color/ocio-2.5.2-macos-arm64-shared-release": ("libOpenColorIO.2.5.dylib",),
}


def run(*arguments, capture=False):
    result = subprocess.run(arguments, check=True, capture_output=capture, text=True)
    return result.stdout if capture else None


def is_macho(path):
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as handle:
        return handle.read(4) in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")


def rpaths(path):
    lines = run("otool", "-l", str(path), capture=True).splitlines()
    found = []
    for index, line in enumerate(lines):
        if line.strip() == "cmd LC_RPATH":
            found.append(lines[index + 2].split()[1])
    return found


def dependencies(path):
    lines = run("otool", "-L", str(path), capture=True).splitlines()[1:]
    names = [line.split()[0] for line in lines if line.strip()]
    identity = run("otool", "-D", str(path), capture=True).splitlines()[1:]
    return [name for name in names if name not in identity]


def is_executable(path):
    header = run("otool", "-hv", str(path), capture=True)
    return " EXECUTE " in header


def wanted_rpaths(path, contents):
    # Executables find the SDK dylibs in Frameworks and the FFmpeg ones beside them;
    # dylibs keep their own @loader_path-relative entries (some lack header room).
    if is_executable(path):
        return ["@executable_path/../Frameworks", "@loader_path"]
    return ["@loader_path"]


def relocate(path, contents):
    current = rpaths(path)
    wanted = wanted_rpaths(path, contents)
    arguments = []
    for entry in dict.fromkeys(current):  # absolute build/SDK paths never ship
        if entry.startswith("/") or (entry not in wanted and not entry.startswith("@")):
            arguments += ["-delete_rpath", entry]
    for entry in wanted:
        if entry not in current:
            arguments += ["-add_rpath", entry]
    if arguments:
        run("install_name_tool", *arguments, str(path))


def resolve(name, path, contents):
    if not name.startswith("@rpath/"):
        return name.startswith(("/System/", "/usr/lib/")) or (
            name.startswith(("@loader_path/", "@executable_path/")))
    relative = name.removeprefix("@rpath/")
    for entry in rpaths(path):
        base = (entry.replace("@executable_path", str(contents / "MacOS"))
                     .replace("@loader_path", str(path.parent)))
        if Path(base, relative).exists():
            return True
    return False


def package(build_dir, output):
    source = build_dir / "Vecto.app"
    if not (source / "Contents/MacOS/Vecto").is_file():
        raise SystemExit(f"{source} has not been built")
    cache = Path(os.environ["VECTO_SDK_CACHE"]) if os.environ.get("VECTO_SDK_CACHE") else None
    if not cache or not cache.is_dir():
        raise SystemExit("Set VECTO_SDK_CACHE to the SDK cache the build used")
    output.parent.mkdir(parents=True, exist_ok=True)
    run("ditto", str(source), str(output))
    contents = output / "Contents"
    # Code signing allows only code in Contents/MacOS; the notices are resources.
    notices = contents / "MacOS/licenses"
    if notices.is_dir():
        (contents / "Resources").mkdir(exist_ok=True)
        notices.rename(contents / "Resources/licenses")
    for helper in HELPERS:
        if (build_dir / helper).is_file():
            shutil.copy2(build_dir / helper, contents / "MacOS" / helper)
    frameworks = contents / "Frameworks"
    frameworks.mkdir(exist_ok=True)
    for receipt_dir, names in SDK_LIBRARIES.items():
        for name in names:
            library = cache / receipt_dir / "lib" / name
            shutil.copy2(library.resolve(), frameworks / name)
            (frameworks / name).chmod(0o755)
    binaries = [path for path in contents.rglob("*") if is_macho(path)]
    for binary in binaries:
        relocate(binary, contents)
    missing = [f"{binary.relative_to(output)} -> {name}" for binary in binaries
               for name in dependencies(binary) if not resolve(name, binary, contents)]
    if missing:
        raise SystemExit("Unresolved dependencies in the bundle:\n  " + "\n  ".join(missing))
    # install_name_tool invalidates signatures; arm64 refuses unsigned code.
    for binary in binaries:
        run("codesign", "--force", "--sign", "-", str(binary))
    run("codesign", "--force", "--sign", "-", str(output))
    run("codesign", "--verify", "--deep", "--strict", str(output))
    print(f"Self-contained bundle: {output} ({len(binaries)} Mach-O files signed ad hoc)")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--install", type=Path, help="copy the bundle into this folder")
    args = parser.parse_args()
    if platform.system() != "Darwin":
        raise SystemExit("package_macos.py runs on macOS only")
    build_dir = args.build_dir.resolve()
    output = (args.output or build_dir / "dist/Vecto.app").resolve()
    if output.exists():
        raise SystemExit(f"{output} already exists; choose a new --output")
    package(build_dir, output)
    if args.install:
        target = args.install.expanduser().resolve() / "Vecto.app"
        if target.exists():
            raise SystemExit(f"{target} already exists; remove it first to reinstall")
        target.parent.mkdir(parents=True, exist_ok=True)
        run("ditto", str(output), str(target))
        run("codesign", "--verify", "--deep", "--strict", str(target))
        print(f"Installed {target}")


if __name__ == "__main__":
    sys.exit(main())
