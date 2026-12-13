"""Shared build and receipt utilities for the native Linux x86-64 and macOS arm64 SDK
recipes. Both are POSIX/clang lanes; they differ in library suffix, rpath origin and the
platform tag recorded in each receipt."""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MACOS = platform.system() == "Darwin"
PLATFORM = "macos-arm64" if MACOS else "linux-x64"
CACHE = Path(os.environ.get("VECTO_SDK_CACHE", ROOT.parent / f".vecto-sdk-cache-{PLATFORM}"))
# Shared libraries: libName.so on Linux, libName.dylib on macOS.
SHARED_SUFFIX = ".dylib" if MACOS else ".so"
ORIGIN = "@loader_path" if MACOS else "$ORIGIN"
MACOS_DEPLOYMENT_TARGET = "14.0"
if MACOS:
    # Every compiler and linker the recipes start (CMake, configure, make) targets the
    # same minimum macOS; otherwise the linker warns about mixed-version objects.
    os.environ["MACOSX_DEPLOYMENT_TARGET"] = MACOS_DEPLOYMENT_TARGET


def shared_library(name):
    return f"lib/lib{name}{SHARED_SUFFIX}"


# Distributed libraries must not contain the builder's folders (asserts, __FILE__).
NEUTRAL_CACHE = "/vecto-sdk"
PATH_MAP = f"-ffile-prefix-map={CACHE}={NEUTRAL_CACHE}"


def require_linux():
    """Linux x86-64 or macOS arm64 (the name predates the macOS lane)."""
    if not ((platform.system() == "Linux" and platform.machine() == "x86_64") or
            (MACOS and platform.machine() == "arm64")):
        raise RuntimeError("This SDK recipe requires Linux x86-64 or macOS arm64")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


HOST_PREFIXES = ("/opt/local", "/opt/homebrew", "/usr/local")


def check_no_host_libraries(prefix):
    """Fails if an installed macOS SDK library links a MacPorts/Homebrew dylib or a
    non-system framework, either of which the app bundle would not carry."""
    if not MACOS:
        return
    for library in Path(prefix, "lib").glob("*.dylib"):
        if library.is_symlink():
            continue
        linked = subprocess.run(["otool", "-L", str(library)], check=True,
                                capture_output=True, text=True).stdout
        leaked = [line.split()[0] for line in linked.splitlines()[1:]
                  if line.strip().startswith(HOST_PREFIXES)
                  or (".framework/" in line and not line.strip().startswith("/System/"))]
        if leaked:
            raise RuntimeError(f"{library.name} links libraries the app cannot bundle: {', '.join(leaked)}")


def build(source, directory, prefix, options, *, shared=False, dependencies=()):
    require_linux()
    values = {
        "CMAKE_BUILD_TYPE": "Release", "CMAKE_POSITION_INDEPENDENT_CODE": True,
        "CMAKE_INSTALL_PREFIX": prefix, "CMAKE_INSTALL_LIBDIR": "lib",
        "CMAKE_PREFIX_PATH": ";".join(map(str, (prefix, *dependencies))),
        "CMAKE_FIND_USE_PACKAGE_REGISTRY": False,
        "CMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY": False,
        "BUILD_SHARED_LIBS": shared, "BUILD_TESTING": False,
        "CMAKE_BUILD_RPATH_USE_ORIGIN": True,
        "CMAKE_INSTALL_RPATH": ";".join(map(str, (ORIGIN, *(p / "lib" for p in dependencies)))),
        **options,
    }
    if MACOS:
        values = {"CMAKE_OSX_ARCHITECTURES": "arm64",
                  "CMAKE_OSX_DEPLOYMENT_TARGET": MACOS_DEPLOYMENT_TARGET,
                  "CMAKE_INSTALL_NAME_DIR": "@rpath",
                  # Keep MacPorts/Homebrew packages out of the pinned SDKs.
                  "CMAKE_IGNORE_PREFIX_PATH": ";".join(HOST_PREFIXES),
                  # Prefer the pinned static/shared libraries over framework bundles.
                  "CMAKE_FIND_FRAMEWORK": "LAST", **values}
    arguments = ["cmake", "-S", str(source), "-B", str(directory), "-G", "Ninja"]
    arguments += [f"-D{key}=" + ("ON" if value is True else "OFF" if value is False else str(value))
                  for key, value in values.items()]
    subprocess.run(arguments, check=True)
    jobs = os.environ.get("CMAKE_BUILD_PARALLEL_LEVEL", str(os.cpu_count() or 1))
    if not jobs.isdecimal() or int(jobs) < 1:
        raise ValueError("CMAKE_BUILD_PARALLEL_LEVEL must be positive")
    subprocess.run(["cmake", "--build", str(directory), "--parallel", jobs,
                    "--target", "install"], check=True)


def write_receipt(prefix, name, lock, **extra):
    receipt = prefix / name
    data = {"lock": lock, "platform": PLATFORM, **extra,
            "files": {p.relative_to(prefix).as_posix(): digest(p)
                      for p in sorted(prefix.rglob("*")) if p.is_file() and p != receipt}}
    receipt.write_text(json.dumps(data, indent=2) + "\n")


def check_receipt(prefix, name, lock, required):
    receipt = prefix / name
    data = json.loads(receipt.read_text())
    if data["lock"] != lock or data["platform"] != PLATFORM:
        raise RuntimeError("SDK identity differs from the " + PLATFORM + " dependency lock")
    if not set(required).issubset(data["files"]):
        raise RuntimeError("SDK receipt lacks required libraries, headers or notices")
    actual = {p.relative_to(prefix).as_posix() for p in prefix.rglob("*")
              if p.is_file() and p != receipt}
    if actual != set(data["files"]):
        raise RuntimeError("SDK installed file inventory changed")
    for relative, expected in data["files"].items():
        path = (prefix / relative).resolve()
        if not path.is_relative_to(prefix.resolve()) or digest(path) != expected:
            raise RuntimeError("SDK installed file changed: " + relative)
    return data
