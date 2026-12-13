using System;
using System.Globalization;
using UnityEngine;
using UnityEngine.UI;

namespace ManakaDGLab.Telemetry
{
    // Native game canvas: resolution/window/fullscreen independent, display only.
    internal static class CustomHudCanvas
    {
        private const int Samples = 32;
        private sealed class Cell {
            internal GameObject Root;
            internal Text Title, Number, State;
            internal RectTransform Graph;
            internal Image[] Lines;
            internal Image[] Bars;
            internal float[] History = new float[Samples];
        }
        private static GameObject _root, _panel;
        private static Image _background;
        private sealed class EventCell {
            internal Image Root, Rule, Fill;
            internal Text Title, Value, Meta;
        }
        private static Image _eventBg, _center, _timeFill;
        private static Text _cause, _seconds, _unit;
        private static EventCell _a, _b;
        private static int _lastSecond;
        private static readonly Cell[] Cells = new Cell[6];
        private static float _nextDraw, _nextSample;
        private static bool _wasVisible;
        private static string _layout = "";
        private static readonly Color Pink = new Color(1f, .27f, .65f, .98f);
        private static readonly Color Lilac = new Color(.79f, .66f, 1f, .98f);
        private static readonly Color Gold = new Color(1f, .75f, .47f, .98f);
        private static Color CellColor(int i) { return i >= 4 ? Gold : i % 2 == 0 ? Pink : Lilac; }
        private static readonly Color Alert = new Color(1f, .30f, .38f, 1f);

        internal static void Tick()
        {
            HudStatus status = HudStatusReceiver.Snapshot();
            bool visible = status.Visible && Environment.TickCount64 - status.ReceivedAt <= 1000;
            if (_root == null && !visible) return;
            EnsureCreated();
            if (_panel == null) return;
            if (_panel.activeSelf != visible) _panel.SetActive(visible);
            if (!visible) {
                if (_eventBg != null) _eventBg.gameObject.SetActive(false);
                if (_center != null) _center.gameObject.SetActive(false);
                _wasVisible = false;
                return;
            }
            if (!_wasVisible) {
                foreach (Cell cell in Cells) Array.Clear(cell.History, 0, Samples);
                _wasVisible = true;
            }
            // Match the 30 FPS control-center preview without per-game-frame work.
            if (Time.unscaledTime < _nextDraw) return;
            _nextDraw = Time.unscaledTime + 1f / 30f;
            RectTransform canvas = _root.GetComponent<RectTransform>();
            if (canvas == null || canvas.rect.width <= 1 || canvas.rect.height <= 1) return;
            bool hasA = !string.IsNullOrEmpty(status.Events.AValue);
            bool hasB = !string.IsNullOrEmpty(status.Events.BValue);
            string layout = status.Flags + ":" + status.Scale + ":" + status.Opacity + ":" + status.Anchor + ":" + status.X + ":" + status.Y + ":" + Screen.width + ":" + Screen.height + ":" + canvas.rect.width + ":" + canvas.rect.height + ":" + hasA + ":" + hasB;
            if (_layout != layout) { Layout(status, canvas.rect.width, canvas.rect.height, hasA, hasB); _layout = layout; }
            bool sample = Time.unscaledTime >= _nextSample;
            if (sample) _nextSample = Time.unscaledTime + .1f;
            for (int i = 0; i < Cells.Length; i++) {
                Cell cell = Cells[i];
                if (!cell.Root.activeSelf) continue;
                int role = i < 2 ? 1 : i < 4 ? 2 : 4;
                bool connected = (status.Connections & role) != 0;
                bool active = connected && (status.Activities & role) != 0;
                Color color = CellColor(i);
                Color inactive = new Color(.62f, .56f, .68f, .8f);
                cell.Number.text = Mathf.RoundToInt(active ? status.Strengths[i] : 0).ToString(CultureInfo.InvariantCulture);
                cell.Number.color = active ? Color.white : inactive;
                cell.State.text = !connected ? "离线" : active ? "同步" : "待机";
                cell.State.color = active ? color : inactive;
                if (sample) {
                    for (int j = 1; j < Samples; j++) cell.History[j - 1] = cell.History[j];
                    cell.History[Samples - 1] = active ? status.Pulses[i] : 0;
                }
                if (cell.Graph.gameObject.activeSelf && sample) Draw(cell, active ? color : inactive);
                float ratio = active && status.Caps[i] > 0 ? status.Strengths[i] / status.Caps[i] : 0;
                for (int bar = 0; bar < 5; bar++)
                    cell.Bars[bar].color = ratio > bar / 5f ? color : new Color(color.r, color.g, color.b, .13f);
            }
            DrawEvents(status.Events, hasA, hasB, Environment.TickCount64);
        }

