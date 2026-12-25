import hashlib,io,os,re,struct,zlib,zipfile
from pathlib import Path
ROOT=Path(os.environ.get('CARRAW_ROOT', str(Path.cwd())))
OUT=ROOT/'run/2026.26.200.11/car-menu-smooth'
OUT.mkdir(parents=True, exist_ok=True)
stock=(ROOT/'run/2026.26.200.11/driving-visualization/gallery/ap_visualization.zip').read_bytes()
assert hashlib.sha256(stock).hexdigest()=='c87b77f94d0cb5871e52e81ac01ff29b68f5fd1f41a77a7e33fe004ced9eabf0'
def shading(shader):
    # Keep the Hermite centerline. Its unit tangent supplies both the along-line
    # coordinate and the cross-line offset in the original Godot axis order.
    # drawDoubleLaneSpline sends two X translations of +/-0.175 m.
    # Turn only those into normal offsets. Map copies keep their original X shift.
    # Each fill arrives as a separate segment. Extend only the two end rows
    # to share a short transition with any adjoining segment.
    # The existing strip() drops spans when forward-sliced half-width reaches
    # 4 m. Soften the last metre on oblique spans only, never the marking.
    begin=shader.index(b'vec3 point(')
    end=shader.index(b'vec3 worldPos',begin)
    new=shader[:begin]+b"""
const float rim=0.35;
void vertex() {
    float lat=VERTEX.x;
    float lon=VERTEX.z+0.5;
    vec3 e=c2-c1;
    vec3 a=c1d+c2d-2.0*e;
    vec3 q=e-c1d-a;
    vec3 p=c1+lon*(c1d+lon*(q+lon*a));
    vec2 t=(c1d+lon*(2.0*q+3.0*lon*a)).xy;
    if(length(t)<0.0001) t=e.xy;
    t=length(t)>0.0001?normalize(t):vec2(1.0,0.0);
    v_uv=vec2(lat,dot(p.xy,t));
    float b=WORLD_MATRIX[3].x;
    if(abs(abs(b)-0.175)>0.001) b=0.0;
    vec2 w=t*(lat*u_weight+b)-vec2(b,0.0);
    if(u_dashed < -6.0) {
        float hw=mix(-6.0-u_dashed,4.0*color.r,lon);
        w=vec2(lat*hw,0.0);
        v_uv.y=1.0-smoothstep(3.0,4.0,hw)*(1.0-smoothstep(0.6,0.9,abs(t.x)));
        if(abs(lon-0.5)>0.499)
            p.xy+=(2.0*lon-1.0)*rim*vec2(1.0,t.y/max(t.x,0.35));
    }
    v_pos=vec4(w.x-p.y,-p.z,-p.x-w.y,1.0);
    """+shader[end:]
    # A short feather at each dash end, independent of the visibility envelope.
    # Preserve solid strokes and the fill at full pattern opacity.
    begin=new.index(b'float factor = smoothstep(')
    end=new.index(b'float feather',begin)
    new=new[:begin]+b"""
    float alpha=1.0;
    if(u_dashed > -1.0) {
        float cut=u_dashed*(1.0-smoothstep(-1.0,-0.5,u_dashed));
        alpha=smoothstep(-0.08,0.08,sin(v_uv.y*0.5+u_distance)-cut);
    }
    """+new[end:]
    new=new.replace(b'ALPHA = clamp(',b"""
    if (u_dashed < -6.0) {
        float x=abs(v_uv.x);
        feather=v_uv.y*(1.0-0.16*x*x)*(1.0-smoothstep(0.90,1.0,x));
    }
    float z=-v_pos.z;
    float d=clamp(u_span.y/0.97,1.0,200.0);
    float fade=1.0-smoothstep(0.2*d,d,z);
    if(z<0.0 && u_span.y!=0.0) fade=1.0-z/u_span.y;
    float opacity=clamp(""")
    new=new.replace(b'(1.0-(-v_pos.z/u_span.y))',b'fade')
    # Difference of two smooth steps forms a partition of unity where adjacent
    # fill segments meet. Compose in transmittance to avoid a dark seam.
    new=new.replace(b'ALBEDO = color.rgb;',b"""
    if(u_dashed < -6.0){
        float f=smoothstep(-rim,rim,z-c1.x)-smoothstep(-rim,rim,z-c2.x);
        if(f<1.0) opacity=1.0-pow(1.0-opacity,f);
    }
    ALPHA=opacity;
    ALBEDO = (u_dashed < -6.0) ? vec3(color.g) : color.rgb;""")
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
