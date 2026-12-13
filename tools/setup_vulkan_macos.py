"""Build/check the macOS Vulkan runtime: the pinned Khronos headers and loader, plus the
KosmicKrisp driver (Mesa's conformant Vulkan-on-Metal ICD, shipped by the LunarG
Vulkan SDK for macOS since 1.4.335) that Vecto bundles inside Vecto.app.

KosmicKrisp is taken from an installed SDK (--driver-dir, default $VULKAN_SDK/lib or
the Android emulator's bundled copy) rather than built: it needs Mesa's Meson/LLVM
toolchain. MoltenVK works as well (Vecto enables portability enumeration) but is not
bundled.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

import linux_sdk as sdk

VERSION = "1.4.321"
SOURCES = {
    "Vulkan-Headers": "https://github.com/KhronosGroup/Vulkan-Headers.git",
    "Vulkan-Loader": "https://github.com/KhronosGroup/Vulkan-Loader.git",
}
LANE = f"vulkan-{VERSION}-{sdk.PLATFORM}"
PREFIX = sdk.CACHE / "installed/vulkan" / LANE
BUILD = sdk.CACHE / "build/vulkan" / LANE
RECEIPT = "vecto-vulkan-sdk.json"
DRIVER = "libvulkan_kosmickrisp.dylib"
ICD = "share/vulkan/icd.d/kosmickrisp_icd.json"


def default_driver_dirs():
    candidates = []
    if os.environ.get("VULKAN_SDK"):
        candidates.append(Path(os.environ["VULKAN_SDK"]) / "lib")
    candidates.append(Path.home() / "Library/Android/sdk/emulator/lib64/vulkan")
    return candidates


def check(prefix=PREFIX):
    data = json.loads((prefix / RECEIPT).read_text())
    if data["version"] != VERSION or data["platform"] != sdk.PLATFORM:
        raise RuntimeError("Vulkan runtime differs from the pinned version")
    for relative, expected in data["files"].items():
        if sdk.digest(prefix / relative) != expected:
            raise RuntimeError("Vulkan runtime file changed: " + relative)
    print("Pinned macOS Vulkan runtime verified")


def acquire(name):
    source = sdk.CACHE / "sources/vulkan" / f"{name}-{VERSION}"
    if not (source / ".git").exists():
        source.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--depth", "1", "--branch", f"v{VERSION}",
                        SOURCES[name], str(source)], check=True)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--driver-dir", type=Path, help="Folder holding " + DRIVER)
    args = parser.parse_args()
    if not sdk.MACOS:
        parser.error("The Vulkan runtime recipe is for macOS; Linux and Windows use the system loader")
    if args.check or not args.build:
        check()
        return
    driver_dirs = [args.driver_dir] if args.driver_dir else default_driver_dirs()
    driver = next((d / DRIVER for d in driver_dirs if (d / DRIVER).is_file()), None)
    if not driver:
        raise SystemExit("KosmicKrisp was not found. Install the LunarG Vulkan SDK for macOS "
                         "(1.4.335 or newer) and set VULKAN_SDK, or pass --driver-dir.")
    headers = acquire("Vulkan-Headers")
    loader = acquire("Vulkan-Loader")
    sdk.build(headers, BUILD / "headers", PREFIX, {"VULKAN_HEADERS_ENABLE_MODULE": False})
    sdk.build(loader, BUILD / "loader", PREFIX, {"VULKAN_HEADERS_INSTALL_DIR": PREFIX,
              "BUILD_TESTS": False, "BUILD_WSI_XCB_SUPPORT": False,
              "BUILD_WSI_XLIB_SUPPORT": False, "BUILD_WSI_WAYLAND_SUPPORT": False},
              shared=True)
    shutil.copy2(driver, PREFIX / "lib" / DRIVER)
    subprocess.run(["install_name_tool", "-id", "@rpath/" + DRIVER, str(PREFIX / "lib" / DRIVER)], check=True)
    icd = PREFIX / ICD
    icd.parent.mkdir(parents=True, exist_ok=True)
    # Relative to the manifest, so the bundled copy in Vecto.app resolves the same way.
    icd.write_text(json.dumps({"file_format_version": "1.0.0", "ICD": {
        "library_path": "../../../lib/" + DRIVER, "api_version": "1.3.0"}}, indent=4) + "\n")
    licenses = PREFIX / "licenses"
    licenses.mkdir(exist_ok=True)
    for name, source in (("vulkan-headers", headers), ("vulkan-loader", loader)):
        for notice in source.glob("LICENSE*"):
            if notice.is_dir():
                shutil.copytree(notice, licenses / f"{name}-{notice.name}", dirs_exist_ok=True)
            else:
                shutil.copy2(notice, licenses / f"{name}-{notice.name}")
    files = {p.relative_to(PREFIX).as_posix(): sdk.digest(p)
             for p in sorted(PREFIX.rglob("*")) if p.is_file() and p.name != RECEIPT}
    (PREFIX / RECEIPT).write_text(json.dumps({"version": VERSION, "platform": sdk.PLATFORM,
        "driver_source": str(driver), "files": files}, indent=2) + "\n")
    check()


if __name__ == "__main__":
    main()
