using System;
using System.Globalization;

namespace ManakaDGLab.Telemetry
{
    // Display-only snapshot, independent of Unity and the device transport.
    internal sealed class EventHud
    {
        internal static readonly EventHud Empty = new EventHud();
        internal bool Visible, Urgent;
        internal string ATitle = "", AValue = "", AMeta = "";
        internal string BTitle = "", BValue = "", BMeta = "";
        internal string Cause = "none";
        internal int RemainingMs, DurationMs;
        internal float ProgressA, ProgressB;
        internal long ReceivedAt;

        internal static EventHud Parse(string text, long now)
        {
            string[] p = (text ?? "").Split('|');
            bool v2 = p[0] == "MANAKA_EVENT_V2";
            if ((!v2 && p[0] != "MANAKA_EVENT_V1") || p.Length != (v2 ? 19 : 14)
                || p[p.Length - 1] != "END" || (p[2] != "0" && p[2] != "1")
                || (p[3] != "0" && p[3] != "1")) return null;
            int seconds, urgent;
            float next;
            if (!int.TryParse(p[4], out seconds) || seconds < 0 || seconds > 300
                || !int.TryParse(p[12], out urgent)
                || !float.TryParse(p[11], NumberStyles.Float, CultureInfo.InvariantCulture, out next)
                || float.IsNaN(next) || float.IsInfinity(next)) return null;
            var e = new EventHud {
                Visible = p[2] == "1", ReceivedAt = now,
                ATitle = p[5], AValue = p[6], AMeta = p[7],
                BTitle = p[8], BValue = p[9], BMeta = p[10],
                Urgent = urgent == 1 && next > 0 && next <= 3
            };
            // V1 has no reliable cause. Preserve its strip without guessing
            // which rule fired from translated labels.
            if (!v2) return e;
            int remaining, duration, a, b;
            if (!int.TryParse(p[14], out remaining) || !int.TryParse(p[15], out duration)
                || !int.TryParse(p[16], out a) || !int.TryParse(p[17], out b)
                || duration < 1000 || duration > 300000 || remaining < 0 || remaining > duration
                || a < 0 || a > 1000 || b < 0 || b > 1000) return null;
            e.ProgressA = a / 1000f;
            e.ProgressB = b / 1000f;
            if (e.Visible && p[3] == "1" && remaining > 0
                && (p[13] == "failure" || p[13] == "home" || p[13] == "can-stop"))
            {
                e.Cause = p[13];
                e.RemainingMs = remaining;
                e.DurationMs = duration;
            }
            return e;
        }

        internal bool Fresh(long now)
        {
            return Visible && now >= ReceivedAt && now - ReceivedAt <= 500;
        }

        internal int Left(long now)
        {
            if (!Fresh(now)) return 0;
            return Math.Max(0, RemainingMs - (int)(now - ReceivedAt));
        }

        internal int CenterSeconds(long now)
        {
            if ((Cause != "failure" && Cause != "home") || string.IsNullOrEmpty(BValue)) return 0;
            return (Left(now) + 999) / 1000;
        }
    }
}
