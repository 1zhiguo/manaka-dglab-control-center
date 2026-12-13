// Compile alongside manaka_telemetry/EventHud.cs, outside the plugin.
// Accept actual UTF-8 datagrams, one per line, from the black-box capture.
using System;
using System.Text;
using ManakaDGLab.Telemetry;

class EventHudChecks
{
    static void Check(bool ok, string message)
    {
        if (!ok) throw new Exception(message);
    }

    static void Main()
    {
        const long now = 10000;
        Console.InputEncoding = new UTF8Encoding(false);
        int received = 0, failure = 0, home = 0, low = 0, hidden = 0;
        string line;
        while ((line = Console.ReadLine()) != null) {
            EventHud e = EventHud.Parse(line, now);
            Check(e != null && e.BTitle.StartsWith("失败惩罚"), "invalid event frame");
            ++received;
            if (!e.Visible) ++hidden;
            if (e.Cause == "failure") ++failure;
            if (e.Cause == "home") ++home;
            if (e.Cause == "can-stop") ++low;
            int seconds = e.CenterSeconds(now);
            if (e.Cause == "failure" || e.Cause == "home") {
                Check(seconds == int.Parse(line.Split('|')[4]) && seconds > 0, "wrong countdown");
            } else Check(seconds == 0, "unrelated event appeared in center");
            Check(e.CenterSeconds(now + 501) == 0, "stale overlay");
        }
        Check(failure > 0 && home > 0 && low > 0 && hidden > 0, "incomplete simulation");
        const string legacy = "MANAKA_EVENT_V1|1|1|1|1||||失败惩罚|0/2|惩罚中|-1|0|END";
        var v1 = EventHud.Parse(legacy, now);
        Check(v1 != null && v1.CenterSeconds(now) == 0, "V1 fallback");
        string prefix = legacy.Replace("V1", "V2").Replace("|END", "|failure|");
        var last = EventHud.Parse(prefix + "375|3000|500|1000|END", now);
        Check(last.CenterSeconds(now + 374) == 1 && last.CenterSeconds(now + 375) == 0, "terminal second");
        Check(EventHud.Parse(prefix + "4000|3000|0|0|END", now) == null, "invalid time");
        Check(EventHud.Parse(prefix + "1|3000|0|1001|END", now) == null, "invalid progress");
        Console.WriteLine("PASS frames={0} failure={1} home={2} low={3} hidden={4}",
            received, failure, home, low, hidden);
    }
}
