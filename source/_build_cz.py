import hashlib,io,os,re,struct,zlib,zipfile
from pathlib import Path
ROOT=Path(os.environ.get('CARRAW_ROOT', str(Path.cwd())))
OUT=ROOT/'run/2026.26.200.11/car-menu-smooth'
OUT.mkdir(parents=True, exist_ok=True)
stock=(ROOT/'run/2026.26.200.11/driving-visualization/gallery/ap_visualization.zip').read_bytes()
assert hashlib.sha256(stock).hexdigest()=='c87b77f94d0cb5871e52e81ac01ff29b68f5fd1f41a77a7e33fe004ced9eabf0'
def shading(shader):
    # Fill widths are measured laterally at the same longitudinal coordinate.
    # Godot also translates the map template on this axis. Keep the original
    # normal-vector offset for actual paint strokes, including double lines.
    pos=b'rotate(vec2(lat * u_weight, 0.0), -atan(dir.y, dir.x))'
    assert shader.count(pos)==1
    new=shader.replace(pos,b'u_dashed < -6.0 ? vec2(lat*mix(-6.0-u_dashed,4.0*color.r,lon),0.0) : '+pos)
    new=new.replace(b'ALPHA = clamp(',b"""
    if (u_dashed < -6.0) {
        float x=abs(v_uv.x);
        feather=(1.0-0.16*x*x)*(1.0-smoothstep(0.90,1.0,x));
        alpha=1.0;
    }
    float z=-v_pos.z;
    float d=clamp(u_span.y/0.97,1.0,200.0);
    float fade=1.0-smoothstep(0.2*d,d,z);
    if(z<0.0 && u_span.y!=0.0) fade=1.0-z/u_span.y;
    ALPHA = clamp(""")
    new=new.replace(b'(1.0-(-v_pos.z/u_span.y))',b'fade')
    new=new.replace(b'ALBEDO = color.rgb;',b'ALBEDO = (u_dashed < -6.0) ? vec3(color.g) : color.rgb;')
    new=new[:new.index(b'vec3 billboard')] + new[new.index(b'void vertex()'):]
    new=re.sub(rb'vec3 cam = [^;]*;', b'',new)
    new=re.sub(rb'billboard *\(cam, spline, vec3\(pos, 0.0\)\)',b'vec3(pos,0.0)',new)
    new=re.sub(rb'//[^\n]*',b'',new)
    return b'\n'.join(i.strip() for i in new.splitlines() if i.strip())
def palette(src,theme):
    colors=(('0.03137','0.70'),('0','0.50')) if theme=='day' else (('0.96078','1'),('0.85490','1'))
    text=src.decode()
    for name,(v,a) in zip(('disengaged','unavailable'),colors):
        text,n=re.subn(r'(?m)^lane_line_'+name+r' = Color\(.*?\)','lane_line_'+name+' = Color( '+v+', '+v+', '+v+', '+a+' )',text); assert n==1
    return text.replace(', ',',').replace(' = ','=').replace('( ','(').replace(' )',')').encode()
key='shaders/spline_segment.shader'
z=zipfile.ZipFile(io.BytesIO(stock))
test=bytearray(stock); pos=z.start_dir; changed={}
for e in z.infolist():
    cd=pos; pos+=46+sum(struct.unpack_from('<3H',stock,cd+28))
    m=re.fullmatch('skins/m3_(day|night|daydark)_colors.tres',e.filename)
    if e.filename!=key and not m: continue
    new=shading(z.read(e)) if e.filename==key else palette(z.read(e),m[1])
    changed[e.filename]=new
    off=e.header_offset
    start=off+30+sum(struct.unpack_from('<HH',stock,off+26))
    packed=zlib.compress(new,9)[2:-4]
    assert len(packed)<=e.compress_size
    # pad shorter deflate stream with zeros? No — keep ZIP consistent: header csize must match actual stream length.
    crc=zlib.crc32(new)
    struct.pack_into('<III',test,off+14,crc,len(packed),len(new))
    struct.pack_into('<III',test,cd+16,crc,len(packed),len(new))
    test[start:start+len(packed)]=packed
    # fill leftover bytes in original compressed area with zeros (unused gap is fine within ZIP)
    print(e.filename,'start',start,'len',len(packed),'orig',e.compress_size)
with zipfile.ZipFile(io.BytesIO(test)) as ck:
    assert ck.testzip() is None, ck.testzip()
    for f,n in changed.items(): assert ck.read(f)==n
o=OUT/'ap_visualization.zip'; o.write_bytes(test)
print('OUT',len(test),hashlib.sha256(test).hexdigest())
for f in changed: print(f, format(zlib.crc32(changed[f]),'08X'), hashlib.sha256(changed[f]).hexdigest())
