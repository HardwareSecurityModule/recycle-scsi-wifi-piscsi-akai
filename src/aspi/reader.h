// Included by aspi.c. The only IPC keys are "list" and 12 Akai name bytes.
// No request bytes, paths or shell commands are accepted from the ASPI client.
#define MAX_NAMES 16383
#define XL_SIZE 192
static BYTE names[MAX_NAMES*12], sample_header[XL_SIZE];
static DWORD name_count, sample_bytes;
static int selected=-1;
static BYTE *capture;
static const BYTE *audio;

static BOOL live(void) {
    return GetEnvironmentVariableW(L"RECYCLE_PI",NULL,0)>0;
}

static void clear_selection(void) {
    free(capture);
    capture=NULL;
    audio=NULL;
    selected=-1;
    sample_bytes=0;
}

static BOOL fetch(const BYTE *name,BYTE **out,DWORD *size) {
    WCHAR python[MAX_PATH], script[MAX_PATH], folder[MAX_PATH], result[MAX_PATH];
    WCHAR key[25]=L"list", command[4*MAX_PATH];
    DWORD n=GetEnvironmentVariableW(L"RECYCLE_PYTHON",python,MAX_PATH);
    if (!n || n>=MAX_PATH) return FALSE;
    n=GetModuleFileNameW(NULL,script,MAX_PATH);
    if (!n || n>=MAX_PATH) return FALSE;
    WCHAR *slash=wcsrchr(script,L'\\');
    static const WCHAR relative[]=BRIDGE_DIR L"receive.py";
    if (!slash || (size_t)(slash-script)+sizeof(relative)/sizeof(WCHAR)>MAX_PATH) return FALSE;
    wcscpy(slash,relative);
    if (name) {
        for (unsigned i=0;i<12;i++) {
            key[i*2]=L"0123456789ABCDEF"[name[i]>>4];
            key[i*2+1]=L"0123456789ABCDEF"[name[i]&15];
        }
    }
    n=GetTempPathW(MAX_PATH,folder);
    if (!n || n>=MAX_PATH || !GetTempFileNameW(folder,L"rcp",0,result)) return FALSE;
    BOOL ok=FALSE;
    HANDLE file=INVALID_HANDLE_VALUE;
    STARTUPINFOW si={0};
    PROCESS_INFORMATION pi={0};
    si.cb=sizeof si;
    DWORD code=1,got=0;
    swprintf(command,4*MAX_PATH,L"\"%ls\" -I \"%ls\" %ls \"%ls\"",python,script,key,result);
    if (!CreateProcessW(python,command,NULL,NULL,FALSE,CREATE_NO_WINDOW,NULL,NULL,&si,&pi)) {
        trace("Reader launch failed: %lu",GetLastError());
        goto done;
    }
    CloseHandle(pi.hThread);
    if (WaitForSingleObject(pi.hProcess,165000)!=WAIT_OBJECT_0) {
        trace("Reader timeout. Verify sampler and Pi disk state before retry.");
        TerminateProcess(pi.hProcess,1);
        CloseHandle(pi.hProcess);
        goto done;
    }
    GetExitCodeProcess(pi.hProcess,&code);
    CloseHandle(pi.hProcess);
    file=CreateFileW(result,GENERIC_READ,0,NULL,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,NULL);
    if (file==INVALID_HANDLE_VALUE) goto done;
    if (code) {
        char error[321]={0};
        ReadFile(file,error,320,&got,NULL);
        trace("Pi read failed");
        goto done;
    }
    DWORD bytes=GetFileSize(file,NULL);
    if (bytes>(name ? XL_SIZE+0xfffffe : sizeof names)) goto done;
    BYTE *data=malloc(bytes ? bytes : 1);
    if (!data) goto done;
    if (ReadFile(file,data,bytes,&got,NULL) && got==bytes) {
        *out=data;
        *size=bytes;
        ok=TRUE;
    } else free(data);
done:
    if (file!=INVALID_HANDLE_VALUE) CloseHandle(file);
    DeleteFileW(result);
    return ok;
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
        trace("Live S1000 catalog: %lu samples",name_count);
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
        if (!frames || frames>0x7fffff || bytes!=XL_SIZE+frames*2 ||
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
