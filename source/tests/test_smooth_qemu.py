"""Optional single-CPU lane test on the local offline INFOZ fixture.

Check the ELF dependencies with the firmware loader. Link the renderer's actual
drawVisionLanes/drawLaneLine instructions and the new helpers into a separate
test program at the same relative addresses. Scene inputs and final material
submission use counters. This does not launch the Godot engine or attach a disk.
"""
import os, sys, gzip, tempfile, subprocess
from pathlib import Path
from elftools.elf.elffile import ELFFile
from io import BytesIO
here=Path(__file__).resolve().parent
guest=(here/'guest_smooth.c').read_text(encoding='utf8')
src_root=Path(os.environ.get('CARRAW_ROOT', str(here.parents[2])))
for p in (src_root, src_root/'tools', src_root/'source'):
    if p.is_dir():
        sys.path.insert(0,str(p))
try:
    from initrd_add import make_entry
except ImportError:
    make_entry=None
src=Path(os.environ.get('CARPLAY_SMOOTH_LIB',
    str(src_root/'run/2026.26.200.11/car-menu-smooth/libApVizGodot.so.1.0.0')))
buf=src.read_bytes()
elf=ELFFile(BytesIO(buf))
assert elf['e_phoff']==0x280000 and elf['e_machine']=='EM_X86_64'
assert elf.get_section_by_name('.dynsym').get_symbol_by_name(
    '_ZNK11RenderLanes15drawVisionLanesERK17VisualizerContext')[0]['st_value']==0x14b2f0
parts={}
def part(va,n,off=None):
 parts[va]=f'.incbin "lib.bin",{off if off is not None else va-0x1000},{n}'
def put(at,s):parts[at]=s
def jump(a,s): put(a,'jmp '+s)
def zero(a):put(a,'xor %eax,%eax\n vxorps %xmm0,%xmm0,%xmm0\n ret')
part(0x88520,0x98820-0x88520,0x88520)
for a in [0x99b80,0x9c240,0x9c0e0,0x9c040,0x9c110,0x9df40,0x9c280,0x9c290,0x9c1f0,0x9c170,0x9c180,0x9bdf0,0x9bde0,0x9c300,0x9c3b0,0x9c0f0,0x9c060,0x9c3c0,0x15e2c0,0x15e2d0,0x160bc0,0x160c20]:zero(a)
for a in [0x9bce0,0x9bcd0,0x9bcb0,0x9bcc0]:jump(a,'color')
for a,n in {0x9ac30:'fresh',0x9c340:'get_ego',0x9c140:'test_width',0x9c120:'nmap',0x9c130:'nmap',0x160d00:'get_ego',0xa05d0:'tick',0x188eb0:'emit',0x9cd90:'emit',0x9cda0:'emit_pair'}.items():jump(a,n)
put(0x9bdd0,'mov $3,%eax\n ret')
put(0x9c1d0,'mov $0x3f800000,%eax\n vmovd %eax,%xmm0\n ret')
part(0x14b2f0,0x24a9);part(0x1896a0,0x14d)
asm=['.section .lane,"ax",@progbits']
for at,what in sorted(parts.items()):
 asm+=['.org '+str(at)]
 if at==0x14b2f0:asm+=['.global run','run:']
 asm+=[what]
asm+=['.section .state,"aw",@nobits','.skip 0x30000','.section .extra,"ax",@progbits',f'.incbin "lib.bin",{0x280000},{len(buf)-0x280000}']
with tempfile.TemporaryDirectory(prefix='smooth-check-') as tmp:
 d=Path(tmp)
 (d/'lib.bin').write_bytes(buf)
 (d/'guest.c').write_text(guest,encoding='utf-8')
 (d/'lane.s').write_text('\n'.join(asm)+'\n',encoding='utf-8')
 (d/'layout.ld').write_text('SECTIONS { .lane 0x3000000 : { KEEP(*(.lane)) } .state 0x3243000 (NOLOAD) : { KEEP(*(.state)) } .extra 0x3280000 : { KEEP(*(.extra)) } } INSERT AFTER .bss;')
 cmd=[str(root/'tools/ziglang/ziglang/zig.exe'),'cc','-target','x86_64-linux-gnu.2.31','-O1','-march=haswell','-Qunused-arguments','-fno-pie','-no-pie','-Wl,-T,layout.ld','guest.c','lane.s','-o','init']
 subprocess.run(cmd,cwd=d,check=True,timeout=100)
 files=[('lib',b'',0o40755),('lib64',b'',0o40755),('init',(d/'init').read_bytes(),0o100755),('viz.so',buf,0o100644)]
 
 from dissect.squashfs import SquashFS
 import posixpath
 with open('D:/tesla/rootfs_b_running.squashfs','rb') as fp:
  fs=SquashFS(fp)
  def read(pn):
   for i in range(12):
    n=fs.get(pn)
    if not n.is_symlink():return n.open().read()
    pn=posixpath.normpath(posixpath.join(posixpath.dirname(pn),n.link)).lstrip('/')
   raise ValueError(pn)
  def lib(n):
   for prefix in ('usr/tesla/UI/lib','lib','usr/lib','lib64','usr/lib64'):
    try:return read(prefix+'/'+n)
    except Exception as e:
     if 'File not found' not in str(e):raise
   raise FileNotFoundError(n)
  libs={}
  def deps(dat):
   e=ELFFile(BytesIO(dat))
   for entry in e.get_section_by_name('.dynamic').iter_tags('DT_NEEDED'):
    name=entry.needed
    if name in libs: continue
    libs[name]=lib(name)
    deps(libs[name])
  deps(buf)
  print('viz dependencies',len(libs),round(sum(map(len,libs.values()))/1e6,2),'MB')
  deps((d/'init').read_bytes())
 for name,b in libs.items():
  files.append((('lib64/' if name.startswith('ld-') else 'lib/')+name,b,0o100755))
 files.append(('TRAILER!!!',b'',0))
 rd=b''.join(make_entry(n,b,m,50000+i) for i,(n,b,m) in enumerate(files))
 (d/'check.gz').write_bytes(gzip.compress(rd,compresslevel=2,mtime=0))
 q=root/'tools/qemu'
 cmd=[str(q/'qemu-system-x86_64.exe'),'-L',str(q/'share'),'-machine','q35','-accel','tcg,thread=single','-cpu','max','-m','384M','-smp','1','-nodefaults','-display','none','-nic','none','-monitor','none','-serial','stdio','-no-reboot','-kernel',str(root/'cache/vmlinuz-lts'),'-initrd','check.gz','-append','console=ttyS0 quiet panic=-1 loglevel=3 LD_LIBRARY_PATH=/lib']
 try:
  r=subprocess.run(cmd,cwd=d,timeout=35,creationflags=0x08000000,capture_output=True)
  log=(r.stdout+r.stderr).decode('utf8','replace')
 except subprocess.TimeoutExpired as e:log=((e.stdout or b'')+(e.stderr or b'')).decode('utf8','replace')+'\nTimed out'
 print(log.replace('\r','').rstrip())
 assert 'PASS actual x86 lane loop' in log and 'PASS INFOZ ld-linux' in log and 'panic' not in log
