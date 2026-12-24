"""Build the isolated, offline visualizer from the same unmodified INFOZ input.

The stock library, original QEMU fixture and the previous merge are read-only.
Keep the source file offsets of all legacy visual changes.
"""
import hashlib, io, struct
from elftools.elf.elffile import ELFFile
from native import HERE, VIZ, SHA, compile_code

PH = 0x280000
CODE = PH + 0x300
STATE = 0x243aa0
LINK = """
original = 0x1896a0; single = 0x188eb0; ego_lane = 0x160d00;
rainbow = 0x160bc0; snow = 0x160c20; now_ns = 0xa05d0;
left_alert = 0x15e2c0; right_alert = 0x15e2d0;
resume_scene = 0x14b2f6; memcpy = 0xa0e30; memset = 0xa0df0;
SECTIONS {
    .state 0x243aa0 (NOLOAD) : { *(.bss*) }
    .code 0x280300 : { *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.eh_frame*) *(.note*) *(.comment*) }
}
"""

def build():
    stock = VIZ.read_bytes()
    if hashlib.sha256(stock).hexdigest() != SHA:
        raise ValueError("Unexpected renderer build")
    code, state, symbols = compile_code(HERE/'lane_smooth.c', LINK, 'draw_frame')
    elf = ELFFile(io.BytesIO(stock))
    data = bytearray(stock)
    # A new read-only program-header table and the code share an RX mapping.
    # State extends only the last RW zero-fill area. No executable data pages.
    ph = struct.Struct('<IIQQQQQQ')
    headers = [list(ph.unpack_from(stock,elf['e_phoff']+i*ph.size))
               for i in range(elf.num_segments())]
    hsize = (len(headers)+1)*ph.size
    assert len(stock)<PH and PH+hsize<=CODE and 0<state<=PH-STATE
    assert elf['e_phentsize']==ph.size and headers[0][0]==6
    headers[0][2:7] = [PH,PH,PH,hsize,hsize]
    rw = [h for h in headers if h[0]==1][-1]
    assert rw[1]==6 and rw[3]+rw[6]==STATE
    rw[6]+=state
    headers.append([1,5,PH,PH,PH,CODE+len(code)-PH,CODE+len(code)-PH,4096])
    struct.pack_into('<Q',data,32,PH)
    struct.pack_into('<H',data,56,len(headers))
    data.extend(bytes(PH-len(data)))
    data.extend(b''.join(ph.pack(*h) for h in headers))
    data.extend(bytes(CODE-len(data)))
    data.extend(code)
    def route(va,expected,name,after='',jump=False):
        src = bytes.fromhex(expected)
        off = va-0x1000
        assert data[off:off+len(src)]==src, (name,hex(va))
        to = symbols[name]
        assert CODE<=to<CODE+len(code)
        dst = (b'\xe9' if jump else b'\xe8')+struct.pack('<i',to-va-5)+bytes.fromhex(after)
        assert len(dst)<=len(src)
        data[off:off+len(src)]=dst.ljust(len(src),b'\x90')
    route(0x14b2f0,'415741564155','draw_frame',jump=True)
    route(0x14b50f,'e8bc0ef5ff498bbf08070000c5fa11442478e8ba0ef5ff498bbf08070000c5fa11442454',
          'weights','498bbf08070000')   # reload scene for rainbowRoad()
    route(0x14b8df,'c5f828d3ffd0','side')
    route(0x14c29a,'c5f828d3ffd0','side')
    route(0x14c0d4,'c5fa7e4c242841ffd3','ego')
    route(0x14c11c,'c5fa7e4c241841ffd3','ego_right')
    route(0x14ca5c,'4c89fe41ffd2','map_side')
    route(0x14cdaf,'4c89fe41ffd2','map_side')
    route(0x1896f0,'488bbe08070000','gold')
    route(0x189792,'c5f8292424','second')
    check = ELFFile(io.BytesIO(data))
    for old,new in zip(elf.iter_segments(),check.iter_segments()):
        assert old['p_flags']==new['p_flags'] and old['p_type']==new['p_type']
        if old['p_type']=='PT_LOAD':
            assert old['p_vaddr']==new['p_vaddr'] and old['p_offset']==new['p_offset']
            if old['p_flags']==6: assert old.data()==new.data()
    assert check.get_segment(0).data()==data[PH:PH+hsize]
    assert check.get_segment(len(headers)-1).data()[CODE-PH:]==code
    print('Smooth lane renderer:',len(code),'bytes of code,',state,'bytes of scene state')
    return data