        private static void DrawEvents(EventHud e, bool hasA, bool hasB, long now)
        {
            bool show = e.Fresh(now) && (hasA || hasB);
            _eventBg.gameObject.SetActive(show);
            int seconds = show ? e.CenterSeconds(now) : 0;
            _center.gameObject.SetActive(seconds > 0);
            if (!show) return;

            float left = e.DurationMs > 0 ? e.Left(now) / (float)e.DurationMs : 0;
            bool low = e.Cause == "can-stop" && left > 0;
            if (hasA) UpdateCell(_a, e.ATitle, e.AValue, e.AMeta, low || e.Urgent ? Alert : Pink,
                                 low ? left : e.ProgressA);
            if (hasB) UpdateCell(_b, e.BTitle, e.BValue, e.BMeta, seconds > 0 ? Alert : Lilac,
                                 seconds > 0 ? left : e.ProgressB);
            if (seconds == 0) return;
            _cause.text = e.Cause == "home" ? "回家 RP 未达标" : "失败惩罚";
            if (seconds != _lastSecond) {
                _seconds.text = seconds.ToString(CultureInfo.InvariantCulture);
                float unitX = seconds < 10 ? .60f : seconds < 100 ? .68f : .76f;
                Box(_unit.rectTransform, unitX, .245f, unitX + .1f, .49f);
                _lastSecond = seconds;
            }
            _seconds.color = seconds <= 3 ? new Color(1f, .79f, .83f, 1f) : Color.white;
            _timeFill.rectTransform.anchorMax = new Vector2(left, 1);
        }

        private static void UpdateCell(EventCell cell, string title, string value, string meta,
                                       Color accent, float progress)
        {
            cell.Title.text = title;
            cell.Value.text = value;
            cell.Meta.text = meta;
            cell.Rule.color = cell.Title.color = cell.Fill.color = accent;
            cell.Fill.rectTransform.anchorMax = new Vector2(progress, 1);
        }

        private static void SizeText(Text label, float size)
        {
            int px = Mathf.Max(9, Mathf.RoundToInt(size));
            label.fontSize = px;
            label.resizeTextMinSize = Mathf.Max(7, Mathf.RoundToInt(px * .65f));
            label.resizeTextMaxSize = px;
            label.resizeTextForBestFit = true;
        }

        private static void PlaceEventCell(EventCell cell, bool enabled, float x0, float x1, float scale)
        {
            cell.Root.gameObject.SetActive(enabled);
            if (!enabled) return;
            Set(cell.Root.rectTransform, new Vector2(x0, 0), new Vector2(x1, 1),
                new Vector2(.5f, .5f), Vector2.zero, new Vector2(-10 * scale, -10 * scale));
            SizeText(cell.Title, 13 * scale);
            SizeText(cell.Value, 16 * scale);
            SizeText(cell.Meta, 12 * scale);
        }
        private static bool Has(HudStatus status, int flag) { return (status.Flags & flag) != 0; }

        private static void Layout(HudStatus status, float viewWidth, float viewHeight, bool hasA, bool hasB)
        {
            int count = 0;
            for (int i = 0; i < Cells.Length; i++) {
                bool shown = i >= 4 ? Has(status, 128) : Has(status, i < 2 ? 1 : 2) && Has(status, i % 2 == 0 ? 4 : 8);
                Cells[i].Root.SetActive(shown);
                if (shown) count++;
            }
            float scale = status.Scale / 100f;
            float width = Mathf.Min(Mathf.Max(80, viewWidth - 24), Mathf.Max(1, count) * 174f * scale);
            float height = Mathf.Min(Mathf.Max(30, viewHeight - 24), 72f * scale);
            if (status.Anchor == 0) width = Mathf.Min(width, Mathf.Max(80, viewWidth * .59f - 24));
            float left = Mathf.Min(viewWidth * .21f, viewWidth * .59f - width - 12);
            float top = viewHeight - 24 - height;
            if (status.Anchor == 7) {
                left = (viewWidth - width) * status.X / 100f;
                top = (viewHeight - height) * status.Y / 100f;
            } else if (status.Anchor > 0) {
                int horizontal = (status.Anchor - 1) % 3;
                left = horizontal == 0 ? 12 : horizontal == 1 ? (viewWidth - width) / 2 : viewWidth - width - 12;
                top = status.Anchor <= 3 ? 24 : viewHeight - height - 24;
            }
            left = Mathf.Clamp(left, 0, Mathf.Max(0, viewWidth - width));
            top = Mathf.Clamp(top, 0, Mathf.Max(0, viewHeight - height));
            Set(_background.rectTransform, new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1), new Vector2(left, -top), new Vector2(width, height));
            _background.color = new Color(.08f, .025f, .08f, status.Opacity / 100f);
            _eventBg.color = _background.color;
            // One narrow channel can still have two rules. Keep a readable minimum
            // and align the event strip to the same screen edge as the waveforms.
            float stripWidth = Mathf.Min(viewWidth - 24, Mathf.Max(width, (hasA && hasB ? 396 : 198) * scale));
            float x = left;
            if (status.Anchor == 3 || status.Anchor == 6) x += width - stripWidth;
            if (status.Anchor == 2 || status.Anchor == 5) x += (width - stripWidth) / 2;
            x = Mathf.Clamp(x, 0, Mathf.Max(0, viewWidth - stripWidth));
            float stripHeight = 62 * scale, gap = 5 * scale;
            float y = top + height + gap;
            if (y + stripHeight > viewHeight) y = top - gap - stripHeight;
            y = Mathf.Clamp(y, 0, Mathf.Max(0, viewHeight - stripHeight));
            Set(_eventBg.rectTransform, new Vector2(0, 1), new Vector2(0, 1), new Vector2(0, 1),
                new Vector2(x, -y), new Vector2(stripWidth, stripHeight));
            PlaceEventCell(_a, hasA, 0, hasB ? .5f : 1f, scale);
            PlaceEventCell(_b, hasB, hasA ? .5f : 0f, 1, scale);

