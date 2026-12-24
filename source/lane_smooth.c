// Offline INFOZ 2026.26.200.11 renderer. One render thread, no vehicle I/O.
// Supplied points are cubic Hermite knots: X, dX, Y, dY, Z, dZ, auxiliary.
// Only short copies of already submitted geometry survive a frame, never the
// message, scene, material or pool pointers.
typedef const unsigned char *Ptr;
typedef unsigned long long ID;
typedef long long Tick;
typedef struct {float r,g,b,a;} Color;
typedef struct {float v[7];} Point;
typedef struct {unsigned n; Point pt[];} Line;
typedef struct {unsigned n; Point pt[2];} Pair;
typedef struct {Pair pair; float w0,w1;} Strip;
extern Ptr ego_lane(Ptr);
extern float rainbow(Ptr),snow(Ptr),left_alert(Ptr),right_alert(Ptr);
extern Tick now_ns(void);
extern void original(Ptr,Ptr,int,const Line*,Color,float,float,int);
extern void single(Ptr,Ptr,const Line*,Color,float,float);
extern void stock_scene(Ptr,Ptr);

#ifndef LANE_TEST
// Restore just the displaced instructions. Ordinary lines arrive with their
// Type 4 lane in r13. The two map loops supply the existing side count in ebp,
// signed translation in xmm3 and the actual loop width at caller rsp+0x20.
__asm__(".text\n"
        ".global stock_scene,weights,side,ego,ego_right,map_side,gold,second\n"
        "stock_scene: push %r15\n push %r14\n push %r13\n jmp resume_scene\n"
        "weights: lea 0x80(%rsp),%rsi\n lea 0x5c(%rsp),%rdx\n"
        "vmovss 0xd4(%rsp),%xmm0\n jmp start_frame\n" // original theme alpha
        "side: vmovaps %xmm3,%xmm2\n jmp 1f\n"
        "ego_right: vmovq 32(%rsp),%xmm1\n jmp 1f\n"
        "ego: vmovq 48(%rsp),%xmm1\n"
        "1: mov %r13,%r9\n jmp paint\n"
        "map_side: mov %r15,%rsi\n mov %ebp,%r9d\n vmovss 40(%rsp),%xmm4\n jmp mapped\n"
        "gold: vmovq .Lrg(%rip),%xmm0\n"
        "vinsertps $1,%xmm1,%xmm1,%xmm1\n"
        "mov 0x708(%rsi),%rdi\n ret\n"
        ".Lrg: .float 0.898039216,0.662745098\n"
        // The stock second stripe has an independent color. Preserve flags
        // from 'test r13b' for the following side selector.
        "second: vmovaps %xmm4,8(%rsp)\n"
        "vmovss 20(%rsp),%xmm0\n"
        "vmulss secondary_loss(%rip),%xmm0,%xmm1\n"
        "vsubss %xmm1,%xmm0,%xmm0\n"
        "vmovss %xmm0,20(%rsp)\n ret\n");
#endif

