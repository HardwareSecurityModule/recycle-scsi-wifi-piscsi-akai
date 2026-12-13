using System;
using System.IO;
using System.Drawing;
using System.Diagnostics;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Reflection;
[assembly: AssemblyTitle("ReCycle-PiSCSI")]
[assembly: AssemblyVersion("0.3.0.0")]

class Bridge : Form {
    static readonly string root = AppDomain.CurrentDomain.BaseDirectory;
    static string At(string file) { return Path.Combine(root,file); }
    static readonly string prefs = At("settings.txt");
    static readonly Color ink = Color.FromArgb(26,42,58), accent = Color.FromArgb(0,106,99);
    TextBox exe, host;
    Label status, warning;
    ComboBox sampler;
    CheckBox verify, cleanup;
    string standardWarning;
    CheckBox send, offline;
    Button setup, check, launch, remove, browse;
    readonly Timer refresh = new Timer { Interval=600 };
    TextBox resultBox;
    void RefreshResult(string path=null) {
        if(path==null)path=At(@"session\last-transfer.txt");
        try {
            if(!File.Exists(path))return;
            string message;
            using(var file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
            using(var reader=new StreamReader(file))message=reader.ReadToEnd().Replace("\r","").Replace("\n","\r\n");
            if(resultBox.Text==message)return;
            resultBox.Text=message;
            resultBox.ForeColor=message.Contains("Transfer failed")?Color.Firebrick:accent;
            resultBox.SelectionStart=0;
            resultBox.ScrollToCaret();
        } catch(IOException) {} catch(UnauthorizedAccessException) {}
    }
    void LogEvent(string message) {
        if(!File.Exists(At(@"session\logging.enabled")))return;
        try {
            using(var file=new FileStream(At(@"session\aspi.log"),FileMode.Append,FileAccess.Write,FileShare.ReadWrite))
            using(var output=new StreamWriter(file))output.WriteLine(DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss")+" LAUNCHER "+message);
        } catch(IOException){} catch(UnauthorizedAccessException){}
    }
    CheckBox Option(int x,int y,int width,string title,string file) {
        string path=At(@"session\"+file);
        var box=Add(new CheckBox(),x,y,width,28,title);
        box.Checked=File.Exists(path);
        box.Click+=delegate {
            try {
                if(box.Checked)File.WriteAllText(path,"1");
                else File.Delete(path);
                LogEvent(title+" "+box.Checked);
            }catch(Exception e){box.Checked=File.Exists(path);status.Text=e.Message;}
        };
        return box;
    }
    bool busy, active;
    void TrackSession(){
        bool running=Process.GetProcessesByName("ReCycle").Length!=0;
        if(active==running)return;
        active=running;
        UpdateMode();
        if(active)status.Text="ReCycle is running. Close it before changing launch settings.";
    }
    T Add<T>(T c,int x,int y,int w,int h,string text) where T:Control {
        c.SetBounds(x,y,w,h);
        c.Text=text;
        Controls.Add(c);
        return c;
    }
    Label Caption(int x,int y,int w,int h,string s) {
        return Add(new Label { TextAlign=ContentAlignment.MiddleLeft },x,y,w,h,s);
    }
    Button ActionButton(int x,int y,int w,string text,EventHandler fn) {
        Button b=Add(new Button { FlatStyle=FlatStyle.Flat, BackColor=Color.White, Cursor=Cursors.Hand },x,y,w,37,text);
        b.FlatAppearance.BorderColor=Color.FromArgb(184,198,205);
        b.Click+=fn;
        return b;
    }
    Bridge() {
        Text="ReCycle-PiSCSI";
        Font=new Font("Segoe UI",10);
        BackColor=Color.FromArgb(244,247,249); ForeColor=ink;
        AutoScaleDimensions=new SizeF(96,96); AutoScaleMode=AutoScaleMode.Dpi;
        ClientSize=new Size(588,696); FormBorderStyle=FormBorderStyle.FixedSingle;
        MaximizeBox=false; StartPosition=FormStartPosition.CenterScreen;
        Panel header=Add(new Panel {BackColor=ink},0,0,588,85,"");
        Label title=Caption(24,10,410,38,"ReCycle  /  PiSCSI");
        title.Font=new Font(Font.FontFamily,18,FontStyle.Bold);
        title.ForeColor=Color.White; title.BackColor=ink; header.Controls.Add(title);
        Label sub=Caption(26,49,535,25,"AKAI sampler   /     Target 6    ·    Disk 5    ·    Initiator 7    ·    LUN 0");
        sub.ForeColor=Color.LightCyan; sub.BackColor=ink; header.Controls.Add(sub);
        Label tag=Caption(447,17,118,25,"0.3.0   ALPHA");
        tag.TextAlign=ContentAlignment.MiddleCenter; tag.BackColor=accent; tag.ForeColor=Color.White; header.Controls.Add(tag);
        string[] saved=File.Exists(prefs)?File.ReadAllLines(prefs):new string[0];
        Caption(24,99,240,26,"ReCycle 2.0 executable");
        Caption(273,99,148,26,"Physical sampler");
        sampler=Add(new ComboBox {DropDownStyle=ComboBoxStyle.DropDownList},420,98,142,28,"");
        sampler.Items.AddRange(new string[]{"S1000","S2000","S3000XL"});
        sampler.SelectedIndex=saved.Length>3?sampler.Items.IndexOf(saved[3]):0;
        if(sampler.SelectedIndex<0)sampler.SelectedIndex=0;
        exe=Add(new TextBox(),26,132,418,29,saved.Length>=2?saved[0]:@"C:\ReCycle\ReCycle.exe");
        browse=ActionButton(454,126,108,"Browse...",delegate {
            using(var d=new OpenFileDialog { Filter="ReCycle application|ReCycle.exe", CheckFileExists=true })
                if(d.ShowDialog()==DialogResult.OK) exe.Text=d.FileName;
        });
        Caption(24,174,430,26,"Pi setup address (admin@host)");
        host=Add(new TextBox(),26,207,280,29,saved.Length>=2?saved[1]:"pi@piscsi.local");
        check=ActionButton(318,201,115,"Check Pi",async delegate {await Run("Check");});
        setup=ActionButton(442,201,120,"Set up Pi",async delegate {await Run("Install");});
        status=Caption(26,252,536,67,"Check Pi verifies SSH, the bridge and the disk configuration. It does not contact the sampler.");
        status.BackColor=Color.White; status.Padding=new Padding(10,0,10,0);
        send=Add(new CheckBox(),26,330,286,28,"Enable Transmit to S1000 RAM");
        offline=Add(new CheckBox(),26,361,286,28,"Offline simulator (synthetic SINE only)");
        verify=Option(317,330,251,"Verify audio after transfer","verify-audio.enabled");
        Option(317,361,146,"Log activity","logging.enabled");
        ActionButton(458,356,104,"View log",delegate {
            string path=At(@"session\aspi.log");
            if(!File.Exists(path)){status.Text="Enable Log activity and run a transfer first.";return;}
            Process.Start(Path.Combine(Environment.SystemDirectory,"notepad.exe"),"\""+path+"\"");
        });
        bool transmit=saved.Length<3 || saved[2]=="write";
        send.Checked=transmit && sampler.SelectedIndex==0;
        offline.CheckedChanged+=delegate {
            if(offline.Checked) transmit=send.Checked;
            send.Checked=!offline.Checked && transmit && sampler.SelectedIndex==0;
            UpdateMode();
        };
        send.CheckedChanged+=delegate {ResetStatus();};
        host.TextChanged+=delegate {ResetStatus();};
        cleanup=Option(26,391,423,"Delete local audio captures after successful transfers","remove-audio.enabled");
        warning=Caption(26,422,536,87,
            "Transmit writes directly to RAM. Back up RAM and disk first.\n"+
            "Keep the Akai idle in normal MIDI mode. Transfers pause the disk.\n"+

            "Wait for the result below. Limit 447,429 frames per sample.");
        warning.Padding=new Padding(10,0,6,0);
        warning.BackColor=Color.FromArgb(255,241,213);
        warning.ForeColor=Color.FromArgb(102,57,5);
        resultBox=Add(new TextBox { Multiline=true,ReadOnly=true,ScrollBars=ScrollBars.Vertical,
            BorderStyle=BorderStyle.FixedSingle,BackColor=Color.White,ForeColor=accent },
            26,516,536,85,"Transfer results will appear here.");
        RefreshResult();
        refresh.Tick+=delegate {RefreshResult();if(!busy)TrackSession();};
        refresh.Start();
        FormClosed+=delegate {refresh.Dispose();};
        remove=ActionButton(26,615,198,"Uninstall PiSCSI bridge",async delegate {await Run("Remove");});
        ActionButton(234,615,108,"Quick start",delegate {Process.Start(Path.Combine(Environment.SystemDirectory,"notepad.exe"),"\""+At("START.txt")+"\"");});
        launch=ActionButton(354,615,208,"Launch ReCycle",async delegate {await Run("Launch");});
        launch.BackColor=accent; launch.ForeColor=Color.White; launch.FlatAppearance.BorderSize=0;
        Caption(24,660,538,25,"In ReCycle select AKAI S3000XL via SCSI, virtual bus, ID 6.").ForeColor=accent;
        standardWarning=warning.Text;
        sampler.SelectedIndexChanged+=delegate {
            send.Checked=false;
            transmit=false;
            UpdateMode();
        };
        UpdateMode();
        FormClosing+=delegate(object o,FormClosingEventArgs e){if(busy)e.Cancel=true;};
    }
    void ResetStatus() {status.Text=offline.Checked?"Offline mode uses no SSH or sampler.":sampler.Text+" - ready to check the "+(send.Checked?"reader and RAM creator.":"reader.");}
    void UpdateMode() {
        check.Enabled=!busy&&!offline.Checked;
        host.Enabled=remove.Enabled=setup.Enabled=sampler.Enabled=!active&&!busy&&!offline.Checked;
        bool standard=sampler.SelectedIndex==0;
        send.Enabled=standard && sampler.Enabled;
        verify.Enabled=cleanup.Enabled=standard && !offline.Checked;
        warning.Text=standard?standardWarning:
            "Experimental "+sampler.Text+" receive only. Back up RAM and disk.\n"+
            "Keep the Akai idle. Each read pauses disk emulation.\n"+
            "Try a short mono sample (8,192 frames maximum). See TESTING.md.";
        offline.Enabled=exe.Enabled=launch.Enabled=browse.Enabled=!active&&!busy;
        if(!busy) ResetStatus();
    }
    static bool Valid(string address) {
        return address.Length<=150 && Regex.IsMatch(address,@"\A[a-z_][a-z0-9_-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*\z");
    }
    static ProcessStartInfo StartInfo(string app,string args) {
        return new ProcessStartInfo(app,args){WorkingDirectory=root,UseShellExecute=false};
    }
    static void Require(bool good,string msg) {if(!good)throw new Exception(msg);}
    static ProcessStartInfo Session(string pi,bool write,string model="S1000") {
        Require(!write || model=="S1000","Only the S1000 supports Transmit.");
        var p=StartInfo(At(@"session\ReCycle.exe"),"");
        p.WorkingDirectory=At("session");
        foreach(string v in new[]{"RECYCLE_MODEL","RECYCLE_PI","RECYCLE_PYTHON","RECYCLE_CAPTURE","RECYCLE_REVIEW"}) p.EnvironmentVariables.Remove(v);
        if(pi!=null) {
            p.EnvironmentVariables["RECYCLE_MODEL"]=model;
            p.EnvironmentVariables["RECYCLE_PI"]=pi;
            p.EnvironmentVariables["RECYCLE_PYTHON"]=At(@"runtime\python.exe");
            if(write) p.EnvironmentVariables["RECYCLE_CAPTURE"]=p.EnvironmentVariables["RECYCLE_REVIEW"]="1";
        }
        return p;
    }
    static string Configure(string op,string pi,bool write,string model) {
        string ps=Path.Combine(Environment.SystemDirectory,@"WindowsPowerShell\v1.0\powershell.exe");
        var p=StartInfo(ps,"-NoProfile -ExecutionPolicy Bypass -File \""+At("bridge.ps1")+"\" -Action "+op+" -Pi "+pi+" -Model "+model+(write?" -Writer":""));
        bool quiet=op=="Check"||op=="Resolve";
        p.CreateNoWindow=quiet; p.RedirectStandardOutput=quiet;
        using(Process child=Process.Start(p)) {
            string report=quiet?child.StandardOutput.ReadToEnd().Trim():"";
            child.WaitForExit();
            Require(child.ExitCode==0,report.Length>0?report:"Setup did not complete. See Quick start.");
            return report;
        }
    }
    async Task Run(string op) {
        if(busy)return;
        string pi=host.Text.Trim(),source=exe.Text.Trim(),result="";
        string model=(string)sampler.SelectedItem;
        bool live=!offline.Checked, write=send.Checked && model=="S1000";
        try {
            Require(!live||Valid(pi),"Enter the SSH address as user@hostname or user@IPv4.");
            if(op!="Check")Require(Process.GetProcessesByName("ReCycle").Length==0,"Save your work and close ReCycle first.");
            if(op=="Install"||op=="Remove") {
                string msg=op=="Remove"?"Uninstall PiSCSI bridge? This removes the managed recycle account, authorized key, helpers and sudo rule. The local key, old helpers and PiSCSI stay in place.":
                "Set the Pi profile to "+model+". This replaces the previous profile. Create or update the restricted recycle account with a dedicated SSH key.\n\nPasswordless sudo will allow it to pause disk emulation and read sampler RAM."+
                (write?" It can also create new samples and programs.":" This removes its RAM creation permission.")+
                "\n\nThe private key is saved locally without a passphrase. Existing administrator permissions are unchanged.";
                if(MessageBox.Show(msg,Text,MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
            }
            busy=true; UpdateMode(); LogEvent(op+" started live="+live+" transmit="+write);
            if(live)File.WriteAllLines(prefs,new[]{source,pi,write?"write":"read",model});
            if(op=="Launch"){
                Require(File.Exists(source)&&String.Equals(Path.GetFileName(source),"ReCycle.exe",StringComparison.OrdinalIgnoreCase),"Browse to your installed ReCycle.exe.");
                Require(root.Length<165 && File.Exists(At(@"session\wnaspi32.dll")),"Install the complete package in a shorter path.");
            }
            if(live) {
                status.Text=(op=="Check"||op=="Launch")?"Checking the Pi...":"Follow the setup window. Keep this launcher open.";
                bool resolve=false;
                try {
                    result=await Task.Run(()=>Configure(op=="Launch"?"Check":op,pi,write,model));
                } catch(Exception problem) {
                    if(op!="Check"||!problem.Message.StartsWith("Unknown outcome"))throw;
                    if(MessageBox.Show(problem.Message+"\n\nHave you inspected the Akai RAM and original disk and confirmed the transfer has stopped? Yes clears this pending operation without resending.",Text,MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)throw;
                    resolve=true;
                }
                if(resolve) result=await Task.Run(()=>Configure("Resolve",pi,write,model));
                if(op=="Remove")result="Managed bridge removed. Local key retained. Legacy helpers are unchanged.";
                if(op=="Install")result="Setup complete. Use Check Pi to confirm readiness.";
            }
            if(op=="Launch"){
                var p=Session(live?pi:null,write,model);
                Require(Process.GetProcessesByName("ReCycle").Length==0,"ReCycle is already running.");
                Require(!String.Equals(Path.GetFullPath(source),p.FileName,StringComparison.OrdinalIgnoreCase),"Choose the original ReCycle installation.");
                File.Copy(source,p.FileName,true);
                Process.Start(p);
                active=true;
                result="Launched ReCycle for "+model+" in "+(!live?"offline":write?"receive and transmit":"receive-only")+" mode.";
            }
            LogEvent(op+" completed");
        }catch(Exception e){LogEvent(op+" failed");result=e.Message;}
        finally{busy=false; UpdateMode();if(result.Length>0)status.Text=result;}
    }
    [STAThread] static int Main(string[] args) {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        if(args.Length==1&&args[0]=="--self-test"){
            if(!Valid("pi@localhost")||Valid("-o@test")||Valid("pi@host & x")||Valid("pi@x\n"))return 1;
            if(Session(null,true).EnvironmentVariables.ContainsKey("RECYCLE_PI")||Session("pi@test",false).EnvironmentVariables.ContainsKey("RECYCLE_CAPTURE")||Session("pi@test",true).EnvironmentVariables["RECYCLE_REVIEW"]!="1")return 2;
            using(var f=new Bridge()){
                if(!f.send.Checked||f.offline.Checked)return 3;
                f.send.Checked=true; f.offline.Checked=true;
                if(f.send.Checked||f.send.Enabled||f.setup.Enabled)return 4;
                f.offline.Checked=false; if(!f.send.Checked)return 5;
                f.send.Checked=false; f.offline.Checked=true; f.offline.Checked=false; if(f.send.Checked)return 6;
                f.send.Checked=true;
                foreach(string model in new[]{"S2000","S3000XL"}) {
                    f.sampler.SelectedItem=model;
                    if(f.send.Checked || f.send.Enabled || f.verify.Enabled || f.cleanup.Enabled)return 8;
                    if(Session("pi@test",false,model).EnvironmentVariables["RECYCLE_MODEL"]!=model)return 9;
                }
                f.Opacity=0; f.Show(); Application.DoEvents();
                if(f.sampler.Text!="S3000XL" || f.send.Checked)return 10;
                string testFile=Path.GetTempFileName();
                try {
                    File.WriteAllText(testFile,"S3000XL received 256 frames. SDS checksums passed.");
                    f.RefreshResult(testFile);
                    if(!f.resultBox.Text.Contains("S3000XL received"))return 7;
                } finally {File.Delete(testFile);}
                using(var b=new Bitmap(f.Width,f.Height)){f.DrawToBitmap(b,new Rectangle(0,0,f.Width,f.Height)); b.Save(At("preview.png"));}
            }
            return 0;
        }
        try {
            var form=new Bridge();
            if(args.Length==1&&args[0]=="--launch")
                form.Shown+=async delegate { await form.Run("Launch"); };
            Application.Run(form);
            return 0;
        }
        catch(Exception e){MessageBox.Show(e.Message,"ReCycle-PiSCSI");return 1;}
    }
}
