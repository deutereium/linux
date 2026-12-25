#!/usr/bin/env python3
"""Create an Android boot image (header v2) for Xiaomi POCO X3 Pro (vayu).

The header parameters match the boot.img supplied from the device's running
boot partition:
  page size 4096, header version 2, kernel_addr 0x00008000,
  ramdisk_addr 0x01000000, tags_addr 0x00000100,
  dtb_addr 0x01f00000, os_version 0x1a000171.

The image layout and header id follow AOSP system/tools/mkbootimg/mkbootimg.py.
"""

import argparse
import hashlib
import struct
import sys

BOOT_MAGIC = b"ANDROID!"
PAGE_SIZE = 4096
HEADER_VERSION = 2
KERNEL_ADDR = 0x00008000
RAMDISK_ADDR = 0x01000000
SECOND_ADDR = 0x00000000
TAGS_ADDR = 0x00000100
DTB_ADDR = 0x01F00000
OS_VERSION = 0x1A000171
HEADER_SIZE = 1660
BOOT_NAME_SIZE = 16
BOOT_ARGS_SIZE = 512
BOOT_EXTRA_ARGS_SIZE = 1024


def pad(data, page_size=PAGE_SIZE):
    remainder = len(data) % page_size
    if remainder:
        data += b"\0" * (page_size - remainder)
    return data


def update_sha(sha, data):
    if data:
        sha.update(data)
        sha.update(struct.pack("<I", len(data)))
    else:
        sha.update(struct.pack("<I", 0))


def build_boot_image(kernel, ramdisk, dtb, cmdline):
    cmdline = cmdline.strip()
    cmdline = cmdline.replace("androidboot.selinux=enforcing",
                                "androidboot.selinux=permissive")
    if "androidboot.selinux=permissive" not in cmdline.split():
        cmdline = (cmdline + " androidboot.selinux=permissive").strip()

    cmdline_bytes = cmdline.encode("utf-8")
    if len(cmdline_bytes) > BOOT_ARGS_SIZE + BOOT_EXTRA_ARGS_SIZE:
        raise ValueError("cmdline is too long for the boot header")

    sha = hashlib.sha1()
    update_sha(sha, kernel)
    update_sha(sha, ramdisk)
    update_sha(sha, None)  # second stage
    update_sha(sha, None)  # recovery dtbo
    update_sha(sha, dtb)
    image_id = sha.digest().ljust(32, b"\0")

    name = b"".ljust(BOOT_NAME_SIZE, b"\0")
    cmdline_part = cmdline_bytes[:BOOT_ARGS_SIZE].ljust(BOOT_ARGS_SIZE, b"\0")
    extra_cmdline = cmdline_bytes[BOOT_ARGS_SIZE:].ljust(
        BOOT_EXTRA_ARGS_SIZE, b"\0")

    header = struct.pack(
        "<8s10I",
        BOOT_MAGIC,
        len(kernel),       # kernel_size
        KERNEL_ADDR,       # kernel_addr
        len(ramdisk),      # ramdisk_size
        RAMDISK_ADDR,      # ramdisk_addr
        0,                  # second_size
        SECOND_ADDR,       # second_addr
        TAGS_ADDR,         # tags_addr
        PAGE_SIZE,         # page_size
        HEADER_VERSION,    # header_version
        OS_VERSION,        # os_version
    )
    header += name
    header += cmdline_part
    header += image_id
    header += extra_cmdline
    header += struct.pack(
        "<IQIIQ",
        0,                  # recovery_dtbo_size
        0,                  # recovery_dtbo_offset
        HEADER_SIZE,       # header_size
        len(dtb),          # dtb_size
        DTB_ADDR,          # dtb_addr
    )

    image = pad(header) + pad(kernel) + pad(ramdisk) + pad(dtb)
    return image, cmdline, image_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel", required=True, help="raw ARM64 Image")
    parser.add_argument("--ramdisk", required=True, help="ramdisk cpio")
    parser.add_argument("--dtb", required=True, help="device tree blob")
    parser.add_argument("--cmdline", required=True,
                        help="file containing the kernel command line")
    parser.add_argument("--output", required=True, help="output boot image")
    args = parser.parse_args()

    with open(args.kernel, "rb") as f:
        kernel = f.read()
    with open(args.ramdisk, "rb") as f:
        ramdisk = f.read()
    with open(args.dtb, "rb") as f:
        dtb = f.read()
    with open(args.cmdline, "r", encoding="utf-8") as f:
        cmdline = f.read()

    image, final_cmdline, image_id = build_boot_image(
        kernel, ramdisk, dtb, cmdline)

    with open(args.output, "wb") as f:
        f.write(image)

    digest = hashlib.sha256(image).hexdigest()
    print("wrote %s" % args.output)
    print("  size=%d sha256=%s" % (len(image), digest))
    print("  kernel=%d ramdisk=%d dtb=%d" % (
        len(kernel), len(ramdisk), len(dtb)))
    print("  id=%s" % image_id.hex())
    print("  cmdline=%s" % final_cmdline)
    if "androidboot.selinux=permissive" not in final_cmdline.split():
        print("error: androidboot.selinux=permissive not in cmdline",
              file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