enum { SIDES=10, TRACKS=2+2*SIDES, SAVE=64, MAX_KNOTS=1024 };
#define RISE 0.240f
#define FALL 0.180f
#define MIN_SIDE 0.60f
typedef struct {
    ID owner;
    int seen,left,type;
    float linePhase,fillPhase,dash,shift,fillScale,fillShift,sideScale;
    Color color;
    unsigned spans;
    Strip saved[SAVE];
    struct {unsigned n; Point pt[SAVE];} line;
} Track;
static Track tracks[TRACKS];
static struct {
    Tick last,changed;
    ID ego,previous;
    float dt,side[2],egoMix,paletteAlpha;
    float incomingLine,incomingFill,outgoingLine,outgoingFill;
    int active,usable,changedLane,allowFill,seen;
} frame;
volatile float secondary_loss;
static Ptr slot(Ptr p,int offset){
    if(!p)return 0;
    Ptr v=p-*(const int*)p;
    unsigned n=offset<*(const unsigned short*)v?*(const unsigned short*)(v+offset):0;
    return n?p+n:0;
}
static const Line *edge(Ptr p,int offset){
    Ptr ref=slot(p,offset);
    return ref?(const Line*)(ref+*(const unsigned*)ref):0;
}
static ID ident(Ptr p){
    Ptr v=slot(p,18);
    ID id=v?*(const ID*)v:0;
    return id==~0ULL?0:id;
}
static int rank_of(Ptr p){
    Ptr v=slot(p,6);
    return v?*(const int*)v:0;
}
static float clamp01(float v){return v>0?(v<1?v:1):0;}
static float ease(float v){v=clamp01(v);return v*v*(3-2*v);}
static float step_phase(float *v,int up){
    *v=clamp01(*v+frame.dt*(up?1.f/RISE:-1.f/FALL));
    return ease(*v);
}
static void discard_track(Track *t){
    t->owner=0;t->linePhase=t->fillPhase=0;t->spans=t->line.n=0;t->seen=0;
}
static void clear_all(void){
    for(unsigned i=0;i<TRACKS;i++)discard_track(tracks+i);
    frame.last=frame.changed=0;frame.previous=frame.ego=0;
}
void start_frame(Ptr sv,float *left,float *right,float paletteAlpha){
    Tick t=now_ns();
    Tick elapsed=frame.last && t>=frame.last?t-frame.last:16666667;
    if(!frame.last || t<frame.last || t-frame.last>=180000000LL)clear_all();
    // A slow frame retires old geometry without pinning new lines at 1/60 s.
    frame.dt=(float)elapsed*1.e-9f;
    frame.paletteAlpha=paletteAlpha;
    frame.last=t;frame.active=1;
    frame.allowFill=rainbow(sv)<=0 && snow(sv)<=0;
    frame.usable=frame.allowFill && !(left_alert(sv)>0 || right_alert(sv)>0);
    frame.seen=0;
    ID self=ident(ego_lane(sv));
    frame.changedLane=frame.ego!=self;
    if(frame.changedLane){
        frame.previous=frame.ego;
        frame.changed=self && frame.ego?t:0;
        frame.ego=self;
        // During a lane change the same lane moves between relative slots.
        // Carry over phases, not geometry, regardless of the new submission order.
        frame.incomingLine=frame.incomingFill=frame.outgoingLine=frame.outgoingFill=0;
        for(int i=0;i<TRACKS;i++){
            Track *t=tracks+i;
            if(!t->owner)continue;
            if(t->owner==self){
                frame.incomingLine=t->linePhase;
                if(t->spans)frame.incomingFill=t->fillPhase;
            }else if(t->owner==frame.previous){
                frame.outgoingLine=t->linePhase;
                if(t->spans)frame.outgoingFill=t->fillPhase;
            }
        }
    }
    frame.egoMix=frame.changed?clamp01((float)(t-frame.changed)/350000000.f):1;
    // Keep both original interpolation sources. Their steady-state floor
    // never applies to the time-varying visibility of a new or retiring line.
    *left=frame.side[1]=MIN_SIDE+(1-MIN_SIDE)*ease(*(const float*)(sv+0x4a4));
    *right=frame.side[0]=MIN_SIDE+(1-MIN_SIDE)*ease(*(const float*)(sv+0x480));
    for(int i=0;i<TRACKS;i++)tracks[i].seen=0;
}

