"""Two-input camera selection for the local 2026.26.200.11 QEMU renderer.

Junction bird's-eye view: when the sum of left+right lane counts >= 2 and the
distance to the stop line is in (0, 25) m, switch to SR bird's-eye camera pose
0x13. Run with Python + keystone-engine. Only creates a separate renderer copy.

Source root is taken from CARRAW_ROOT (defaults to the current directory).
"""
import argparse
import hashlib
import os
import struct
from pathlib import Path

from keystone import Ks, KS_ARCH_X86, KS_MODE_64

BASE = Path(os.environ.get("CARRAW_ROOT", str(Path.cwd()))) / "run/2026.26.200.11"
NAME = "libApVizGodot.so.1.0.0"
ORIGINAL = BASE / "driving-visualization/fw/usr/tesla/UI/lib" / NAME
MERGED = BASE / "car-menu-smooth" / NAME
CAMERA_HASH = "c632c862d35a48efeb0a9647298362e4e56553e7729424da1aba32e068a5bfc8"


def apply_camera(data, side_min=2):
    """Apply to the in-memory ELF bytearray. Left + right excludes ego."""
    if side_min not in (2, 3):
        raise ValueError("Use 2 or 3 adjacent lanes")
    if hashlib.sha256(data[0x140540:0x141caf]).hexdigest() != CAMERA_HASH:
        raise ValueError("Unexpected camera code, expected 2026.26.200.11")
    ks = Ks(KS_ARCH_X86, KS_MODE_64)

    def asm(va, source):
        return bytes(ks.asm(source, addr=va)[0])

    # Retire the old city-only detector. Use its space for the decision at
    # normal driving-camera selection. RBX = context, R13 = SceneCamera.
    # Only SceneValues::mapLanesTotalUnfiltered() and stopLineDistance().
    # Keep active() coherent on misses so the original Type 23 path cannot
    # select pose 19. 0x41c80000 encodes 25.0f. Reject unordered distances.
    code = asm(0x141b10, f"""
        ret
        mov byte ptr [r13 + 0x1b62], 0
        mov rax, [rbx + 0x708]
        cmp dword ptr [rax + 0x2c84], {side_min}
        jl fallback
        vmovss xmm0, dword ptr [rax + 0x2c28]
        vxorps xmm1, xmm1, xmm1
        vucomiss xmm0, xmm1
        jbe fallback
        mov edx, 0x41c80000
        vmovd xmm1, edx
        vucomiss xmm0, xmm1
        jae fallback
        mov byte ptr [r13 + 0x1b62], 1
        mov esi, 0x13
        jmp 0x1424f9
    fallback:
        nop
    """)[:-1]
    # Relocate the original RIP-relative config check only on a miss.
    cmp_va = 0x141b10 + len(code)
    code += b"\x80\x3d" + struct.pack("<i", 0x23f2a9 - (cmp_va + 7)) + b"\x00"
    code += asm(cmp_va + 7, "jmp 0x142999")

    # Prevent the normal 3 s inter-pose lockout from vetoing entry/exit.
    # Retain identical-pose suppression and ordinary pose blending. Do not
    # set forceUpdate, reset timers, or change switching between other poses.
    timer = 0x141b10 + len(code)
    code += asm(timer, """
        cmp r12b, 1
        je 0x141591
        cmp dword ptr [rbp - 0x94], 0x13
        je 0x141591
        cmp dword ptr [rbx + 0x1b68], 0x13
        je 0x141591
        jmp 0x141945
    """)
    if len(code) > 0x308:
        raise ValueError("Unexpected assembled size")
    for va, block in [(0x141b10, code),
                      (0x142992, asm(0x142992, "jmp 0x141b11").ljust(7, b"\x90")),
                      (0x14193b, asm(0x14193b, f"jmp {timer:#x}").ljust(10, b"\x90"))]:
        off = va - 0x1000
        data[off:off+len(block)] = block
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--side-min", choices=[2, 3], type=int, default=2)
    parser.add_argument("--stock", action="store_true",
                        help="base on the stock renderer instead of car-menu-smooth")
    args = parser.parse_args()
    src = ORIGINAL if args.stock else MERGED
    tag = "stock" if args.stock else "smooth"
    dst = BASE / f"junction-camera/{tag}-side{args.side_min}" / NAME
    updated = apply_camera(bytearray(src.read_bytes()), args.side_min)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(updated)
    print(dst)
    print(hashlib.sha256(updated).hexdigest())