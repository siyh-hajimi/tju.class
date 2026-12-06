using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Windows.Forms;

// 启动器：双击 → 找 Python → 挑空闲端口起服务 → 确认活了 → 用 Edge 的应用模式
// 开一个独立窗口（无地址栏/无标签页）→ 窗口关掉时顺手把服务停掉。
// 编译：csc /target:winexe /r:System.Windows.Forms.dll /out:启动平台.exe tools\launcher.cs
class Launcher
{
    const int PORT_START = 8765;
    const int PORT_END = 8775;

    [STAThread]
    static int Main(string[] args)
    {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        try
        {
            return Run(baseDir, args);
        }
        catch (Exception ex)
        {
            Log(baseDir, "未捕获异常: " + ex);
            MessageBox.Show("启动器出错：\n" + ex.Message + "\n\n日志：" +
                Path.Combine(baseDir, "启动日志.txt"),
                "启动失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static int Run(string baseDir, string[] args)
    {
        string serverPy = Path.Combine(baseDir, @"src\server.py");

        if (!File.Exists(serverPy))
        {
            MessageBox.Show(
                "找不到 src\\server.py。\n\n请把这个 exe 放在项目根目录（和 src、web、prompts 同一层）。",
                "启动失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }

        // 1) 已有实例在跑，直接把窗口拉起来
        for (int p = PORT_START; p <= PORT_END; p++)
        {
            if (IsOurServer(p))
            {
                Log(baseDir, "已有实例在 " + p + "，打开应用窗口");
                OpenAppWindow(baseDir, p, null);
                return 0;
            }
        }

        // 2) 挑空闲端口
        int port = FindFreePort(PORT_START, PORT_END);
        if (port < 0)
        {
            MessageBox.Show("8765–8775 端口全被占用了，先关掉一些程序再试。",
                "启动失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }

        // 3) 找 Python
        string python = FindPython();
        Log(baseDir, "端口 " + port + " | Python: " + (python ?? "(无)"));
        if (python == null)
        {
            MessageBox.Show(
                "没有找到可用的 Python。\n\n请到 python.org 装一个（安装时勾选 Add python.exe to PATH），\n" +
                "或者双击项目里的「启动平台.bat」查看具体报错。",
                "启动失败", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }

        // 4) 起服务
        string arguments = IsPyLauncher(python)
            ? "-3 \"" + serverPy + "\" --port " + port
            : "\"" + serverPy + "\" --port " + port;

        Process server;
        try
        {
            var psi = new ProcessStartInfo(python, arguments);
            psi.WorkingDirectory = baseDir;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            server = Process.Start(psi);
            Log(baseDir, "命令: " + python + " " + arguments + " | PID " + (server == null ? "null" : server.Id.ToString()));
        }
        catch (Exception ex)
        {
            Log(baseDir, "启动异常: " + ex.Message);
            MessageBox.Show("启动出错：" + ex.Message, "启动失败",
                MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }

        // 5) 等它响应
        bool ok = false;
        for (int i = 0; i < 40; i++)
        {
            Thread.Sleep(500);
            if (IsOurServer(port)) { ok = true; break; }
        }
        if (!ok)
        {
            Log(baseDir, "等待超时，端口 " + port + " 没响应");
            MessageBox.Show(
                "服务起来了但一直没响应（端口 " + port + "）。\n\n" +
                "排查：双击项目里的「启动平台.bat」，它会显示具体报错。\n" +
                "日志：" + Path.Combine(baseDir, "启动日志.txt"),
                "启动超时", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }

        Log(baseDir, "服务就绪: http://127.0.0.1:" + port);

        // 6) 开独立窗口，并在窗口关闭后停掉服务
        Process app = OpenAppWindow(baseDir, port, server);
        if (app != null)
        {
            try { app.WaitForExit(); } catch { }
            Log(baseDir, "窗口已关闭，停止服务");
            StopServer(server);
        }
        return 0;
    }

    /// 用 Edge/Chrome 的应用模式开一个无地址栏的独立窗口
    static Process OpenAppWindow(string baseDir, int port, Process server)
    {
        string url = "http://127.0.0.1:" + port;
        string browser = FindBrowser();
        // 配置目录放在 exe 旁边的 .appprofile：沙箱/权限受限的机器上也能跑，
        // 而且卸载时删掉这个文件夹就干净了
        string profile = Path.Combine(baseDir, ".appprofile");

        if (browser != null)
        {
            try
            {
                var psi = new ProcessStartInfo(browser,
                    "--app=" + url +
                    " --window-size=1280,860" +
                    " --user-data-dir=\"" + profile + "\"" +
                    " --no-first-run --no-default-browser-check");
                psi.UseShellExecute = false;
                var p = Process.Start(psi);
                // 给它 2.5 秒：真开了窗口就继续等它关闭；瞬间退出的说明应用模式没成
                Thread.Sleep(2500);
                if (!p.HasExited)
                {
                    Log(baseDir, "应用窗口已打开: " + url);
                    return p;
                }
                Log(baseDir, "应用模式启动后立即退出（退出码 " + p.ExitCode + "），退回默认浏览器");
            }
            catch (Exception ex)
            {
                Log(baseDir, "应用模式失败: " + ex.Message);
            }
        }

        // 没有 Edge/Chrome 就退回默认浏览器
        try
        {
            Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
            Log(baseDir, "退回默认浏览器: " + url);
        }
        catch (Exception ex)
        {
            Log(baseDir, "打开浏览器失败: " + ex.Message);
            MessageBox.Show("服务已启动，但没能自动打开窗口。\n\n请手动访问：\n" + url,
                "请手动打开", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
        return null;
    }

    static void StopServer(Process server)
    {
        if (server == null) return;
        try
        {
            if (!server.HasExited)
            {
                var psi = new ProcessStartInfo("taskkill", "/PID " + server.Id + " /T /F");
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                Process.Start(psi).WaitForExit(3000);
            }
        }
        catch { }
    }

    static string FindBrowser()
    {
        string[] paths = {
            @"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            @"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            @"C:\Program Files\Google\Chrome\Application\chrome.exe",
            @"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
        };
        foreach (var p in paths) if (File.Exists(p)) return p;
        return null;
    }

    static bool IsPyLauncher(string python)
    {
        return string.Equals(Path.GetFileName(python), "py.exe", StringComparison.OrdinalIgnoreCase);
    }

    static bool IsOurServer(int port)
    {
        try
        {
            var req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + port + "/api/status");
            req.Timeout = 800;
            req.ReadWriteTimeout = 800;
            req.Proxy = null;
            using (var resp = (HttpWebResponse)req.GetResponse())
            using (var sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
            {
                return sr.ReadToEnd().Contains("ui_profiles");
            }
        }
        catch { return false; }
    }

    static int FindFreePort(int start, int end)
    {
        for (int p = start; p <= end; p++)
        {
            TcpListener listener = null;
            try
            {
                listener = new TcpListener(IPAddress.Loopback, p);
                listener.Start();
                listener.Stop();
                return p;
            }
            catch
            {
                if (listener != null) { try { listener.Stop(); } catch { } }
            }
        }
        return -1;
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
        foreach (var name in new[] { "py.exe", "py" })
        {
            string full = FindOnPath(name);
            if (full != null) return full;
        }

        string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        string bundled = Path.Combine(home,
            @".dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe");
        if (File.Exists(bundled)) return bundled;

        return FindOnPath("python.exe");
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
