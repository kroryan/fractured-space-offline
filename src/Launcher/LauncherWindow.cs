// Launcher start window: play mode cards, co-op options and extra paks.
// Artwork is read from the player's own game folder and is optional; nothing is redistributed.
// C# 5 (compiled with .NET Framework csc).
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Net;
using System.Windows.Forms;

sealed class LauncherWindow : Form
{
    static readonly Color Back = Color.FromArgb(7, 10, 16), Surface = Color.FromArgb(11, 17, 26), Field = Color.FromArgb(18, 27, 40),
        Edge = Color.FromArgb(48, 62, 78), Text1 = Color.FromArgb(223, 231, 239), Text2 = Color.FromArgb(147, 163, 181),
        Accent = Color.FromArgb(255, 160, 34);
    const string Ui = @"spacegame\Content\UIResources\frontend\";

    public int Mode;               // 0 solo, 1 host, 2 join
    public string HostIp = "127.0.0.1", BindIp = "0.0.0.0";
    public int Players = 2, HostTeam = 2;
    public bool SafeMode;

    readonly string game;
    readonly PrivateFontCollection fonts = new PrivateFontCollection();
    readonly Card[] cards = new Card[3];
    readonly Panel[] options = new Panel[3];
    readonly Panel play, paks;
    readonly Label playTab, paksTab;
    readonly FlowLayoutPanel pakList;
    readonly TextBox ip;
    readonly ComboBox bind, split;
    readonly CheckBox safe;

