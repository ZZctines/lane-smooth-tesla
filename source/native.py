"""Generate only the QEMU app copy. Keep every original ELF virtual address."""
import hashlib, io, os, struct, subprocess, tempfile
from pathlib import Path
from elftools.elf.elffile import ELFFile
HERE=Path(__file__).resolve().parent
ROOT=Path(os.environ.get('CARRAW_ROOT', str(HERE.parent)))
DATA=ROOT
OUT=DATA/'carplay-d-review'
VIZ=Path(os.environ.get('CARRAW_VIZ', str(DATA/'driving-visualization/fw/usr/tesla/UI/lib/libApVizGodot.so.1.0.0')))
SHA='2b302656634bd2acfbfc0e7c4e16c07c253bddf3503e00a7b60e6acda98faa6d'
# The original RX segment ends partway through a page. Leave the next page RW.
LINK="""
original = 0x1896a0; single = 0x188eb0; ego_lane = 0x160d00;
rainbow = 0x160bc0; snow = 0x160c20; now_ns = 0xa05d0;
SECTIONS {
    .code 0x2348b0 : { *(.text*) *(.rodata*) }
    .state 0x243aa0 (NOLOAD) : { *(.bss*) }
    /DISCARD/ : { *(.eh_frame*) *(.note*) *(.comment*) }
}
"""
def compile_code(source,script,entry):
    with tempfile.TemporaryDirectory(dir=OUT) as work:
        f=Path(work)/'part'
        f.with_suffix('.ld').write_text(script,encoding='ascii')
        subprocess.run([ROOT/'tools/ziglang/ziglang/zig.exe','cc','-target','x86_64-linux-gnu.2.31',
                '-ffreestanding','-fno-stack-protector','-fno-asynchronous-unwind-tables','-nostdlib',
                '-g','-static','-fPIE','-mavx','-Oz','-Werror','-Wall','-Wextra','-fno-strict-aliasing',
                '-Wl,-T,'+str(f.with_suffix('.ld'))+',-e,'+entry,source,'-o',f],check=True)
        obj=ELFFile(io.BytesIO(f.read_bytes()))
        names={s.name:s['st_value'] for s in obj.get_section_by_name('.symtab').iter_symbols()}
        assert all(not (s['sh_flags']&2 and s['sh_size']) or s.name in ('.code','.state','.dynsym','.gnu.hash','.hash','.dynstr','.dynamic') for s in obj.iter_sections())
        return obj.get_section_by_name('.code').data(),(obj.get_section_by_name('.state').data_size if obj.get_section_by_name('.state') else 0),names

def build():
    data=bytearray(VIZ.read_bytes())
    if hashlib.sha256(data).hexdigest()!=SHA:raise ValueError('Unexpected QEMU renderer version')
    code,state,names=compile_code(HERE/'lane.c',LINK,'paint')
    assert len(code)<=0x750 and state<=0x560
    e=ELFFile(io.BytesIO(data))
    def change(at,delta):
        struct.pack_into('<Q',data,at,struct.unpack_from('<Q',data,at)[0]+delta)
    # Insert one file page before .data.rel.ro, keeping alignment and permissions.
    for i,p in enumerate(e.iter_segments()):
        ph=e['e_phoff']+i*e['e_phentsize']
        if p['p_offset']>=0x2338c0:change(ph+8,4096)
        if p['p_vaddr']==0x99820:
            change(ph+32,len(code)+1);change(ph+40,len(code)+1)
        if p['p_vaddr']==0x23d840:change(ph+40,state)
    for i,s in enumerate(e.iter_sections()):
        sh=e['e_shoff']+i*e['e_shentsize']
        if s['sh_offset']>=0x2338c0:change(sh+24,4096)
        if s.name=='.text':change(sh+32,len(code)+1)
        if s.name=='.bss':change(sh+32,state)
    change(40,4096)
    data[0x2338c0:0x2338c0]=bytes(4096)
    data[0x2338b0:0x2338b0+len(code)]=code
    for va,old,name in [(0x1896f0,'488bbe08070000','gold'),
                        (0x14b8df,'c5f828d3ffd0','side'),(0x14c29a,'c5f828d3ffd0','side'),
                        (0x14c0d4,'c5fa7e4c242841ffd3','ego')]:
        a=va-4096
        n=len(bytes.fromhex(old))
        assert data[a:a+n].hex()==old
        data[a:a+n]=b'\xe8'+struct.pack('<i',names[name]-va-5)+b'\x90'*(n-5)
    checked=ELFFile(io.BytesIO(data))
    for a,b in zip(e.iter_segments(),checked.iter_segments()):
        assert a['p_vaddr']==b['p_vaddr'] and a['p_flags']==b['p_flags']
        if a['p_flags']==6: assert a.data()==b.data()
    target=OUT/'lanes'/VIZ.name
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(data)
    print('QEMU lanes',len(code),'RX bytes',state,'RW bytes',hashlib.sha256(data).hexdigest())
    return target

if __name__=='__main__':build()
