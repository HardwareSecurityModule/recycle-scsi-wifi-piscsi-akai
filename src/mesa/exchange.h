// XP-side file transport. No IP stack, SSH keys or remote command strings.
static void option(const WCHAR *key,WCHAR *buf,DWORD size) {
    WCHAR path[MAX_PATH];
    DWORD n=GetModuleFileNameW(NULL,path,MAX_PATH);
    if(!n || n>=MAX_PATH-20 || !wcsrchr(path,L'\\')) {buf[0]=0;return;}
    wcscpy(wcsrchr(path,L'\\'),L"\\MESA-XP.ini");
    GetPrivateProfileStringW(L"Bridge",key,L"",buf,size,path);
}
static BOOL is2000(void) {
    WCHAR model[16];option(L"Model",model,16);
    return !lstrcmpiW(model,L"S2000");
}
static BOOL live(void) {
    WCHAR drive[16];option(L"Drive",drive,16);
    return drive[0]!=0;
}
static BOOL fetch(const BYTE *name,BYTE **out,DWORD *size) {
    WCHAR drive[16],req[]=L"M:\\mesa.req",tmp[]=L"M:\\mesa.tmp",res[]=L"M:\\mesa.res";
    option(L"Drive",drive,16);
    if(!lstrcmpiW(drive,L"TEST")) {
        wcscpy(req,L"mesa.req");wcscpy(tmp,L"mesa.tmp");wcscpy(res,L"mesa.res");
    } else {
    if(drive[0]<L'A'||drive[0]>L'Z'||drive[1]!=L':'||drive[2])return FALSE;
    req[0]=tmp[0]=res[0]=drive[0];
    }
    BYTE msg[26]={0},hdr[14];
    FILETIME ft; GetSystemTimeAsFileTime(&ft);
    DWORD pid=GetCurrentProcessId(),n;
    memcpy(msg,&ft,8);memcpy(msg+8,&pid,4);
    msg[12]=is2000()?2:3;msg[13]=name?1:0;
    if(name)memcpy(msg+14,name,12);
    HANDLE h=CreateFileW(tmp,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
    if(h==INVALID_HANDLE_VALUE)return FALSE;
    BOOL ok=WriteFile(h,msg,sizeof msg,&n,NULL)&&n==sizeof msg;
    CloseHandle(h);
    if(!ok || !MoveFileW(tmp,req)){DeleteFileW(tmp);return FALSE;}
    DWORD started=GetTickCount();
    while(GetTickCount()-started<160000) {
        Sleep(80);
        h=CreateFileW(res,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,0,NULL);
        if(h==INVALID_HANDLE_VALUE)continue;
        DWORD len=GetFileSize(h,NULL);
        if(len<14 || !ReadFile(h,hdr,14,&n,NULL)||n!=14 || memcmp(msg,hdr,13)) {
            CloseHandle(h);continue;
        }
        len-=14;
        ok=hdr[13]==0 && len<=(name?192+8192*2:MAX_NAMES*12);
        BYTE *data=ok?malloc(len?len:1):NULL;
        ok=data && ReadFile(h,data,len,&n,NULL) && n==len;
        CloseHandle(h);DeleteFileW(res);
        if(!ok){free(data);trace("Host rejected read. Check host console.");return FALSE;}
        *out=data;*size=len;return TRUE;
    }
    trace("Host timeout. Check shared drive and disk ID 5.");
    DeleteFileW(req);
    return FALSE;
}
