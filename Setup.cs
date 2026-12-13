using System;
using System.IO;
using System.Windows.Forms;
using System.Diagnostics;
using System.Reflection;
[assembly: AssemblyVersion("0.2.4.0")]
class Installer {
    const string app="ReCycle-PiSCSI.exe";
    static void CopyTree(string source,string target) {
        if((File.GetAttributes(source)&FileAttributes.ReparsePoint)!=0)throw new IOException("Unexpected link in package.");
        Directory.CreateDirectory(target);
        foreach(string f in Directory.GetFiles(source)){
            if((File.GetAttributes(f)&FileAttributes.ReparsePoint)!=0)throw new IOException("Unexpected linked file.");
            File.Copy(f,Path.Combine(target,Path.GetFileName(f)),false);
        }
        foreach(string d in Directory.GetDirectories(source)) CopyTree(d,Path.Combine(target,Path.GetFileName(d)));
    }
    [STAThread] static int Main(string[] args) {
        bool test=args.Length==1&&args[0]=="--self-test";
        string source=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"payload");
        string target=test?Path.Combine(Path.GetTempPath(),"rc-test-"+Guid.NewGuid().ToString("N")):
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),@"ReCycle-PiSCSI\0.2.4-alpha");
        try {
            if(!File.Exists(Path.Combine(source,app)))throw new IOException("Extract the complete ZIP first.");
            if(Directory.Exists(target))throw new IOException("Already installed. Open "+target+" and run "+app+".");
            if(!test && MessageBox.Show("Install ReCycle-PiSCSI alpha for this user and create a Start menu shortcut?\n\n"+target+
              "\n\nYour ReCycle installation and Pi will be left unchanged.","Install ReCycle-PiSCSI",MessageBoxButtons.OKCancel)!=DialogResult.OK)return 0;
            string stage=target+"-setup-"+Guid.NewGuid().ToString("N");
            try {
                CopyTree(source,stage);
                Directory.Move(stage,target);
            } finally {if(Directory.Exists(stage))Directory.Delete(stage,true);}
            string exe=Path.Combine(target,app);
            dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            string link=Path.Combine(test?target:Environment.GetFolderPath(Environment.SpecialFolder.Programs),"ReCycle-PiSCSI Alpha 0.2.lnk");
            dynamic shortcut=shell.CreateShortcut(link);
            if(File.Exists(link)){
                string old=shortcut.TargetPath;
                string parent=Path.GetDirectoryName(target)+Path.DirectorySeparatorChar;
                if(!old.StartsWith(parent,StringComparison.OrdinalIgnoreCase) ||
                   !String.Equals(Path.GetFileName(old),app,StringComparison.OrdinalIgnoreCase))
                    throw new IOException("Existing shortcut points outside this app. Open "+exe);
            }
            shortcut.TargetPath=exe; shortcut.WorkingDirectory=target; shortcut.Arguments=""; shortcut.Save();
            if(test){
                if(!File.Exists(link)) return 2;
                var p=Process.Start(exe,"--self-test");p.WaitForExit();
                return p.ExitCode;
            }
            Process.Start(exe);
            return 0;
        } catch(Exception e){if(!test)MessageBox.Show(e.Message,"Installation stopped");else Console.Error.WriteLine(e);return 1;}
        finally{if(test && Directory.Exists(target)) Directory.Delete(target,true);}
    }
}
