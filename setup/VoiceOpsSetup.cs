// Voice Ops setup: one file to send a player. It downloads the newest Voice Ops from its repository, puts it in a
// folder, puts an icon on the desktop, and starts the game's own installer (install-voiceops.bat), which downloads
// what the game needs (about 5 GB). The game updates itself at each start after that, so this file never goes stale.
//
// Built with the C# compiler that comes with Windows: tools\make_setup.ps1.
//
//     VoiceOpsSetup.exe                         the window
//     VoiceOpsSetup.exe /quiet /dir <folder>    no window: fetch the game into that folder (exit code 0 if it worked)
//         /noshortcut   no desktop icon          /noinstall   don't start the game's installer
//         /desktop <folder>   the icon goes in that folder instead of on the desktop (to test it)
//         /shot <png>   only draw the window into that picture, and stop (to check how it looks)
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows.Forms;

static class Setup
{
    public const string Repo = "https://github.com/BobbyEBaby/voice-ops";
    public const string ZipUrl = Repo + "/archive/refs/heads/main.zip";

    public static string DefaultFolder()
    {
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "VoiceOps");
    }

    /// The newest game, downloaded and unpacked into folder (over an older copy: its runtime\, logs\ and settings stay).
    public static async Task Fetch(string folder, Action<string, int> say)
    {
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
        Directory.CreateDirectory(folder);
        string zip = Path.Combine(Path.GetTempPath(), "voiceops-" + Guid.NewGuid().ToString("N") + ".zip");
        try
        {
            using (var web = new WebClient())
            {
                web.Headers.Add("User-Agent", "VoiceOpsSetup");
                web.DownloadProgressChanged += (s, e) =>
                    say("Downloading Voice Ops… " + (e.BytesReceived / 1048576.0).ToString("0.0") + " MB", -1);
                await web.DownloadFileTaskAsync(new Uri(ZipUrl), zip);
            }
            say("Unpacking…", -1);
            await Task.Run(() => Unpack(zip, folder));
        }
        finally
        {
            try { File.Delete(zip); } catch (IOException) { }
        }
        if (!File.Exists(Path.Combine(folder, "install-voiceops.bat")))
            throw new InvalidDataException("The download didn't have the game in it.");
    }

    /// GitHub's zip has everything inside one top folder ("voice-ops-main"): its contents go into folder.
    static void Unpack(string zip, string folder)
    {
        string root = Path.GetFullPath(folder).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        using (ZipArchive z = ZipFile.OpenRead(zip))
        {
            foreach (ZipArchiveEntry e in z.Entries)
            {
                int cut = e.FullName.IndexOf('/');
                string rel = cut < 0 ? "" : e.FullName.Substring(cut + 1);
                if (rel.Length == 0) continue;
                string to = Path.GetFullPath(Path.Combine(root, rel.Replace('/', Path.DirectorySeparatorChar)));
                if (!to.StartsWith(root, StringComparison.OrdinalIgnoreCase)) continue;      // nothing outside the folder
                if (rel.EndsWith("/")) { Directory.CreateDirectory(to); continue; }
                Directory.CreateDirectory(Path.GetDirectoryName(to));
                e.ExtractToFile(to, true);
            }
        }
    }

    /// The game's icon, kept in its runtime\ folder (an update never touches that), and "Voice Ops" on the desktop.
    /// An icon of that name for another Voice Ops folder is left alone: this one is then "Voice Ops (2)".
    public static void Shortcut(string folder, string desktop)
    {
        string ico = Path.Combine(folder, "runtime", "voiceops.ico");
        Directory.CreateDirectory(Path.GetDirectoryName(ico));
        using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("voiceops.ico"))
        using (FileStream f = File.Create(ico))
            s.CopyTo(f);
        string desk = desktop ?? Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        string lnk;
        for (int n = 1; ; n++)
        {
            lnk = Path.Combine(desk, n == 1 ? "Voice Ops.lnk" : "Voice Ops (" + n + ").lnk");
            if (!File.Exists(lnk)) break;
            string was = (string)shell.CreateShortcut(lnk).WorkingDirectory;
            if (string.Equals(was.TrimEnd('\\'), folder.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase)) break;
        }
        dynamic link = shell.CreateShortcut(lnk);
        link.TargetPath = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),
                                       @"WindowsPowerShell\v1.0\powershell.exe");
        link.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"" +
                         Path.Combine(folder, "launch.ps1") + "\"";
        link.WorkingDirectory = folder;
        link.IconLocation = ico + ",0";
        link.Description = "Voice Ops: a squad battle you command by voice";
        link.Save();
    }

    /// The game's own installer, in its own window: it says what it is downloading and when it has finished.
    public static void RunInstaller(string folder)
    {
        Process.Start(new ProcessStartInfo
        {
            FileName = Path.Combine(folder, "install-voiceops.bat"),
            WorkingDirectory = folder,
            UseShellExecute = true,
        });
    }

    [STAThread]
    static int Main(string[] args)
    {
        string dir = null, shot = null, desktop = null;
        bool quiet = false, shortcut = true, install = true;
        for (int i = 0; i < args.Length; i++)
        {
            string a = args[i].ToLowerInvariant();
            if (a == "/quiet") quiet = true;
            else if (a == "/noshortcut") shortcut = false;
            else if (a == "/noinstall") install = false;
            else if (a == "/dir" && i + 1 < args.Length) dir = args[++i];
            else if (a == "/shot" && i + 1 < args.Length) shot = args[++i];
            else if (a == "/desktop" && i + 1 < args.Length) desktop = args[++i];
        }
        if (quiet)
        {
            try
            {
                string folder = Path.GetFullPath(dir ?? DefaultFolder());
                Fetch(folder, (t, p) => { }).GetAwaiter().GetResult();
                if (shortcut) Shortcut(folder, desktop);
                if (install) RunInstaller(folder);
                return 0;
            }
            catch (Exception e)
            {
                Console.Error.WriteLine(e.Message);
                return 1;
            }
        }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        var form = new SetupForm(dir);
        if (shot != null)
        {
            form.Show();
            using (var bmp = new Bitmap(form.Width, form.Height))
            {
                form.DrawToBitmap(bmp, new Rectangle(0, 0, form.Width, form.Height));
                bmp.Save(shot, System.Drawing.Imaging.ImageFormat.Png);
            }
            return 0;
        }
        Application.Run(form);
        return 0;
    }
}