            // Anchor to the screen canvas, never to the draggable HUD panel.
            float centerScale = Mathf.Clamp(scale, .85f, 1.25f);
            Vector2 middle = new Vector2(.5f, .5f);
            Set(_center.rectTransform, middle, middle, middle, Vector2.zero,
                new Vector2(258 * centerScale, 146 * centerScale));
            _cause.fontSize = Mathf.RoundToInt(16 * centerScale);
            _seconds.fontSize = Mathf.RoundToInt(68 * centerScale);
            _unit.fontSize = Mathf.RoundToInt(15 * centerScale);
            int index = 0;
            for (int i = 0; i < Cells.Length; i++) {
                Cell cell = Cells[i];
                if (!cell.Root.activeSelf) continue;
                Set(cell.Root.GetComponent<RectTransform>(), new Vector2(index / (float)count, 0), new Vector2((index + 1) / (float)count, 1), new Vector2(.5f, .5f), Vector2.zero, new Vector2(-10, -8));
                cell.Title.fontSize = Mathf.Max(8, Mathf.RoundToInt(Mathf.Min(12 * scale, width / Mathf.Max(1, count) * .075f)));
                cell.Number.fontSize = Mathf.Max(10, Mathf.RoundToInt(16 * scale));
                cell.State.fontSize = Mathf.Max(7, Mathf.RoundToInt(8 * scale));
                cell.Number.gameObject.SetActive(Has(status, 16));
                cell.State.gameObject.SetActive(Has(status, 32));
                bool graph = i < 2 && Has(status, 64);
                cell.Graph.gameObject.SetActive(graph);
                foreach (Image bar in cell.Bars) bar.gameObject.SetActive(!graph);
                index++;
            }
        }

