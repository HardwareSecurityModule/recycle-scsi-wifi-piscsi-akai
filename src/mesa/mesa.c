// Derived from ReCycle-PiSCSI 0.3.0, Apache-2.0. XP/ASPI changes 2026-12-16.
#include <stdlib.h>
// Virtual ASPI adapter. Only named sample downloads can reach hardware.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <stdarg.h>
#include <stddef.h>

typedef struct {
    BYTE command, status, adapter, flags;
    DWORD reserved;
} Header;
typedef struct {
    Header h;
    BYTE target, lun;
    WORD reserved;
    DWORD length;
    BYTE *data;
    BYTE sense_length, cdb_length, host_status, target_status;
    void *notify;
    BYTE padding[20], cdb[16];
} Request;

_Static_assert(sizeof(void *) == 4 && offsetof(Request,cdb) == 48, "ASPI32 layout");
enum { OK=1, ERROR_SCSI=4, BAD_COMMAND=0x80, BAD_ADAPTER=0x81,
       ABSENT=0x82, INVALID=0xe0 };
enum { POST=1, RESIDUAL=4, DIR_IN=8, DIR_OUT=16, EVENT=64 };

static void trace(const char *fmt, ...) {
    WCHAR path[MAX_PATH];
    char line[1024];
    DWORD n = GetModuleFileNameW(NULL,path,MAX_PATH);
    if (!n || n >= MAX_PATH) return;
    WCHAR *base = wcsrchr(path,L'\\');
    if (!base || (size_t)(base-path)+20 > MAX_PATH) return;
    wcscpy(base,L"\\mesa-aspi.log");
    WIN32_FILE_ATTRIBUTE_DATA meta;
    if(GetFileAttributesExW(path,GetFileExInfoStandard,&meta) &&
        (meta.nFileSizeHigh || meta.nFileSizeLow>=5*1024*1024)) {
        WCHAR previous[MAX_PATH];
        wcscpy(previous,path);
        wcscpy(wcsrchr(previous,L'\\'),L"\\mesa-prev.log");
        MoveFileExW(path,previous,MOVEFILE_REPLACE_EXISTING);
    }
    SYSTEMTIME t;
    GetLocalTime(&t);
    int start = _snprintf(line,sizeof line,"%04u-%02u-%02u %02u:%02u:%02u.%03u ASPI pid=%lu tid=%lu ",
        t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond,t.wMilliseconds,
        GetCurrentProcessId(),GetCurrentThreadId());
    va_list args;
    va_start(args,fmt);
    int len = _vsnprintf(line+start,sizeof(line)-start-2,fmt,args);
    va_end(args);
    if (len < 0 || start+len >= (int)sizeof(line)-2) return;
    memcpy(line+start+len,"\r\n",2);
    HANDLE file = CreateFileW(path,FILE_APPEND_DATA,FILE_SHARE_READ|FILE_SHARE_WRITE,
                             NULL,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if (file != INVALID_HANDLE_VALUE) {
        DWORD written;
        WriteFile(file,line,start+len+2,&written,NULL);
        CloseHandle(file);
    }
}

static void hex(char *dest,const BYTE *src,unsigned n) {
    static const char digit[] = "0123456789ABCDEF";
    for (unsigned i=0;i<n;i++) {
        if (i) *dest++=' ';
        *dest++=digit[src[i]>>4];
        *dest++=digit[src[i]&15];
    }
    *dest=0;
}

DWORD WINAPI GetASPI32SupportInfo(void) {
    trace("GetASPI32SupportInfo adapters=1 virtual XL");
    return 0x0101;
}

DWORD WINAPI GetASPI32DLLVersion(void) {
    trace("GetASPI32DLLVersion");
    return 0x00010000;
}

// Akai emulation. No pass-through of CDBs or SysEx.
static CRITICAL_SECTION akai_lock;
BOOL WINAPI Entry(HINSTANCE module,DWORD reason,LPVOID unused) {
    (void)unused;
    if(reason==DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        InitializeCriticalSection(&akai_lock);
    } else if(reason==DLL_PROCESS_DETACH) DeleteCriticalSection(&akai_lock);
    return TRUE;
}
static BYTE mode, pending[8+16383*12];
static DWORD available, pcm_offset, pcm_left;
static const BYTE sine[]={
#include "sine.inc"
};
_Static_assert(sizeof sine==512,"Expected 256 mono frames");
static const BYTE sine_name[12]={29,19,24,15,10,10,10,10,10,10,10,10};

// Only catalog reads and 12-byte Akai names cross the VM boundary.
// The host constructs the SSH command independently.
#define MAX_NAMES 16383
#define XL_SIZE 192
static BYTE names[MAX_NAMES*12], sample_header[XL_SIZE];
static DWORD name_count, sample_bytes;
static int selected=-1;
static BYTE *capture;
static const BYTE *audio;

#include "exchange.h"
static void clear_selection(void) {
    free(capture);
    capture=NULL;
    audio=NULL;
    selected=-1;
    sample_bytes=0;
}

static BOOL catalog(void) {
    clear_selection();
    name_count=0;
    if (!live()) {
        memcpy(names,sine_name,12);
        name_count=1;
        return TRUE;
    }
    BYTE *data=NULL;
    DWORD bytes=0;
    if (!fetch(NULL,&data,&bytes)) return FALSE;
    BOOL ok=bytes%12==0;
    for (DWORD i=0;i<bytes;i++) if (data[i]>40) ok=FALSE;
    if (ok) {
        memcpy(names,data,bytes);
        name_count=bytes/12;
        trace("Live Akai catalog: %lu samples",name_count);
    }
    free(data);
    return ok;
}

static BOOL select_sample(int index) {
    if ((DWORD)index>=name_count) return FALSE;
    if (selected==index) return TRUE;
    clear_selection();
    if (live()) {
        DWORD bytes=0,frames=0;
        if (!fetch(names+12*index,&capture,&bytes)) return FALSE;
        if (bytes>=XL_SIZE) memcpy(&frames,capture+26,4);
        if (!frames || frames>8192 || bytes!=XL_SIZE+frames*2 ||
            capture[0]!=3 || memcmp(capture+3,names+12*index,12)) {
            clear_selection();
            return FALSE;
        }
        memcpy(sample_header,capture,XL_SIZE);
        sample_bytes=bytes-XL_SIZE;
        audio=capture+XL_SIZE;
        trace("Live sampler index=%d frames=%lu PCM=%lu bytes",index,frames,sample_bytes);
    } else {
        BYTE h[XL_SIZE]={3,1,60};
        memcpy(h+3,sine_name,12);
        h[15]=128; h[19]=2; h[27]=1; h[34]=255;
        h[39]=1; h[138]=0x44; h[139]=0xac;
        memcpy(sample_header,h,sizeof h);
        audio=sine;
        sample_bytes=sizeof sine;
    }
    selected=index;
    return TRUE;
}

static DWORD septets(const BYTE *p) {
    return p[0] | (p[1]<<7) | (p[2]<<14) | (p[3]<<21);
}


static BYTE request(const BYTE *q, DWORD n) {
    if (n>=5) trace("Akai op=%02X channel=%u length=%lu",q[3],q[2],n);
    if (n<6 || q[0]!=0xf0 || q[1]!=0x47 || q[4]!=0x48 || q[n-1]!=0xf7) return ERROR_SCSI;
    for (DWORD i=2;i<n-1;i++) if (q[i]>127) return ERROR_SCSI;
    memcpy(pending,q,5);
    pending[3]++;
    DWORD pos=5;
    if (n==6 && q[3]==0) {
        BYTE status[15]={40,4,0,2,0,2,0,0,64,0,0,0,64,0,q[2]};
        memcpy(pending+pos,status,sizeof status);
        pos+=sizeof status;
    } else if (n==6 && (q[3]==2 || q[3]==4)) {
        if (q[3]==4 && !catalog()) return ERROR_SCSI;
        DWORD entries=q[3]==4 ? name_count : 0;
        pending[pos++]=entries&127;
        pending[pos++]=(BYTE)(entries>>7);
        if (q[3]==4) {
            memcpy(pending+pos,names,name_count*12);
        }
        pos+=entries*12;
    } else if ((n==8 && q[3]==10) || (n==13 && q[3]==0x2b)) {
        DWORD off=0, size=XL_SIZE;
        if (n==13) {
            off=q[8]+128*q[9];
            size=q[10]+128*q[11];
            if (q[7] || !size || off+size>XL_SIZE) return ERROR_SCSI;
        }
        if (!name_count && !catalog()) return ERROR_SCSI;
        if (!select_sample(q[5]+128*q[6])) return ERROR_SCSI;
        memcpy(pending+pos,q+5,n-6);
        pos+=n-6;
        for (DWORD i=off;i<off+size;i++) {
            pending[pos++]=sample_header[i]&15;
            pending[pos++]=sample_header[i]>>4;
        }
    } else if (mode==2 && n==18 && q[3]==12 && q[15]==1 && !q[16] && (name_count || catalog()) && select_sample(q[5]+128*q[6])) {
        DWORD off=septets(q+7), frames=septets(q+11);
        if (!frames || off+frames>sample_bytes/2) return ERROR_SCSI;
        pcm_offset=off*2;
        pcm_left=frames*2;
        return OK;
    } else return ERROR_SCSI;
    pending[pos++]=0xf7;
    available=pos;
    return OK;
}

static BYTE akai(Request *r) {
    const BYTE *c = r->cdb;
    if (r->cdb_length!=6 || c[1] || (c[5] && c[5]!=0x80)) return ERROR_SCSI;
    DWORD count = ((DWORD)c[2]<<16) | ((DWORD)c[3]<<8) | c[4];
    if (c[0]==9) {
        if (r->length || c[2]>1 || c[3]>c[2] || c[4] || c[5]) return ERROR_SCSI;
        mode=c[2]+c[3];
        available=pcm_offset=pcm_left=0;
        return OK;
    }
    if (!mode || !r->data || (c[5] && mode!=2)) return ERROR_SCSI;
    DWORD left=c[5] ? pcm_left : available;
    if (c[0]==12 && !c[5] && (r->h.flags & DIR_OUT) && !available && !pcm_left) {
        if (count!=r->length || count>397 || request(r->data,count)!=OK) return ERROR_SCSI;
        trace("adapter reply: sysex=%lu pcm=%lu",available,pcm_left);
    } else if (c[0]==13 && (r->h.flags & DIR_IN) && !count && r->length==3) {
        r->data[0]=(BYTE)(left>>16);
        r->data[1]=(BYTE)(left>>8);
        r->data[2]=(BYTE)left;
    } else if (c[0]==14 && (r->h.flags & DIR_IN) && count && count<=left && count==r->length) {
        if (c[5]) {
            memcpy(r->data,audio+pcm_offset,count);
            pcm_offset+=count;
            pcm_left-=count;
        } else {
            memcpy(r->data,pending,count);
            available-=count;
            memmove(pending,pending+count,available);
        }
    } else return ERROR_SCSI;
    if (r->h.flags & RESIDUAL) r->length=0;
    return OK;
}

static BYTE execute(Request *r) {
    if (!r->cdb_length || r->cdb_length>16 || (r->length && !r->data)) return INVALID;
    if (r->target!=6 || r->lun) return ABSENT;
    if (r->cdb[0]==0 && !r->length) return OK; // TEST UNIT READY
    if (r->cdb[0]==9 || (r->cdb[0]>=12 && r->cdb[0]<=14)) {
        EnterCriticalSection(&akai_lock);
        BYTE rc=akai(r);
        LeaveCriticalSection(&akai_lock);
        return rc;
    }
    if (r->cdb[0]!=0x12 || r->cdb_length!=6 || (r->h.flags & DIR_OUT) || (r->cdb[1]&1))
        return ERROR_SCSI;
    BYTE inquiry[36]={3,0,2,2,31};
    // The Windows S3000XL profile checks device class, vendor and product.
    // Keep this identity entirely virtual. Never forward XL writes to an S1000.
    memcpy(inquiry+8,"AKAI EMI",8);
    memcpy(inquiry+16,is2000()?"S2000 SAMPLER   ":"S3000XL SAMPLER ",16);
    memcpy(inquiry+32,"2.00",4);
    DWORD n = r->length < sizeof inquiry ? r->length : sizeof inquiry;
    if (n>r->cdb[4]) n=r->cdb[4];
    if (n) memcpy(r->data,inquiry,n);
    if (r->h.flags & RESIDUAL) r->length-=n;
    return OK;
}

// MESA II PC 1.5 SCSIPLUG calls ordinal 2 with caller cleanup.
DWORD __cdecl SendASPI32Command(Header *h) {
    if (!h) return INVALID;
    BYTE *p = (BYTE *)h;
    BYTE status=BAD_COMMAND;
    if (h->adapter) status=BAD_ADAPTER;
    else if (h->command==0) {
        memset(p+8,0,50);
        p[8]=1; p[9]=7;
        memcpy(p+10,"MESA XP bridge  ",16);
        memcpy(p+26,"PiSCSI virtual  ",16);
        p[45]=8; // targets
        DWORD maximum=65536;
        memcpy(p+46,&maximum,4);
        status=OK;
    } else if (h->command==1) {
        status=(p[8]==6 && !p[9]) ? OK : ABSENT;
        p[10]=(status==OK) ? 3 : 0x7f;
    } else if (h->command==2) {
        Request *r=(Request *)h;
        char cdb[48];
        hex(cdb,r->cdb,r->cdb_length<=16 ? r->cdb_length : 0);
        DWORD length=r->length;
        r->host_status=r->target_status=0;
        status=execute(r);
        if (status==ERROR_SCSI) r->target_status=2;
        trace("EXEC id=%u:%u flags=%02X bytes=%lu cdb=[%s] status=%02X",
              r->target,r->lun,h->flags,length,cdb,status);
        h->status=status;
        if (r->notify && (h->flags & EVENT)) SetEvent((HANDLE)r->notify);
        else if (r->notify && (h->flags & POST)) ((void (__cdecl *)(Request *))r->notify)(r);
        return status;
    } else if (h->command==7) status=OK; // virtual rescan
    if (h->command==1)
        trace("GET_DEVICE adapter=%u id=%u:%u status=%02X",h->adapter,p[8],p[9],status);
    else
        trace("ASPI command=%02X adapter=%u flags=%02X status=%02X",h->command,h->adapter,h->flags,status);
    h->status=status;
    return status;
}