    public LauncherWindow(string title, string gameRoot, int mode, int players, int hostTeam, bool safeMode, List<string> addresses)
    {
        game = gameRoot; Mode = mode < 0 || mode > 2 ? 0 : mode; Players = players; HostTeam = hostTeam; SafeMode = safeMode;
        foreach (string weight in new[] { "Regular", "Bold" })
            try { fonts.AddFontFile(Asset(@"fonts\AeroMaticsDisplay\Aero Matics Display " + weight + ".ttf")); } catch { }

        Text = title; ClientSize = new Size(1040, 620); BackColor = Back; ForeColor = Text1; Font = new Font("Segoe UI", 10f);
        FormBorderStyle = FormBorderStyle.FixedSingle; MaximizeBox = false; StartPosition = FormStartPosition.CenterScreen;
        DoubleBuffered = true;
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
        BackgroundImage = Backdrop();

        Controls.Add(Caption("FRACTURED SPACE", 32, 22, 23f, Color.White));
        Controls.Add(Caption("OFFLINE EDITION", 36, 66, 9.5f, Accent));
        playTab = Tab("PLAY", 800); paksTab = Tab("EXTRA PAKS", 890);

        play = new Panel { Left = 32, Top = 112, Width = 976, Height = 400, BackColor = Color.Transparent };
        paks = new Panel { Left = 32, Top = 112, Width = 976, Height = 400, BackColor = Surface, Visible = false };
        Controls.Add(play); Controls.Add(paks);

        string[] names = { "SOLO VS AI", "HOST CO-OP", "JOIN CO-OP" };
        string[] about = { "Conquest, Frontline, legacy episodes and events against bots.",
            "Open a match and approve the friends who join you.", "Connect to a friend's match over LAN or VPN." };
        string[] art = { "solo-conquest.png", "quickplay.png", "pvp.png" };
        for (int i = 0; i < 3; i++)
        {
            int index = i;
            cards[i] = new Card(names[i], about[i], Cover(Asset(@"views\gamemodes\images\large\" + art[i]), 314, 146), Display(14f), Font)
                { Left = i * 330, Width = 316, Height = 252, TabIndex = i };
            cards[i].Click += (s, e) => Choose(index);
            cards[i].DoubleClick += (s, e) => { Choose(index); Accept(); };
            play.Controls.Add(cards[i]);
            options[i] = new Panel { Top = 268, Width = 976, Height = 132, BackColor = Surface };
            play.Controls.Add(options[i]);
        }

        options[0].Controls.Add(Note("In game: BATTLE  >  Solo. Charon, Christmas, Nebula Storm, Conquest 3v3 and the original tutorial are under Legacy Episodes.", 20, 54, 930));

        options[1].Controls.Add(Note("Address guests connect to", 20, 14, 400));
        bind = Combo(20, 38, 450); foreach (string a in addresses) bind.Items.Add(a);
        if (bind.Items.Count > 0) bind.SelectedIndex = 0;
        options[1].Controls.Add(Note("Human players", 496, 14, 400));
        split = Combo(496, 38, 450);
        for (int total = 2; total <= 4; total++)
            for (int mine = total; mine >= 1; mine--)
            {
                split.Items.Add(new Split { Total = total, Mine = mine });
                if (total == players && mine == hostTeam) split.SelectedIndex = split.Items.Count - 1;
            }
        if (split.SelectedIndex < 0) split.SelectedIndex = 0;
        options[1].Controls.Add(bind); options[1].Controls.Add(split);
        options[1].Controls.Add(Note("Experimental. Guests need TCP 8090 and UDP 7777; a VPN such as Tailscale avoids opening router ports.", 20, 88, 930));

        options[2].Controls.Add(Note("Host IP address", 20, 14, 400));
        ip = new TextBox { Left = 20, Top = 38, Width = 450, BackColor = Field, ForeColor = Text1, BorderStyle = BorderStyle.FixedSingle, Text = HostIp };
        options[2].Controls.Add(ip);

        paks.Controls.Add(Note("Event maps and mods in spacegame\\Content\\BootstrapperPaks. The patched game loads every enabled pak; the original game ignores this folder.", 20, 16, 930));
        pakList = new FlowLayoutPanel { Left = 20, Top = 52, Width = 936, Height = 290, AutoScroll = true, BackColor = Surface, FlowDirection = FlowDirection.TopDown, WrapContents = false };
        paks.Controls.Add(pakList);
        safe = new CheckBox { Left = 22, Top = 358, Width = 420, Text = "Safe mode: start without any extra paks", Checked = safeMode, BackColor = Surface };
        paks.Controls.Add(safe);
        Button folder = Flat("Open folder", 836, 352, 120, 34);
        folder.Click += (s, e) => { try { string f = ExtraPaks.Folder(game); Directory.CreateDirectory(f); System.Diagnostics.Process.Start(f); } catch (Exception error) { Problem(error.Message); } };
        paks.Controls.Add(folder);

        Controls.Add(new Label { Left = 32, Top = 556, Width = 700, Height = 24, ForeColor = Text2, BackColor = Color.Transparent,
            Text = game == null ? "Game folder not found. Run the installer again." : "Ready" });
        Button go = Flat("PLAY", 828, 538, 180, 54);
        go.BackColor = Accent; go.ForeColor = Color.FromArgb(26, 16, 6); go.Font = Display(17f); go.FlatAppearance.BorderColor = Color.FromArgb(255, 208, 138);
        go.FlatAppearance.MouseOverBackColor = Color.FromArgb(255, 190, 95); go.Enabled = game != null;
        go.Click += (s, e) => Accept();
        Controls.Add(go); AcceptButton = go;

        playTab.Click += (s, e) => ShowPage(false);
        paksTab.Click += (s, e) => ShowPage(true);
        ShowPage(false); Choose(Mode); FillPaks();
    }

    sealed class Split
    {
        public int Total, Mine;
        public override string ToString()
        {
            return Mine == Total ? Total + " players, all together" : Total + " players: " + Mine + " on your team, " + (Total - Mine) + " against";
        }
    }

    sealed class Card : Control
    {
        readonly string title, about; readonly Image art; readonly Font titleFont, textFont; bool hover, chosen;
        public Card(string t, string a, Image i, Font tf, Font xf)
        {
            title = t; about = a; art = i; titleFont = tf; textFont = xf; Cursor = Cursors.Hand; TabStop = true; AccessibleName = t;
            AccessibleRole = AccessibleRole.RadioButton;
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.Selectable | ControlStyles.StandardClick | ControlStyles.StandardDoubleClick, true);
        }
        public bool Chosen { set { chosen = value; Invalidate(); } }
        protected override void OnMouseEnter(EventArgs e) { hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hover = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnGotFocus(EventArgs e) { Invalidate(); base.OnGotFocus(e); }
        protected override void OnLostFocus(EventArgs e) { Invalidate(); base.OnLostFocus(e); }
        protected override void OnKeyDown(KeyEventArgs e) { if (e.KeyCode == Keys.Space) OnClick(EventArgs.Empty); base.OnKeyDown(e); }
        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.Clear(chosen ? Color.FromArgb(38, 28, 14) : hover ? Color.FromArgb(20, 31, 45) : Surface);
            if (art != null) g.DrawImage(art, 1, 1, Width - 2, 146);
            TextRenderer.DrawText(g, title, titleFont, new Point(14, 160), Color.White);
            TextRenderer.DrawText(g, about, textFont, new Rectangle(16, 192, Width - 30, 52), Text2, TextFormatFlags.WordBreak);
            using (var pen = new Pen(chosen ? Accent : hover || Focused ? Color.FromArgb(255, 201, 138) : Edge, chosen ? 2f : 1f))
                g.DrawRectangle(pen, chosen ? 1 : 0, chosen ? 1 : 0, Width - (chosen ? 2 : 1), Height - (chosen ? 2 : 1));
        }
    }

    string Asset(string relative) { return game == null ? "" : Path.Combine(game, Ui + relative); }

    Font Display(float size)
    {
        return fonts.Families.Length > 0 ? new Font(fonts.Families[0], size) : new Font("Segoe UI Semibold", size);
    }

    static Bitmap Cover(string path, int width, int height)
    {
        try
        {
            using (var source = Image.FromFile(path))
            {
                float scale = Math.Max((float)width / source.Width, (float)height / source.Height);
                float w = source.Width * scale, h = source.Height * scale;
                var result = new Bitmap(width, height);
                using (Graphics g = Graphics.FromImage(result))
                {
                    g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                    g.DrawImage(source, (width - w) / 2, (height - h) / 2, w, h);
                }
                return result;
            }
        }
        catch { return null; }
    }

    Bitmap Backdrop()
    {
        int w = ClientSize.Width, h = ClientSize.Height;
        Bitmap image = Cover(Asset(@"images\bg.jpg"), w, h) ?? new Bitmap(w, h);
        using (Graphics g = Graphics.FromImage(image))
        using (var shade = new LinearGradientBrush(new Rectangle(0, -1, w, h + 2), Color.FromArgb(90, 5, 8, 14), Color.FromArgb(245, 5, 8, 14), 90f))
            g.FillRectangle(shade, 0, 0, w, h);
        return image;
    }

    Label Caption(string text, int x, int y, float size, Color color)
    {
        return new Label { Text = text, Left = x, Top = y, AutoSize = true, Font = Display(size), ForeColor = color, BackColor = Color.Transparent };
    }

    Label Tab(string text, int x)
    {
        Label tab = Caption(text, x, 42, 11f, Text1); tab.Cursor = Cursors.Hand; tab.AccessibleRole = AccessibleRole.PageTab; Controls.Add(tab); return tab;
    }

    static Label Note(string text, int x, int y, int width)
    {
        return new Label { Text = text, Left = x, Top = y, Width = width, Height = 24, ForeColor = Text2, BackColor = Color.Transparent };
    }

    static ComboBox Combo(int x, int y, int width)
    {
        return new ComboBox { Left = x, Top = y, Width = width, DropDownStyle = ComboBoxStyle.DropDownList, FlatStyle = FlatStyle.Flat, BackColor = Field, ForeColor = Text1 };
    }

    static Button Flat(string text, int x, int y, int width, int height)
    {
        var button = new Button { Text = text, Left = x, Top = y, Width = width, Height = height, FlatStyle = FlatStyle.Flat, BackColor = Color.FromArgb(24, 35, 50), ForeColor = Text1, Cursor = Cursors.Hand };
        button.FlatAppearance.BorderColor = Edge; button.FlatAppearance.MouseOverBackColor = Color.FromArgb(36, 54, 76);
        return button;
    }

    void ShowPage(bool extra)
    {
        play.Visible = !extra; paks.Visible = extra;
        playTab.ForeColor = extra ? Text1 : Accent; paksTab.ForeColor = extra ? Accent : Text1;
    }

    void Choose(int mode)
    {
        Mode = mode;
        for (int i = 0; i < 3; i++) { cards[i].Chosen = i == mode; options[i].Visible = i == mode; }
    }

    void Problem(string text) { MessageBox.Show(this, text, Text, MessageBoxButtons.OK, MessageBoxIcon.Warning); }

    void FillPaks()
    {
        pakList.Controls.Clear();
        if (game != null)
            foreach (ExtraPaks.Item found in ExtraPaks.List(game))
            {
                ExtraPaks.Item item = found;
                var box = new CheckBox { Width = 900, Height = 30, Checked = item.Enabled, Enabled = !item.Duplicate,
                    Text = item.Name + (item.Duplicate ? "   (duplicate: delete one copy)" : item.Included ? "   (included)" : "   (added by you)") };
                box.CheckedChanged += (s, e) =>
                {
                    try { ExtraPaks.SetEnabled(item, box.Checked); } catch (Exception error) { Problem(error.Message); }
                    BeginInvoke(new Action(FillPaks));
                };
                pakList.Controls.Add(box);
            }
        if (pakList.Controls.Count == 0) pakList.Controls.Add(Note("No extra paks installed.", 0, 0, 900));
    }

    void Accept()
    {
        IPAddress parsed;
        if (Mode == 2 && !IPAddress.TryParse(ip.Text.Trim(), out parsed)) { Problem("Enter the host's IP address."); return; }
        HostIp = ip.Text.Trim();
        BindIp = bind.SelectedItem == null ? "0.0.0.0" : bind.SelectedItem.ToString().Split(' ')[0];
        var chosen = (Split)split.SelectedItem; Players = chosen.Total; HostTeam = chosen.Mine; SafeMode = safe.Checked;
        DialogResult = DialogResult.OK;
    }
}