        private static void EnsureCreated()
        {
            if (_root != null) return;
            try {
                _root = new GameObject("ManakaCustomHud");
                UnityEngine.Object.DontDestroyOnLoad(_root);
                Canvas canvas = _root.AddComponent<Canvas>();
                canvas.renderMode = RenderMode.ScreenSpaceOverlay;
                canvas.sortingOrder = 32000;
                CanvasScaler scaler = _root.AddComponent<CanvasScaler>();
                scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
                scaler.referenceResolution = new Vector2(1920, 1080);
                scaler.matchWidthOrHeight = .5f;
                _background = Image("Panel", _root.transform, Color.clear);
                _panel = _background.gameObject;
                Edge(_panel.transform, true, new Color(1, .25f, .6f, .6f));
                Edge(_panel.transform, false, new Color(.85f, .7f, .9f, .24f));
                Font font = CreateHudFont();
                for (int i = 0; i < Cells.Length; i++) {
                    Cell cell = new Cell(); Cells[i] = cell;
                    Color color = CellColor(i);
                    cell.Root = Image("Cell" + i, _panel.transform, Color.clear).gameObject;
                    Transform parent = cell.Root.transform;
                    Image rule = Image("ChannelRule", parent, color);
                    Set(rule.rectTransform, Vector2.zero, new Vector2(0, 1), new Vector2(0, .5f), Vector2.zero, new Vector2(2, 0));
                    cell.Title = Text("Title", parent, (i >= 4 ? (i == 4 ? "BELT / MOVE" : "BELT / VIBE") : (i % 2 == 0 ? "A" : "B") + (i < 2 ? " / PULSE" : " / OVC")), font, 12, color);
                    Set(cell.Title.rectTransform, new Vector2(.05f, .68f), new Vector2(.76f, 1), new Vector2(0, .5f), Vector2.zero, Vector2.zero);
                    cell.Number = Text("Strength", parent, "0", font, 16, Color.white);
                    cell.Number.alignment = TextAnchor.MiddleRight;
                    Set(cell.Number.rectTransform, new Vector2(.76f, .66f), new Vector2(.96f, 1), new Vector2(1, .5f), Vector2.zero, Vector2.zero);
                    cell.State = Text("State", parent, "待机", font, 8, color);
                    Set(cell.State.rectTransform, new Vector2(.05f, 0), new Vector2(.45f, .22f), new Vector2(0, .5f), Vector2.zero, Vector2.zero);
                    cell.Graph = Image("Graph", parent, Color.clear).rectTransform;
                    Set(cell.Graph, new Vector2(.05f, .24f), new Vector2(.95f, .65f), new Vector2(.5f, .5f), Vector2.zero, Vector2.zero);
                    cell.Lines = new Image[i < 2 ? Samples - 1 : 0];
                    for (int j = 0; j < cell.Lines.Length; j++) {
                        cell.Lines[j] = Image("Segment" + j, cell.Graph, color);
                        Set(cell.Lines[j].rectTransform, new Vector2(.5f, .5f), new Vector2(.5f, .5f), new Vector2(0, .5f), Vector2.zero, Vector2.zero);
                    }
                    cell.Bars = new Image[5];
                    for (int j = 0; j < 5; j++) {
                        cell.Bars[j] = Image("Bar" + j, parent, color);
                        Set(cell.Bars[j].rectTransform, new Vector2(.53f + j * .08f, .1f), new Vector2(.58f + j * .08f, .25f + j * .07f), new Vector2(.5f, 0), Vector2.zero, Vector2.zero);
                    }
                }
                _eventBg = Image("EventStrip", _root.transform, Color.clear);
                Edge(_eventBg.transform, true, new Color(1, .25f, .6f, .6f));
                Edge(_eventBg.transform, false, new Color(.85f, .7f, .9f, .24f));
                _a = MakeEventCell("Rate", font, Pink);
                _b = MakeEventCell("Failure", font, Lilac);
                CreateCountdown(font);
                _layout = "";
                _panel.SetActive(false);
                _eventBg.gameObject.SetActive(false);
                _center.gameObject.SetActive(false);
            } catch (Exception error) { Plugin.PluginLog.LogError("Custom HUD: " + error.Message); Destroy(); }
        }

        private static void Edge(Transform parent, bool top, Color color)
        {
            float y = top ? 1 : 0;
            Image rule = Image(top ? "TopRule" : "BottomRule", parent, color);
            Set(rule.rectTransform, new Vector2(0, y), new Vector2(1, y),
                new Vector2(.5f, y), Vector2.zero, new Vector2(0, 1));
        }

        private static void Box(RectTransform rect, float left, float bottom, float right, float top)
        {
            Set(rect, new Vector2(left, bottom), new Vector2(right, top),
                new Vector2(.5f, .5f), Vector2.zero, Vector2.zero);
        }

        private static Image Meter(Transform parent, float left, float right, float y, float thickness, Color color)
        {
            var rail = Image("Rail", parent, new Color(color.r, color.g, color.b, .19f));
            Box(rail.rectTransform, left, y, right, y + thickness);
            var fill = Image("Fill", rail.transform, color);
            Box(fill.rectTransform, 0, 0, 0, 1);
            return fill;
        }

        private static EventCell MakeEventCell(string name, Font font, Color accent)
        {
            var cell = new EventCell();
            cell.Root = Image(name, _eventBg.transform, Color.clear);
            Transform parent = cell.Root.transform;
            cell.Rule = Image("ChannelRule", parent, accent);
            Set(cell.Rule.rectTransform, Vector2.zero, new Vector2(0, 1), new Vector2(0, .5f),
                Vector2.zero, new Vector2(2, 0));
            cell.Title = Text("Title", parent, "", font, 13, accent);
            cell.Value = Text("Value", parent, "", font, 16, Color.white);
            cell.Value.alignment = TextAnchor.MiddleRight;
            cell.Meta = Text("Details", parent, "", font, 12, new Color(.94f, .88f, .98f, .97f));
            cell.Meta.fontStyle = FontStyle.Normal;
            Box(cell.Title.rectTransform, .045f, .54f, .54f, 1);
            Box(cell.Value.rectTransform, .54f, .54f, .96f, 1);
            Box(cell.Meta.rectTransform, .045f, .13f, .96f, .54f);
            cell.Fill = Meter(parent, .045f, .96f, .035f, .052f, accent);
            return cell;
        }

