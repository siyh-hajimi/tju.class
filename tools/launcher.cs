using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

// 启动器：双击后找 Python、启动本地服务、自动打开浏览器，全程不弹黑窗口。
// 编译：csc /target:winexe /out:启动平台.exe launcher.cs
class Launcher
{
    [STAThread]
    static int Main(string[] args)
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        string serverPy = Path.Combine(baseDir, @"src\server.py");

        if (!File.Exists(serverPy))
        {
            MessageBox.Show(
                "找不到 src\\server.py。\n\n请把这个 exe 放在项目根目录（和 src、web、prompts 同一层）。",
                "启动失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }

        string python = FindPython();
        Log(baseDir, "启动目录: " + baseDir);
        Log(baseDir, "找到 Python: " + (python ?? "(无)"));
        if (python == null)
        {
            MessageBox.Show(
                "没有找到可用的 Python。\n\n" +
                "请到 python.org 装一个（安装时勾选 Add python.exe to PATH），\n" +
                "或者用项目里的「启动平台.bat」查看具体报错。",
                "启动失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }

        string arguments = python.EndsWith("py.exe", StringComparison.OrdinalIgnoreCase) ||
                           string.Equals(python, "py", StringComparison.OrdinalIgnoreCase)
            ? "-3 \"" + serverPy + "\" --open"
            : "\"" + serverPy + "\" --open";

        try
        {
            var psi = new ProcessStartInfo(python, arguments);
            psi.WorkingDirectory = baseDir;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            Log(baseDir, "命令: " + python + " " + arguments);
            var proc = Process.Start(psi);
            System.Threading.Thread.Sleep(1500);
            Log(baseDir, proc == null ? "Process.Start 返回 null"
                                     : "已启动 PID " + proc.Id + "，存活=" + (!proc.HasExited));
            return 0;
        }
        catch (Exception ex)
        {
            Log(baseDir, "异常: " + ex.Message);
            MessageBox.Show("启动出错：" + ex.Message, "启动失败",
                MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static void Log(string dir, string msg)
    {
        try
        {
            File.AppendAllText(Path.Combine(dir, "启动日志.txt"),
                DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "  " + msg + "\r\n");
        }
        catch { }
    }

    static string FindPython()
    {
        // 1) py 启动器（只有真装了 Python 才有）
        foreach (var name in new[] { "py.exe", "py" })
        {
            string full = FindOnPath(name);
            if (full != null) return full;
        }

        // 2) DSH 自带的解释器（这台机器上有）
        string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        string bundled = Path.Combine(home,
            @".dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe");
        if (File.Exists(bundled)) return bundled;

        // 3) PATH 里的 python（注意 Windows 应用商店的假 python 也会在这）
        string python = FindOnPath("python.exe");
        if (python != null) return python;

        return null;
    }

    static string FindOnPath(string fileName)
    {
        string path = Environment.GetEnvironmentVariable("PATH");
        if (string.IsNullOrEmpty(path)) return null;
        foreach (var dir in path.Split(';'))
        {
            if (string.IsNullOrWhiteSpace(dir)) continue;
            try
            {
                string candidate = Path.Combine(dir.Trim(), fileName);
                if (File.Exists(candidate)) return candidate;
            }
            catch { }
        }
        return null;
    }
}
