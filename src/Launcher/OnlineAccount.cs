// Discord sign-in for the community servers (lifeline.returnvector.net).
// Same flow as Tigerhacker/fractured-bootstrapper v2.1.2: the browser signs in with Discord and the
// community backend hands the token back through a fracturedspace://auth/discord/<token> link.
// The token is encrypted for the Windows user and only sent to that backend and to the game.
// C# 5 (compiled with .NET Framework csc).
using System;
using System.Collections.Generic;
using System.IO;
using System.Net.Security;
using System.Net.Sockets;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using Microsoft.Win32;

sealed class OnlineAccount
{
    const string Host = "lifeline.returnvector.net";
    public const string Backend = "https://" + Host;
    public const string SignInUrl = "https://discord.com/api/oauth2/authorize?client_id=518348437125857280" +
        "&redirect_uri=https%3A%2F%2Flifeline.returnvector.net%2Fapi%2Fv0%2Fdiscord%2Foauth&response_type=code&scope=identify&state=launcher";
    public const string ManualUrl = Backend + "/static/discord_manual.html";
    const string UpstreamPatchLevel = "35"; // the client patch the backend knows this payload as
    const string LinkKey = @"Software\Classes\fracturedspace";

    public class SignInException : Exception { public SignInException(string m) : base(m) { } }

    readonly string file, pending;
    public string Token = "", Name = "";

    public OnlineAccount(string folder)
    {
        file = Path.Combine(folder, "online-account.dat"); pending = Path.Combine(folder, "online-sign-in-pending");
        Load();
    }

    public void Load()
    {
        Token = Name = "";
        try
        {
            string[] parts = Encoding.UTF8.GetString(ProtectedData.Unprotect(File.ReadAllBytes(file), null, DataProtectionScope.CurrentUser)).Split(new[] { '\n' }, 2);
            if (ValidToken(parts[0])) { Token = parts[0]; Name = parts[1]; }
        }
        catch { }
    }

    public DateTime Stamp { get { return File.GetLastWriteTimeUtc(file); } } // a fixed date when missing

    void Save(string token, string name)
    {
        File.WriteAllBytes(file, ProtectedData.Protect(Encoding.UTF8.GetBytes(token + "\n" + name), null, DataProtectionScope.CurrentUser));
        Token = token; Name = name;
    }

    public void SignOut() { File.Delete(file); File.Delete(pending); Token = Name = ""; }

    // The token ends up on the game's command line: accept only characters that cannot break out of it.
    public static bool ValidToken(string token)
    {
        return token != null && token.Length <= 4096 && Regex.IsMatch(token, @"\A[A-Za-z0-9._~+/=][A-Za-z0-9._~+/=-]*\z");
    }

    public static bool IsLink(string argument)
    {
        return argument.StartsWith("fracturedspace://", StringComparison.OrdinalIgnoreCase);
    }

    public void Begin()
    {
        using (RegistryKey key = Registry.CurrentUser.CreateSubKey(LinkKey))
        {
            key.SetValue("", "URL:Fractured Space"); key.SetValue("URL Protocol", "");
            using (RegistryKey command = key.CreateSubKey(@"shell\open\command"))
                command.SetValue("", "\"" + System.Windows.Forms.Application.ExecutablePath + "\" \"%1\"");
        }
        File.WriteAllText(pending, "");
    }

    // Any web page can open such a link, so only a sign-in this launcher just started is accepted.
    public bool AcceptLink(string link)
    {
        Match match = Regex.Match(link, @"\Afracturedspace://auth/discord/([^/]+)/?\z", RegexOptions.IgnoreCase);
        string token = match.Success ? Uri.UnescapeDataString(match.Groups[1].Value) : "";
        bool fresh = File.Exists(pending) && DateTime.UtcNow - File.GetLastWriteTimeUtc(pending) < TimeSpan.FromMinutes(15);
        if (!ValidToken(token) || !fresh) return false;
        File.Delete(pending);
        Save(token, "");
        return true;
    }

    public void EnterCode(string code) { Save(code, ""); }

    // Asks the backend about the token, stores the renewed one and returns an optional notice.
    public string Check()
    {
        if (!ValidToken(Token)) throw new SignInException("Sign in with Discord first.");
        string body;
        int status;
        try { status = RequestCheck(Token, out body); }
        catch (Exception error) { throw new Exception("The community server could not be reached.\n" + error.Message); }
        if (status == 401) { SignOut(); throw new SignInException("The Discord sign-in has expired. Sign in again."); }
        object name = null, token = null, message = null;
        try
        {
            var data = (Dictionary<string, object>)new JavaScriptSerializer().DeserializeObject(body);
            data.TryGetValue("username", out name); data.TryGetValue("token", out token); data.TryGetValue("message", out message);
        }
        catch { }
        if (status != 200 || !(name is string) || !ValidToken(token as string))
            throw new Exception("The community server gave an unexpected answer (HTTP " + status + ").");
        Save((string)token, (string)name);
        return Convert.ToString(message);
    }

    // The backend expects a GET with a body, which HttpWebRequest refuses to send. HTTP/1.0 avoids chunked replies.
    static int RequestCheck(string token, out string body)
    {
        using (var client = new TcpClient())
        {
            if (!client.ConnectAsync(Host, 443).Wait(15000)) throw new TimeoutException("Timed out.");
            client.ReceiveTimeout = client.SendTimeout = 15000;
            using (var stream = new SslStream(client.GetStream()))
            {
                stream.AuthenticateAsClient(Host, null, SslProtocols.Tls12, true);
                byte[] request = Encoding.ASCII.GetBytes("GET /api/v0/discord/bearercheck HTTP/1.0\r\nHost: " + Host +
                    "\r\nContent-Type: application/json\r\nUser-Agent: fractured-space-offline\r\nX-Patch-Level: " + UpstreamPatchLevel +
                    "\r\nContent-Length: " + token.Length + "\r\n\r\n" + token);
                stream.Write(request, 0, request.Length);
                string reply = new StreamReader(stream, Encoding.UTF8).ReadToEnd();
                int split = reply.IndexOf("\r\n\r\n", StringComparison.Ordinal);
                Match status = Regex.Match(reply, @"\AHTTP/1\.\d (\d{3})");
                if (split < 0 || !status.Success) throw new IOException("Invalid reply.");
                body = reply.Substring(split + 4);
                return int.Parse(status.Groups[1].Value);
            }
        }
    }
}
