import hashlib, os, sys
from pathlib import Path
ROOT=Path(os.environ.get('CARRAW_ROOT', str(Path.cwd())))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from smooth import build
OUT=ROOT/'run/2026.26.200.11/car-menu-smooth'
OUT.mkdir(parents=True, exist_ok=True)
# Compile the QEMU visualizer from the original input, not a cached lane library.
d=build()
log=[]
def w(off, data, name, expect=None):
    if expect is not None:
        assert d[off:off+len(expect)]==expect, (name, hex(off), d[off:off+len(expect)].hex(), expect.hex())
    d[off:off+len(data)]=data
    log.append((name, off, data.hex()))

# 20 showBev=1.0f
w(1439984, bytes.fromhex('b80000803f660f6ec0c39090'), '20 showBev', bytes.fromhex('80bf492c000000c5f857c074'))
# 21 SKIPPED
# 22 C1
w(1353217, bytes.fromhex('b20190'), '22 C1a', bytes.fromhex('0f97c2'))
w(1353220, bytes.fromhex('83c801'), '22 C1b', bytes.fromhex('83f001'))
# 23 C2
w(1670048, bytes.fromhex('e99e00000090'), '23 C2', bytes.fromhex('0f869d000000'))
# 24 laneHealth B=0
w(1473216, bytes.fromhex('c5f857c090'), '24 D', bytes.fromhex('e80b37f3ff'))
# 25 B1-B6
w(1582881, b'\x90\x90', '25 B1', b'\x74\x3d')
w(2049900, bytes.fromhex('31c090'), '25 B2', bytes.fromhex('83f001'))
w(2049950, b'\x90'*6, '25 B3', bytes.fromhex('0f84ac040000'))
w(1968243, b'\x90\x90', '25 B4', b'\x75\x29')
w(2246032, b'\x90\x90', '25 B5', b'\x74\x0a')
w(2245214, bytes.fromhex('b8010000009090'), '25 B6', bytes.fromhex('0fb60573e60100'))
# 26 camera
w(577496, bytes.fromhex('6666666666660040'), '26 cam1', bytes.fromhex('000000000000fc3f'))
w(577600, bytes.fromhex('9a9999999999f53f'), '26 cam2', bytes.fromhex('000000000000f43f'))
w(577384, bytes.fromhex('333333333333fb3f'), '26 cam3', bytes.fromhex('000000000000f83f'))
# 27 handled once by lane_smooth.c: side strength and independent time fade.
# 28 Y1
w(1928631, bytes.fromhex('eb2d'), '28 Y1', b'\x74\x2d')
# 31 SKIPPED (superseded by new gold hook in merged lib)
# 32 truck
w(2251260, b'\x90'*6, '32 truck', bytes.fromhex('0f845e030000'))
# 33 200m gate
w(1478682, b'\x90\x90', '33 gate1', bytes.fromhex('7624'))
w(1478749, b'\x90\x90', '33 gate2', bytes.fromhex('7621'))
o=OUT/'libApVizGodot.so.1.0.0'
o.write_bytes(d)
print('OUT', len(d), hashlib.sha256(d).hexdigest())
for n,off,h in log: print(' ',n,off,h[:24])
