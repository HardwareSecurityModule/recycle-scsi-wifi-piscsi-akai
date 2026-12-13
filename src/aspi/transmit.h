// Record complete, length-prefixed messages for the desktop translator.
// The capture is never interpreted as a hardware command stream.
static BOOL capturing(void) {
    return GetEnvironmentVariableW(L"RECYCLE_CAPTURE",NULL,0)>0;
}
static DWORD bytes_due, recorded, staged_count, program_count;
static BYTE staged_names[99*12], program_name[12];
static BOOL last_ack;
static void acknowledge(BYTE channel) {
    BYTE ack[7]={240,71,channel,22,72,0,247};
    memcpy(pending,ack,7);
    available=7;
}
static WCHAR recording[MAX_PATH];
static BOOL review_recording(void) {
    if (!GetEnvironmentVariableW(L"RECYCLE_REVIEW",NULL,0)) return TRUE;
    WCHAR python[MAX_PATH],script[MAX_PATH],cmd[MAX_PATH*4];
    DWORD n=GetEnvironmentVariableW(L"RECYCLE_PYTHON",python,MAX_PATH);
    if (!n || n>=MAX_PATH) return FALSE;
    n=GetModuleFileNameW(NULL,script,MAX_PATH);
    if (!n || n>=MAX_PATH-20) return FALSE;
    WCHAR *base=wcsrchr(script,L'\\');
    static const WCHAR relative[]=BRIDGE_DIR L"review.py";
    if (!base || (size_t)(base-script)+sizeof(relative)/sizeof(WCHAR)>MAX_PATH) return FALSE;
    wcscpy(base,relative);
    swprintf(cmd,4*MAX_PATH,L"\"%ls\" -I \"%ls\" \"%ls\"",python,script,recording);
    STARTUPINFOW si={0};
    PROCESS_INFORMATION pi={0};
    si.cb=sizeof si;
    if (!CreateProcessW(python,cmd,NULL,NULL,FALSE,CREATE_NO_WINDOW,NULL,NULL,&si,&pi)) return FALSE;
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return TRUE;
}

static BOOL record_message(BYTE flag,const BYTE *p,DWORD n) {
    if (!capturing() || n>0x1000000 || recorded>0x4000000) return FALSE;
    if (!recorded) {
        DWORD len=GetModuleFileNameW(NULL,recording,MAX_PATH);
        if (!len || len>=MAX_PATH-52) return FALSE;
        WCHAR *base=wcsrchr(recording,L'\\');
        if (!base) return FALSE;
        swprintf(base,52,L"\\transmit-%lu-%llu.rcp",GetCurrentProcessId(),GetTickCount64());
    }
    HANDLE f=CreateFileW(recording,FILE_APPEND_DATA,FILE_SHARE_READ,NULL,
                         recorded ? OPEN_EXISTING : CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
    if (f==INVALID_HANDLE_VALUE) return FALSE;
    DWORD wrote=0;
    BOOL ok=WriteFile(f,&flag,1,&wrote,NULL)&&wrote==1&&
            WriteFile(f,&n,4,&wrote,NULL)&&wrote==4&&
            (!n || (WriteFile(f,p,n,&wrote,NULL)&&wrote==n));
    CloseHandle(f);
    if (ok) recorded+=5+n;
    return ok;
}

static BYTE stage_message(const BYTE *q,DWORD n) {
    if (!capturing() || bytes_due) return ERROR_SCSI;
    switch(q[3]) {
    case 7: case 11: {
        if (n!=392 || q[7]!=(q[3]==11 ? 3 : 1) || q[8]) return ERROR_SCSI;
        BYTE block[192];
        for (int i=0;i<192;i++) {
            if (q[7+i*2]>15 || q[8+i*2]>15) return ERROR_SCSI;
            block[i]=q[7+i*2]+16*q[8+i*2];
        }
        if (q[3]==11) {
            DWORD words;
            memcpy(&words,block+26,4);
            if (!words || words>0x7fffff || staged_count>=99) return ERROR_SCSI;
            memcpy(staged_names+staged_count*12,block+3,12);
            staged_count++;
            bytes_due=words*2;
        } else {
            memcpy(program_name,block+3,12);
            program_count=1;
        }
        break;
    }
    case 9: case 0x28: case 0x2a: case 0x2c:
        if (n<9 || n>397) return ERROR_SCSI;
        break;
    case 13: case 29:
        if (n!=16 && n!=18) return ERROR_SCSI;
        if (!septets(q+11) || septets(q+11)>0x7fffff) return ERROR_SCSI;
        bytes_due=2*septets(q+11);
        break;
    default:
        return ERROR_SCSI;
    }
    if (!record_message(0,q,n)) return ERROR_SCSI;
    BYTE ack[7]={240,71,q[2],22,72,0,247};
    memcpy(pending,ack,7);
    available=7;
    trace("Local transmit: fn=%02X length=%lu pending PCM=%lu",q[3],n,bytes_due);
    return OK;
}
