// Native, off-screen counter test. Only substitute the rendering backend.
#define LANE_TEST
#include "lane_smooth.c"
#include <stdio.h>
#include <assert.h>
#include <string.h>
#include <math.h>

typedef struct {
    unsigned short vt[16];
    int vto, rank;
    unsigned center,left,right;
    unsigned char types[4];
    ID id;
} Lane;
typedef struct {unsigned n;Point pt[6];} Curve;
static struct {Lane lanes[3];Curve l,r;} f;
static unsigned char sv[0x800] __attribute__((aligned(16))),ctx[0x740] __attribute__((aligned(16)));
static Tick clock_ns=1000000000;
static int fills,lines,mode,side_present=1,skip_scene,which,alert;
static float shifts[64],alpha[64],a[32],offset[32],secondA[32],length,base;
static Point first,last;
#define NEAR(x,y) assert(fabsf((x)-(y))<0.0002f)
#define LINK(a,b) (a)=(unsigned)((char*)&(b)-(char*)&(a))
#define LANE(i) ((Ptr)&f.lanes[i].vto)
#define SIDE ((const Line*)&f.l)
#define CLEAR() do {clear_all();mode=0;side_present=1;skip_scene=0;alert=0;which=0;} while(0)
Ptr ego_lane(Ptr p){assert(p==sv);return LANE(which);}
float rainbow(Ptr s){return 0;}
float snow(Ptr s){return 0;}
float left_alert(Ptr s){return alert;}
float right_alert(Ptr s){return 0;}
Tick now_ns(void){return clock_ns;}
void original(Ptr p,Ptr c,int left,const Line *pts,Color color,float dash,float shift,int type){
    assert(p==ctx && c==ctx);
    if(!pts)return;
    assert(lines<32);
    a[lines]=color.a;
    offset[lines]=shift;
    secondA[lines]=1-secondary_loss;
    lines++;
}
void single(Ptr p,Ptr c,const Line *l,Color col,float tag,float shift){
    assert(p==ctx && c==ctx && l->n==2 && fills<64);
    assert(col.a>0 && col.a<=.34001f);
    assert(tag<-10 && tag>-18 && col.r>0 && col.r<1);
    assert(l->pt[1].v[0]>l->pt[0].v[0]);
    if(!fills)first=l->pt[0];
    last=l->pt[1];
    length+=l->pt[1].v[0]-l->pt[0].v[0];
    shifts[fills]=shift;alpha[fills++]=col.a;
}
static void setup(void){
    memset(&f,0,sizeof(f));
    for(int i=0;i<3;i++){
        Lane *b=&f.lanes[i];
        *b=(Lane){.vt={26,32,0,4,0,8,12,16,0,24,0,20,21},.vto=32,.rank=i+1,.id=i+100};
        LINK(b->left,f.l);LINK(b->right,f.r);
    }
    f.l.n=f.r.n=3;
    for(int i=0;i<3;i++){
        f.l.pt[i]=(Point){{20*i,20,1.8f,0,0,0,0}};
        f.r.pt[i]=(Point){{20*i,20,-1.8f,0,0,0,0}};
    }
    *(Ptr*)(ctx+0x708)=sv;*(Ptr*)(ctx+0x6f8)=ctx;
    *(float*)(sv+0x4a4)=*(float*)(sv+0x480)=1;
    base=.3f;
}
void stock_scene(Ptr r,Ptr c){
    if(skip_scene)return;
    float left,right;
    start_frame(sv,&left,&right,.3f);
    if(mode==2){ // both translated sides, two successive copies each
        for(int s=0;s<2;s++)for(int k=1;k<=2;k++)
            mapped(ctx,c,s,SIDE,(Color){1,1,1,base*frame.side[s]},0,(s?-1:1)*k*3.6f,4,k-1,3.6f);
        return;
    }
    if(mode==3){
        paint(ctx,c,1,SIDE,(Color){1,1,1,base},0,0,4,LANE(1));
        return;
    }
    if(mode==1){
        paint(ctx,c,1,SIDE,(Color){1,1,1,base},0,0,4,LANE(0));
        paint(ctx,c,0,(const Line*)&f.r,(Color){1,1,1,base},0,0,4,LANE(0));
        return;
    }
    // An independent, valid ego stripe keeps this ordinary frame alive.
    if(mode!=4)paint(ctx,c,0,(const Line*)&f.r,(Color){1,1,1,base},0,0,4,LANE(0));
    if(side_present)paint(ctx,c,1,SIDE,(Color){1,1,1,base*left},0,0,5,LANE(1));
}
static void tick(int ms){
    fills=lines=0;length=0;
    clock_ns+=(Tick)ms*1000000;
    draw_frame(0,ctx);
    NEAR(secondary_loss,0);
}
static void settle(void){for(int i=0;i<20;i++)tick(16);}
int main(void){
    CLEAR();setup();settle();assert(fills==2 && lines==2);
    NEAR(alpha[0],.20f);NEAR(length,40);
    f.r.pt[1].v[0]=20.06f; tick(16);assert(fills==3);NEAR(length,40);
    f.r.pt[1].v[0]=29; tick(16);assert(fills==3);NEAR(length,40);
    f.r.n=2;f.r.pt[1].v[0]=40;
    f.r.pt[0].v[1]=f.r.pt[1].v[1]=40;
    tick(16);assert(fills==2);NEAR(length,40);
    f.r.pt[0].v[0]=5;f.r.pt[1].v[0]=31;tick(16);
    NEAR(first.v[0],5);NEAR(last.v[0],31);NEAR(length,26);
    f.r.pt[0].v[0]=50;f.r.pt[1].v[0]=90;tick(16);assert(!fills);
    puts("PASS longitudinal intersections: 6 cm, 9 m, 3:2, partial, disjoint");
    setup();
    f.r.n=2;
    f.r.pt[0]=(Point){{0,40,-1.8f,0,0,0,0}};
    f.r.pt[1]=(Point){{40,40,0.2f,4,0,0,0}};
    for(int k=0;k<=2;k++){
        f.l.pt[k].v[2]=1.8f+.5f*k*k; f.l.pt[k].v[3]=k;
    }
    tick(16);assert(fills==2);NEAR(last.v[2],2);NEAR(last.v[3],2);
    f.l.pt[1].v[0]=0;tick(16);assert(fills==1);
    f.l.pt[1].v[2]=NAN;tick(16);assert(!fills);
    puts("PASS curved Hermite endpoints, scaled tangent, degenerate and invalid input");
    CLEAR();setup();mode=1;settle();assert(lines==2 && fills==2);NEAR(alpha[0],.34f);
    mode=0;settle();
    *(float*)(sv+0x4a4)=0;tick(16);
    NEAR(a[1],.18f);NEAR(alpha[0],.12f);NEAR(secondA[1],.6f);
    *(float*)(sv+0x4a4)=.5f;tick(16);NEAR(a[1],.24f);NEAR(secondA[1],.8f);
    puts("PASS ego stripe pair, steady side floor 0.60 and mid 0.80, double mark");
    CLEAR();setup();mode=2;settle();assert(fills==8 && lines==4);
    NEAR(shifts[0],1.8f);NEAR(shifts[2],5.4f);
    NEAR(shifts[4],-1.8f);NEAR(shifts[6],-5.4f);
    NEAR(offset[0],3.6f);NEAR(offset[1],7.2f);NEAR(offset[2],-3.6f);NEAR(offset[3],-7.2f);
    puts("PASS 2 translated lanes on each side, center offsets +/-1.8 and +/-5.4 m");
    CLEAR();setup();*(float*)(sv+0x4a4)=0;float prev=0;
    for(int k=0;k<16;k++){
        tick(16);assert(fills==2 && lines==2 && a[1]+1.e-6f>=prev);
        NEAR(alpha[0]/.12f,a[1]/.18f);NEAR(secondA[1],a[1]/base);
        prev=a[1];
    }
    NEAR(prev,.18f);
    side_present=0;tick(90);assert(lines==2 && fills==2);
    NEAR(a[1],.09f);NEAR(alpha[0],.06f);NEAR(secondA[1],.30f);
    side_present=1;tick(30);assert(a[1]>.09f && a[1]<.18f);
    settle();side_present=0;tick(90);tick(91);assert(!fills && lines==1);
    puts("PASS synchronized rise, half-fall, reversal and retirement at 180 ms");
    side_present=1;settle();f.lanes[1].vt[7]=0;tick(90);
    assert(lines==2 && fills==2);NEAR(alpha[0],.06f);NEAR(a[1],.18f);
    tick(91);assert(!fills && lines==2);
    setup();settle();skip_scene=1;tick(16);assert(!lines && !fills);
    skip_scene=0;side_present=0;tick(16);assert(lines==1 && !fills);
    side_present=1;settle();side_present=0;tick(250);assert(lines==1 && !fills);
    side_present=1;settle();side_present=0;mode=4;tick(16);assert(!lines && !fills);
    setup();mode=0;side_present=1;settle();side_present=0;alert=1;tick(16);assert(lines==1 && !fills);
    puts("PASS lost inner edge, rejected frame, long gap, empty input and alert");
    CLEAR();setup();mode=3;settle();which=1;tick(10);NEAR(alpha[0],.20f);
    tick(175);NEAR(alpha[0],.27f);tick(175);NEAR(alpha[0],.34f);
    puts("PASS 350 ms ego identity transition");
    CLEAR();setup();mode=1;settle();base=.001f;tick(16);
    assert(fills==2 && alpha[0]>0 && alpha[0]<.001f);
    base=.3f;tick(300);NEAR(alpha[0],.34f);NEAR(a[0],.3f);
    puts("PASS near-zero stroke opacity and slow-frame recovery");
    return 0;
}
