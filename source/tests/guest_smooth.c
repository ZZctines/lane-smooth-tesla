// Small headless check: link just the actual lane instructions with C draw counters.
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/reboot.h>
#include <unistd.h>
#include <sys/wait.h>
#include <string.h>
typedef unsigned char byte;
typedef struct{float p[7];} Point;
typedef struct{unsigned n;Point p[4];} Spline;
typedef struct{
    unsigned short vt[13],pad[3];
    int vtOff,idx;
    unsigned center,left,right;
    byte leftType,rightType,pad2[2];
    unsigned long id;
} Lane;
typedef struct{
    unsigned short vt[4];unsigned vtOff,lanes,n,off[5];
    Lane lane[5];Spline curves[11];
} Frame;
typedef struct{float r,g,b,a;} Color;
static Frame frame;
static byte sv[0x3000] __attribute__((aligned(16))),ctx[0x800] __attribute__((aligned(16))),tracker[0x300];
static void *vt[64],*obj=vt;
static int recent=1,countMap=3, fills, strokes, maps, gold;
static float mapOffset[24],mapOpacity[24],inks[48],maxAlpha,secondAlpha;
static int64_t now=1000000000;
#define LINK(a,b) (a)=(byte*)&(b)-(byte*)&(a)
#define NEAR(x,y) assert(fabsf((x)-(y))<.001f)
float test_width(void){return 3.6f;}
int nmap(void){return countMap;}
int fresh(void){return recent;}
int64_t tick(void){return now;}
void *get_ego(void){return &frame.lane[2].vtOff;}
Color color(void){return (Color){.8f,.8f,.8f,1};}
extern void run(void*,void*);
void emit(void*p, void*c,const Spline*s,Color col,float dash,float shift){
    assert(p==&obj && c==ctx && s && s->n>=2);
    if(dash < -10){
        fills++;
        if(fabsf(shift)>.1f){
            assert(maps<24);mapOffset[maps]=shift;mapOpacity[maps++]=col.a;
        }
        if(col.a>maxAlpha)maxAlpha=col.a;
    }else{
        assert(strokes<48);
        if(col.b==0 && col.r>.89f)gold++;
        inks[strokes++]=col.a;
    }
}
void emit_pair(void*p,void*c,const Spline*s,Color a,Color b,float dash,float shift){
    secondAlpha=(a.b==0?b.a:a.a);
    emit(p,c,s,a,dash,shift);emit(p,c,s,b,dash,shift);
}
static void step(int ms){
    now+=ms*1000000;
    fills=strokes=maps=gold=0;maxAlpha=secondAlpha=0;
    run(&obj,ctx);
}
static void report(const char* tag){
    printf("%s fills=%d strokes=%d gold=%d maxA=%.3f second=%.3f maps=%d",tag,fills,strokes,gold,maxAlpha,secondAlpha,maps);
    for(int k=0;k<maps;k+=2)printf(" [%.1f A%.3f]",mapOffset[k],mapOpacity[k]);
    puts("");
}
static void setup(void){
    frame=(Frame){.vt={6,12,4,0},.vtOff=8,.lanes=4,.n=5};
    for(int i=0;i<=10;i++){
        Spline *s=frame.curves+i;
        s->n=3;
        for(int k=0;k<3;k++)
            s->p[k]=(Point){{k*20.f,20,(i-5)*1.8f,0,0,0,0}};
    }
    for(int i=0;i<5;i++){
        Lane*l=frame.lane+i;
        *l=(Lane){.vt={26,32,0,4,0,8,12,16,0,24,0,20,21},.vtOff=32,.idx=i+1,
                  .leftType=i==2?5:4,.rightType=4,.id=100+i};
        LINK(frame.off[i],l->vtOff);LINK(l->left,frame.curves[2*i+2]);
        LINK(l->right,frame.curves[2*i]);LINK(l->center,frame.curves[2*i+1]);
    }
    *(void**)(ctx+0x708)=sv;*(void**)(ctx+0x6f8)=&obj;*(void**)(ctx+0x700)=sv;
    *(void**)(ctx+0x6e8)=tracker;*(void**)(ctx+0x80)=&frame.vtOff;
    *(void**)(sv+0x70)=get_ego();sv[0x2bf4]=3;
}
int main(void){
    setbuf(stdout,NULL);setbuf(stderr,NULL);
    puts("QEMU lane assembly check");
    int fd[2],status=0;if(pipe(fd)!=0)abort();int child=fork();assert(child>=0);
    if(!child){
        close(fd[0]);dup2(fd[1],1);close(fd[1]);
        execl("/lib64/ld-linux-x86-64.so.2","ld-linux-x86-64.so.2","--list","/viz.so",(char*)0);
        _exit(2);
    }
    close(fd[1]);static char result[32768];int n=0,z;
    while((z=read(fd[0],result+n,sizeof(result)-1-n))>0)n+=z;
    close(fd[0]);waitpid(child,&status,0);
    if(status || strstr(result,"not found"))puts(result);
    assert(!status && !strstr(result,"not found") && strstr(result,"libQtCore"));
    puts("PASS INFOZ ld-linux dependency list");
    setup();step(16);report("begin");
    for(int k=0;k<20;k++)step(16);
    report("steady");
    assert(fills==14 && strokes==9 && gold==1 && maps==4);
    NEAR(maxAlpha,.34f);NEAR(secondAlpha,1);
    NEAR(mapOpacity[0],.12f);NEAR(mapOffset[0],-1.8f);NEAR(mapOffset[2],1.8f);
    countMap=4;step(16);for(int i=0;i<16;i++)step(16);
    report("two per side");
    assert(fills==18 && strokes==11 && maps==8);
    NEAR(mapOffset[2],-5.4f);NEAR(mapOffset[6],5.4f);
    countMap=3;step(90);step(95);
    frame.curves[0].p[1].p[0]=20.06f;step(16);report("mismatch");assert(fills==15);
    frame.curves[0].n=2;frame.curves[0].p[1].p[0]=40;step(16);
    report("unequal");assert(fills==13);
    countMap=2;step(90);report("fall");NEAR(mapOpacity[0],.06f);
    step(91);report("gone");assert(!maps);
    recent=0;step(16);report("invalid");assert(!strokes && !fills);
    recent=1;sv[0x2bf4]=1;step(16);report("park");assert(!strokes && !fills);
    puts("PASS actual x86 lane loop and parameters");
    reboot(RB_POWER_OFF);
    return 0;
}