static int valid(const Line *l){
    if(!l || l->n<2 || l->n>MAX_KNOTS)return 0;
    for(unsigned i=0;i<l->n;i++)
        for(int k=0;k<7;k++)if(!__builtin_isfinite(l->pt[i].v[k]))return 0;
    return 1;
}
static float hermite(const float *a,const float *b,float u,float *slope){
    float d=b[0]-a[0],q=3*d-2*a[1]-b[1],c=a[1]+b[1]-2*d;
    if(slope)*slope=a[1]+u*(2*q+3*c*u);
    return a[0]+u*(a[1]+u*(q+c*u));
}
static float parameter(const float *a,const float *b,float x){
    if(x<=a[0])return 0;
    if(x>=b[0])return 1;
    float dx=b[0]-a[0];
    if(a[1]==dx && b[1]==dx)return (x-a[0])/dx;
    // Evaluate the original spline, not linear interpolation of the Y values.
    float lo=0,hi=1;
    for(int i=0;i<19;i++){
        float m=(lo+hi)*.5f;
        if(hermite(a,b,m,0)<x)lo=m;else hi=m;
    }
    return (lo+hi)*.5f;
}
static void slice(const Point *p,float x0,float x1,Point out[2]){
    const float *a=p[0].v,*b=p[1].v;
    if(a[0]==x0 && b[0]==x1){out[0]=p[0];out[1]=p[1];return;}
    float u0=parameter(a,b,x0),u1=parameter(a,b,x1);
    for(int j=0;j<2;j++){
        float *v=out[j].v;
        for(int k=0;k<6;k+=2){
            v[k]=hermite(a+k,b+k,j?u1:u0,v+k+1);
            v[k+1]*=u1-u0;  // tangent with respect to this subinterval
        }
        v[0]=j?x1:x0;v[6]=0;
    }
}
static int strip(const Point *l,const Point *r,float x0,float x1,Strip *s){
    Point a[2],b[2];slice(l,x0,x1,a);slice(r,x0,x1,b);
    s->pair.n=2;
    for(int j=0;j<2;j++){
        float w=(a[j].v[2]-b[j].v[2])*.5f;
        if(!(w>0 && w<4))return 0;
        if(j)s->w1=w;else s->w0=w;
        for(int k=0;k<7;k++){
            float v=(a[j].v[k]+b[j].v[k])*.5f;
            if(!__builtin_isfinite(v))return 0;
            s->pair.pt[j].v[k]=v;
        }
    }
    return 1;
}
static void submit(Ptr p,Ptr ctx,const Strip *s,float alpha,float shift){
    if(alpha>0)single(p,ctx,(const Line*)&s->pair,
        (Color){s->w1*.25f,.58f,.58f,alpha},-10.f-2*s->w0,shift);
}
static void tail_fill(Ptr p,Ptr ctx,Track *t){
    float a=step_phase(&t->fillPhase,0)*t->fillScale;
    if(!t->fillPhase)t->spans=0;
    for(unsigned i=0;i<t->spans;i++)submit(p,ctx,t->saved+i,a,t->fillShift);
}
// Sweep both knot lists once. Pair by the common longitudinal interval only.
// No equal-count or pairwise longitudinal tolerance test, no extrapolation.
static void fill(Ptr p,Ptr ctx,Track *t,const Line *l,const Line *r,
                 float scale,float shift,float width){
    if(!frame.allowFill){t->spans=0;t->fillPhase=0;return;}
    if(!l || (!width && !r)){
        if(frame.usable && !frame.changedLane)tail_fill(p,ctx,t);
        else {t->spans=0;t->fillPhase=0;}
        return;
    }
    t->spans=0;
    if(!valid(l) || (!width && (l==r || !valid(r)))){t->fillPhase=0;return;}
    unsigned i=0,j=0,n=0;
    float a=0;
    t->fillScale=scale;t->fillShift=shift;
    while(i+1<l->n && (width || j+1<r->n)){
        const Point *u=l->pt+i;
        Strip s;
        float x0=u[0].v[0],x1=u[1].v[0];
        if(width){
            i++;
            if(!(x1>x0))continue;
            s=(Strip){{2,{u[0],u[1]}},width*.5f,width*.5f};
        }else{
            const Point *v=r->pt+j;
            float y0=v[0].v[0],y1=v[1].v[0];
            if(!(x1>x0)){i++;continue;}
            if(!(y1>y0)){j++;continue;}
            i+=x1<=y1;j+=y1<=x1;
            float lo=x0>y0?x0:y0,hi=x1<y1?x1:y1;
            if(!(hi>lo) || !strip(u,v,lo,hi,&s))continue;
        }
        if(!n)a=step_phase(&t->fillPhase,1)*scale;
        if(n<SAVE)t->saved[n]=s;
        n++;
        submit(p,ctx,&s,a,shift);
    }
    if(!n)t->fillPhase=0;
    t->spans=n<=SAVE?n:0;
}