class SetupForm : Form
{
    readonly TextBox folder = new TextBox();
    readonly Button browse = new Button(), go = new Button();
    readonly CheckBox icon = new CheckBox();
    readonly Label status = new Label();
    readonly ProgressBar bar = new ProgressBar();
    bool done;

    public SetupForm(string dir)
    {
        Text = "Voice Ops setup";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Font = new Font("Segoe UI", 9.75f);
        AutoScaleMode = AutoScaleMode.Dpi;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(560, 404);
        BackColor = Color.White;

        var title = new Label { Text = "Voice Ops", Font = new Font("Segoe UI", 18f, FontStyle.Bold), AutoSize = true,
                                Location = new Point(22, 16) };
        var about = new Label
        {
            Location = new Point(24, 62), Size = new Size(512, 150),
            Text = "A squad battle you command by voice.\r\n\r\n" +
                   "This puts the game in the folder below and then starts its installer, which downloads what the " +
                   "game needs: about 5 GB, so it takes a while. Everything stays inside that folder.\r\n\r\n" +
                   "You need Windows 10 or 11, an NVIDIA graphics card (RTX 20 series or newer, driver 580 or " +
                   "newer) and about 9 GB of free disk.",
        };
        var where = new Label { Text = "Folder for the game:", AutoSize = true, Location = new Point(24, 222) };
        folder.Location = new Point(26, 244);
        folder.Size = new Size(412, 25);
        folder.Text = dir ?? Setup.DefaultFolder();
        browse.Text = "Browse…";
        browse.Location = new Point(446, 242);
        browse.Size = new Size(90, 29);
        browse.Click += (s, e) =>
        {
            using (var d = new FolderBrowserDialog { Description = "The folder Voice Ops goes in (a \"VoiceOps\" folder is made inside it)" })
                if (d.ShowDialog(this) == DialogResult.OK) folder.Text = Path.Combine(d.SelectedPath, "VoiceOps");
        };
        icon.Text = "Put a Voice Ops icon on my desktop";
        icon.Checked = true;
        icon.AutoSize = true;
        icon.Location = new Point(26, 282);
        bar.Location = new Point(26, 318);
        bar.Size = new Size(510, 10);
        bar.Style = ProgressBarStyle.Marquee;
        bar.MarqueeAnimationSpeed = 0;
        bar.Visible = false;
        status.Location = new Point(24, 334);
        status.Size = new Size(512, 22);
        status.ForeColor = Color.FromArgb(70, 70, 70);
        go.Text = "Install";
        go.Font = new Font(Font, FontStyle.Bold);
        go.Size = new Size(120, 34);
        go.Location = new Point(416, 358);
        go.Click += async (s, e) => await Install();
        // (no default button: a stray Enter must not start a 5 GB install)
        Controls.AddRange(new Control[] { title, about, where, folder, browse, icon, bar, status, go });
    }

    async Task Install()
    {
        if (done) { Close(); return; }
        string to;
        try { to = Path.GetFullPath(folder.Text.Trim()); }
        catch (Exception) { status.Text = "That isn't a folder name Windows can use."; return; }
        folder.Enabled = browse.Enabled = icon.Enabled = go.Enabled = false;
        bar.Visible = true;
        bar.MarqueeAnimationSpeed = 30;
        try
        {
            await Setup.Fetch(to, (t, p) => BeginInvoke((Action)(() => status.Text = t)));
            if (icon.Checked) Setup.Shortcut(to, null);
            Setup.RunInstaller(to);
            status.Text = "The game's installer is running in its own window. When it says it has finished, start " +
                          "Voice Ops" + (icon.Checked ? " from the icon on your desktop." : " with start-voicemaze.bat in its folder.");
            status.Size = new Size(380, 44);
            status.Location = new Point(24, 334);
            done = true;
            go.Text = "Close";
        }
        catch (Exception e)
        {
            status.Text = "That didn't work: " + e.Message;
            folder.Enabled = browse.Enabled = icon.Enabled = true;
        }
        bar.MarqueeAnimationSpeed = 0;
        bar.Visible = false;
        go.Enabled = true;
    }
}
