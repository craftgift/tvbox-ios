"""Verify the unsigned iOS archive with Python 3, without extracting it."""
import plistlib
import re
import struct
import sys
import zipfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_executable(stream):
    """One 64-bit arm64 slice for physical iOS, not arm64 iOS Simulator."""
    magic, cpu, _, filetype, count, length, _, _ = struct.unpack("<8I", stream.read(32))
    require((magic, cpu, filetype) == (0xFEEDFACF, 0x0100000C, 2),
            "Expected an arm64 Mach-O executable")
    require(0 < count <= length // 8 and length <= 16 * 1024 * 1024, "Bad Mach-O header")
    commands = stream.read(length)
    offset = 0
    platforms = []
    for _ in range(count):
        command, size = struct.unpack_from("<II", commands, offset)
        require(size >= 8 and offset + size <= len(commands), "Bad Mach-O command")
        if command == 0x32:  # LC_BUILD_VERSION
            require(size >= 24, "Truncated LC_BUILD_VERSION")
            platforms.append(struct.unpack_from("<I", commands, offset + 8)[0])
        offset += size
    require(offset == length and platforms == [2], "Expected physical iOS platform")


def verify_ipa(path, version, build):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)), "Duplicate entries in the IPA")
        require(archive.testzip() is None, "Corrupt IPA")
        plists = [p for p in names if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", p)]
        require(len(plists) == 1, "Expected one app in Payload")
        app = plists[0].rsplit("/", 1)[0] + "/"
        info = plistlib.loads(archive.read(plists[0]))
        require(info["CFBundleIdentifier"] == "io.bk.tv", "Unexpected app identifier")
        require(info["CFBundleShortVersionString"] == version and info["CFBundleVersion"] == build,
                "Mismatch in app version or build number")
        require("iPhoneOS" in info["CFBundleSupportedPlatforms"], "Not an iPhoneOS build")
        require({1, 2}.issubset(info["UIDeviceFamily"]), "Missing iPhone or iPad support")
        require(app + "embedded.mobileprovision" not in names and
                app + "_CodeSignature/CodeResources" not in names, "Expected an unsigned app")
        require(archive.getinfo(app + "main.jsbundle").file_size > 0, "Empty JavaScript bundle")
        executable = archive.getinfo(app + info["CFBundleExecutable"])
        require((executable.external_attr >> 16) & 0o111, "Executable bit missing")
        with archive.open(executable) as stream:
            verify_executable(stream)
        print("Verified", info["CFBundleDisplayName"], version, build, "arm64, iPhone + iPad",
              "minimum iOS", info["MinimumOSVersion"])


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Usage: verify-ipa.py file.ipa version build")
    verify_ipa(*sys.argv[1:])
