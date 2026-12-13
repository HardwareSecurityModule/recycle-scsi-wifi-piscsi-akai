#include <windows.h>
#include <stdio.h>
#undef NDEBUG
#include <assert.h>
typedef DWORD (__cdecl *send_fn)(BYTE *);
typedef DWORD (WINAPI *info_fn)(void);
static const BYTE expected[]={
#include "build/sine.inc"
};
static DWORD transfer(send_fn send,BYTE *p,BYTE op,DWORD size,BYTE bulk) {
    p[3]=op==12 ? 0x54 : 0x4c;
    memcpy(p+12,&size,4);
    p[48]=op;
    p[50]=0;
    p[51]=op==13 ? 0 : (BYTE)(size>>8);
    p[52]=op==13 ? 0 : (BYTE)size;
    p[53]=bulk;
    return send(p);
}
int main(void) {
    HMODULE m=LoadLibraryA("wnaspi32.dll");
    if (!m) return 1;
    send_fn send=(send_fn)(void *)GetProcAddress(m,"SendASPI32Command");
    info_fn info=(info_fn)(void *)GetProcAddress(m,"GetASPI32SupportInfo");
    if (!send || !info) { puts("Missing exports"); return 2; }
    assert(info()==0x101);
    BYTE p[96]={0}, buf[512]={0};
    assert(send(p)==1 && p[8]==1 && p[9]==7);
    p[0]=1; p[8]=5; p[9]=0;
    assert(send(p)==0x82);
    p[8]=6;
    assert(send(p)==1 && p[10]==3);
    memset(p,0,sizeof p);
    HANDLE event=CreateEventA(NULL,FALSE,FALSE,NULL);
    BYTE *data=buf;
    memcpy(p+16,&data,4);
    memcpy(p+24,&event,4);
    p[0]=2; p[3]=0x48; p[8]=6; p[12]=40; p[21]=6; p[48]=0x12; p[52]=36;
    assert(send(p)==1 && buf[0]==3 && !memcmp(buf+8,"AKAI EMIS3000XL SAMPLER 2.00",28) && !buf[36]);
    assert(WaitForSingleObject(event,100)==WAIT_OBJECT_0);
    p[48]=0x0c; p[3]=16; p[12]=6;
    assert(send(p)==4 && p[23]==2);
    p[21]=17;
    assert(send(p)==0xe0);
    p[21]=6; p[3]=0x44; p[12]=0;
    memcpy(p+48,"\x09\x00\x01\x01\x00\x00",6);
    assert(send(p)==1 && WaitForSingleObject(event,100)==WAIT_OBJECT_0);
    p[3]=0x54; p[12]=6;
    memcpy(p+48,"\x0c\x00\x00\x00\x06\x00",6);
    memcpy(buf,"\xf0\x47\x00\x00\x48\xf7",6);
    assert(send(p)==1 && !p[12]);
    p[3]=0x4c; p[12]=3;
    memcpy(p+48,"\x0d\x00\x00\x00\x00\x00",6);
    assert(send(p)==1 && buf[2]==21 && !p[12]);
    p[48]=14; p[52]=22; p[12]=22;
    assert(send(p)==4);
    p[52]=21; p[12]=21;
    assert(send(p)==1 && buf[3]==1 && buf[5]==40 && buf[20]==0xf7);
    p[12]=21;
    assert(send(p)==4);
    for (BYTE fn=2; fn<=4; fn+=2) {
        p[3]=0x54; p[12]=6; p[48]=12; p[52]=6;
        memcpy(buf,"\xf0\x47\x00\x00\x48\xf7",6);
        buf[3]=fn;
        assert(send(p)==1);
        DWORD length=fn==4 ? 20 : 8;
        assert(transfer(send,p,13,3,0)==1 && buf[2]==length);
        assert(transfer(send,p,14,length,0)==1 && buf[3]==fn+1 && buf[length-1]==0xf7);
        if (fn==4) {
            assert(buf[5]==1 && !buf[6] && !memcmp(buf+7,"\x1d\x13\x18\x0f",4));
        } else assert(!buf[5] && !buf[6]);
    }
    memcpy(buf,"\xf0\x47\x00\x0a\x48\x00\x00\xf7",8);
    assert(transfer(send,p,12,8,0)==1);
    assert(transfer(send,p,13,3,0)==1 && buf[1]==1 && buf[2]==136);
    assert(transfer(send,p,14,392,0)==1 && buf[3]==11 && buf[391]==0xf7);
    assert(buf[7+27*2]==1 && buf[7+138*2]==4);
    memcpy(buf,"\xf0\x47\x00\x2b\x48\x00\x00\x00\x00\x00\x40\x01\xf7",13);
    assert(transfer(send,p,12,13,0)==1);
    assert(transfer(send,p,14,397,0)==1 && buf[3]==0x2c && buf[396]==0xf7);
    BYTE packet[18]={240,71,0,12,72,0,0,0,0,0,0,0,2,0,0,1,0,247};
    memcpy(buf,packet,18);
    buf[7]=1;
    assert(transfer(send,p,12,18,0)==4);
    buf[7]=0;
    assert(transfer(send,p,12,18,0)==1);
    assert(transfer(send,p,13,3,128)==1 && buf[1]==2 && !buf[2]);
    assert(transfer(send,p,14,256,128)==1 && !memcmp(buf,expected,256));
    assert(transfer(send,p,14,512,128)==4);
    assert(transfer(send,p,14,256,128)==1 && !memcmp(buf,expected+256,256));
    assert(transfer(send,p,14,2,128)==4);
    p[53]=0; p[51]=0;
    p[3]=0x44; p[12]=0;
    memcpy(p+48,"\x09\x00\x00\x00\x00\x00",6);
    assert(send(p)==1);
    p[3]=0x4c; p[12]=3; p[48]=13;
    assert(send(p)==4);
    CloseHandle(event);
    FreeLibrary(m);
    puts("PASS: exports, adapter, discovery, SINE list, headers and 512 PCM bytes, XL inquiry, event, Akai mode and status, rejected command, invalid CDB");
    return 0;
}
