// Replay ReCycle's observed Receive sequence through the real x86 DLL.
#define main offline_main
#include "../tests/test.c"
#undef main
#include <stdlib.h>

static DWORD read_reply(send_fn send,BYTE *p,BYTE *buf) {
    assert(transfer(send,p,13,3,0)==1);
    DWORD size=((DWORD)buf[0]<<16)|(buf[1]<<8)|buf[2];
    assert(size && size<=65535);
    assert(transfer(send,p,14,size,0)==1);
    return size;
}

int main(int argc,char **argv) {
    if (argc<2 || !getenv("RECYCLE_PI")) return 1;
    HMODULE m=LoadLibraryA("wnaspi32.dll");
    assert(m);
    send_fn send=(send_fn)(void *)GetProcAddress(m,"SendASPI32Command");
    assert(send);
    BYTE p[96]={0}, *buf=malloc(65536);
    assert(buf);
    memcpy(p+16,&buf,4);
    p[0]=2; p[8]=6; p[21]=6;
    memcpy(p+48,"\x09\x00\x01\x01\x00\x00",6);
    assert(send(p)==1);
    memcpy(buf,"\xf0\x47\x00\x04\x48\xf7",6);
    assert(transfer(send,p,12,6,0)==1);
    DWORD size=read_reply(send,p,buf);
    int entries=buf[5]+128*buf[6];
    assert(size==8+12u*entries && buf[3]==5 && buf[size-1]==247);
    BYTE *list=malloc(size);
    assert(list);
    memcpy(list,buf,size);
    printf("Read %d resident samples\n",entries);
    for (int arg=1;arg<argc;arg++) {
        int index=0;
        for (;index<entries;index++) {
            char name[13]={0};
            for (int j=0;j<12;j++) name[j]="0123456789 ABCDEFGHIJKLMNOPQRSTUVWXYZ#+-."[list[7+12*index+j]];
            for (int j=11;j>=0 && name[j]==' ';j--) name[j]=0;
            if (!strcmp(argv[arg],name)) break;
        }
        assert(index<entries);
        BYTE header[13]={240,71,0,43,72,index&127,index>>7,0,0,0,64,1,247};
        memcpy(buf,header,13);
        assert(transfer(send,p,12,13,0)==1);
        assert(read_reply(send,p,buf)==397 && buf[3]==44 && buf[396]==247);
        BYTE h[192];
        for (int i=0;i<192;i++) h[i]=buf[12+i*2]|(buf[13+i*2]<<4);
        assert(!memcmp(h+3,list+7+12*index,12));
        DWORD frames;
        memcpy(&frames,h+26,4);
        BYTE packet[18]={240,71,0,12,72,index&127,index>>7,0,0,0,0,0,0,0,0,1,0,247};
        for (int i=0;i<4;i++) packet[11+i]=(frames>>(7*i))&127;
        memcpy(buf,packet,18);
        assert(transfer(send,p,12,18,0)==1);
        DWORD hash=2166136261u;
        for (DWORD off=0;off<frames*2;) {
            DWORD n=frames*2-off;
            if (n>16382) n=16382;
            assert(transfer(send,p,14,n,128)==1);
            if (!strcmp(argv[arg],"SINE")) assert(frames==256 && !memcmp(buf,expected,512));
            for (DWORD i=0;i<n;i++) hash=(hash^buf[i])*16777619u;
            off+=n;
        }
        printf("%s index=%d frames=%lu bytes=%lu fnv=%08lx\n",argv[arg],index,frames,frames*2,hash);
    }
    p[3]=0x44;
    memcpy(p+48,"\x09\x00\x00\x00\x00\x00",6);
    assert(send(p)==1);
    free(buf);
    free(list);
    FreeLibrary(m);
    return 0;
}