// paint() receives a color with the side strength already applied. Add only
// the presence envelope to that color. The second stripe is colored by Godot.
static void line(Ptr p,Ptr ctx,int left,const Line *pts,Color c,float dash,
                 float shift,int type,float visibility,float side){
    c.a*=visibility;
    if(type==5)secondary_loss=1-visibility*side;
    original(p,ctx,left,pts,c,dash,shift,type);
    if(type==5)secondary_loss=0;
}
static Track overflow;
static void render(Ptr p,Ptr ctx,int left,const Line *pts,Color c,float dash,
                   float shift,int type,Ptr lane,int count,float width){
    Ptr sv=*(const Ptr*)(ctx+0x708),self=ego_lane(sv);
    int map=!lane,ego=!map && lane==self;
    long long pos=map?(long long)count+1:(long long)rank_of(lane)-rank_of(self);
    if(pos<0)pos=-pos;
    long long key=ego?left:(pos?2*pos+left:TRACKS);
    Track *t=key>=0 && key<TRACKS?tracks+key:&overflow;
    if(t->seen)t=&overflow;
    if(!pts || !pts->n || c.a==0)return;
    if(!valid(pts) || !(c.a>0) || !__builtin_isfinite(shift)){
        discard_track(t);
        return;
    }
    if(t==&overflow){discard_track(t);t->linePhase=t->fillPhase=1;}
    t->owner=ident(lane);
    if(frame.changedLane && frame.previous && frame.ego && !map){
        if(ego && frame.incomingLine>0){
            t->linePhase=frame.incomingLine;t->fillPhase=frame.incomingFill;
        }else if(t->owner==frame.previous && frame.outgoingLine>0){
            t->linePhase=frame.outgoingLine;t->fillPhase=frame.outgoingFill;
        }
    }
    if(!frame.usable)t->linePhase=t->fillPhase=1;
    t->seen=frame.seen=1;
    float side=ego?1:frame.side[left];
    // Preserve steady colors but follow the last quarter of the incoming
    // opacity. This prevents a nearly transparent stroke carrying a full
    // gray strip. The ordinary lateral factor has a maximum of 0.6.
    float nominal=frame.paletteAlpha*(ego?1.f:.6f)*side;
    if(nominal>0)side*=ease(c.a/(.25f*nominal));
    float v=step_phase(&t->linePhase,1);
    t->left=left;t->color=c;t->dash=dash;t->shift=shift;t->type=type;t->sideScale=side;
    t->line.n=pts->n<=SAVE?pts->n:0;
    for(unsigned i=0;i<t->line.n;i++)t->line.pt[i]=pts->pt[i];
    if(map){
        // The outer template is shifted by +/- k * width. Fill the interval
        // between the last two copies, never the template's original lane.
        if(width>1.5f && width<8 && (left?-shift:shift)>0){
            float center=shift+(left?.5f:-.5f)*width;
            fill(p,ctx,t,pts,0,.20f*side,center,width);
        }else {t->spans=0;t->fillPhase=0;}
    }else if(!ego || left){
        float mix=ego?frame.egoMix:(frame.previous && ident(lane)==frame.previous?1-frame.egoMix:0);
        fill(p,ctx,t,edge(lane,12),edge(lane,14),(.20f+.14f*mix)*side,0,0);
    }
    line(p,ctx,left,pts,c,dash,shift,type,v,side);
}
void paint(Ptr p,Ptr ctx,int left,const Line *pts,Color c,float dash,float shift,int type,Ptr lane){
    render(p,ctx,left,pts,c,dash,shift,type,lane,0,0);
}
void mapped(Ptr p,Ptr ctx,int left,const Line *pts,Color c,float dash,float shift,int type,int count,float width){
    render(p,ctx,left,pts,c,dash,shift,type,0,count,width);
}
void draw_frame(Ptr renderer,Ptr ctx){
    frame.active=0;
    stock_scene(renderer,ctx);  // honors stock freshness, gear, mode and UI checks
    if(!frame.active || !frame.seen){clear_all();return;}
    Ptr p=*(const Ptr*)(ctx+0x6f8);
    for(int i=0;i<TRACKS;i++){
        Track *t=tracks+i;
        if(t->seen)continue;
        if(!frame.usable || !p || frame.changedLane || !t->line.n){discard_track(t);continue;}
        float v=step_phase(&t->linePhase,0);
        if(!v){discard_track(t);continue;}
        tail_fill(p,ctx,t);
        line(p,ctx,t->left,(const Line*)&t->line,t->color,t->dash,t->shift,t->type,v,t->sideScale);
    }
}
