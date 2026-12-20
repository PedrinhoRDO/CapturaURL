using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

class Launcher {
    static int Main(string[] args) {
        string folder = AppDomain.CurrentDomain.BaseDirectory;
        string name = Path.GetFileNameWithoutExtension(Application.ExecutablePath).ToLowerInvariant();
        bool gui = name == "capturaurl" && !String.Equals(new DirectoryInfo(folder).Name,"bin",StringComparison.OrdinalIgnoreCase);
        bool tool = name == "yt-dlp" || name == "gallery-dl";
        string root = gui ? folder : Directory.GetParent(folder.TrimEnd('\\')).FullName;
        if (tool) root = Directory.GetParent(root).FullName;
        string runtime = Path.Combine(root, "runtime");
        string target = tool ? "-m " + name.Replace("-", "_") :
            "\"" + Path.Combine(root,"baixador",gui ? "desktop.py" : "cli.py") + "\"";
        string raw = Environment.CommandLine;
        int end = raw.StartsWith("\"") ? raw.IndexOf('"',1)+1 : raw.IndexOf(' ');
        var start = new ProcessStartInfo(Path.Combine(runtime,gui ? "pythonw.exe" : "python.exe"),
            "-B -X utf8 " + target + (end>0 && !gui ? raw.Substring(end) : ""));
        start.UseShellExecute = false;
        start.EnvironmentVariables["CAPTURAURL_INSTALLED"]="1";
        if(gui) start.WorkingDirectory=root;
        try {
            using (var p=Process.Start(start)) {
                p.WaitForExit();
                if (gui && p.ExitCode>1) MessageBox.Show("Falha ao iniciar o CapturaURL. Reinstale a versão mais recente.");
                return p.ExitCode;
            }
        } catch (Exception) {
            if(gui) MessageBox.Show("Não foi possível iniciar o CapturaURL.");
            else Console.Error.WriteLine("Falha ao iniciar o motor.");
            return 1;
        }
    }
}