        private static void CreateCountdown(Font font)
        {
            _center = Image("FailureCountdown", _root.transform, new Color(.075f, .027f, .092f, .91f));
            Transform parent = _center.transform;
            Edge(parent, true, Alert);
            Edge(parent, false, new Color(1, .27f, .65f, .45f));
            _cause = Text("Cause", parent, "", font, 16, new Color(1f, .58f, .68f, 1));
            _cause.alignment = TextAnchor.MiddleCenter;
            Box(_cause.rectTransform, .21f, .735f, .79f, .965f);
            _seconds = Text("Seconds", parent, "", font, 68, Color.white);
            _seconds.alignment = TextAnchor.MiddleCenter;
            _seconds.verticalOverflow = VerticalWrapMode.Overflow;
            Box(_seconds.rectTransform, .17f, .15f, .83f, .85f);
            _unit = Text("Unit", parent, "秒", font, 15, Lilac);
            _unit.alignment = TextAnchor.MiddleCenter;
            _timeFill = Meter(parent, .08f, .92f, .093f, .032f, Alert);
            // Static waveform accents. Only the timer and its meter change.
            float[] heights = { .025f, .065f, .14f, .09f, .04f, .02f };
            for (int i = 0; i < heights.Length; ++i) {
                float x = .085f + i * .021f, h = heights[i] * .5f;
                Box(Image("PulseL", parent, Pink).rectTransform, x, .85f-h, x+.01f, .85f+h);
                Box(Image("PulseR", parent, Pink).rectTransform, .99f-x, .85f-h, 1-x, .85f+h);
            }
        }

        private static Font CreateHudFont()
        {
            try
            {
                Font dynamic = Font.CreateDynamicFontFromOSFont(
                    new[] { "Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Arial" }, 32);
                if (dynamic != null) return dynamic;
            }
            catch (Exception error)
            {
                Plugin.PluginLog.LogWarning("Chinese HUD font unavailable: " + error.Message);
            }
            return Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
        }

        private static Image Image(string name, Transform parent, Color color) {
            GameObject go = new GameObject(name); go.transform.SetParent(parent, false);
            Image image = go.AddComponent<Image>(); image.color = color; image.raycastTarget = false; return image;
        }
        private static Text Text(string name, Transform parent, string value, Font font, int size, Color color) {
            GameObject go = new GameObject(name); go.transform.SetParent(parent, false);
            Text text = go.AddComponent<Text>(); text.text = value; text.font = font; text.fontSize = size;
            text.fontStyle = FontStyle.Bold; text.color = color; text.alignment = TextAnchor.MiddleLeft; text.raycastTarget = false; return text;
        }
        private static void Set(RectTransform rect, Vector2 min, Vector2 max, Vector2 pivot, Vector2 position, Vector2 size) {
            rect.anchorMin = min; rect.anchorMax = max; rect.pivot = pivot; rect.anchoredPosition = position; rect.sizeDelta = size;
        }
        private static void Draw(Cell cell, Color color) {
            float width = Mathf.Max(1, cell.Graph.rect.width), height = Mathf.Max(1, cell.Graph.rect.height);
            for (int i = 0; i < cell.Lines.Length; i++) {
                float x = i * width / (Samples - 1f), y = cell.History[i] * (height - 2);
                float dx = width / (Samples - 1f), dy = (cell.History[i + 1] - cell.History[i]) * (height - 2);
                Image image = cell.Lines[i]; image.color = color;
                image.rectTransform.anchoredPosition = new Vector2(x - width / 2, y - height / 2 + 1);
                image.rectTransform.sizeDelta = new Vector2(Mathf.Sqrt(dx * dx + dy * dy), 1.6f);
                image.rectTransform.localEulerAngles = new Vector3(0, 0, Mathf.Atan2(dy, dx) * Mathf.Rad2Deg);
            }
        }
        internal static void Destroy() {
            if (_root != null) UnityEngine.Object.Destroy(_root);
            _root = _panel = null; _eventBg = null;
            _a = _b = null;
            _center = _timeFill = null;
            _cause = _seconds = _unit = null;
            _lastSecond = 0;
            _layout = ""; _wasVisible = false;
        }
    }
}
