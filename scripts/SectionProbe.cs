// Build this diagnostic separately from NavisCoord. Its only output is a
// native clipping trace for the explicitly named disposable 3D fixture.
using System;
using System.IO;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Plugins;
using Timer = System.Windows.Forms.Timer;

[Plugin("SectionProbe", "NCSP")]
public sealed class SectionProbe : AddInPlugin
{
    private static Timer _timer;

    public override int Execute(params string[] parameters)
    {
        if (parameters.Length != 2) return 1;
        var fixture = Path.GetFullPath(parameters[0]);
        var trace = Path.GetFullPath(parameters[1]);
        var directory = Path.GetDirectoryName(fixture);
        if (!string.Equals(directory, Path.GetDirectoryName(trace), StringComparison.OrdinalIgnoreCase) ||
            !string.Equals(Path.GetExtension(trace), ".jsonl", StringComparison.OrdinalIgnoreCase) ||
            File.Exists(trace))
            return 1;
        using (File.Open(trace, FileMode.CreateNew, FileAccess.Write, FileShare.Read)) { }
        if (_timer != null)
        {
            _timer.Stop();
            _timer.Dispose();
        }
        _timer = new Timer { Interval = 350 };
        string previous = null;
        _timer.Tick += (_, __) =>
        {
            var doc = Application.ActiveDocument;
            if (doc == null || doc.IsClear || doc.ActiveSheetType != SheetType.Sheet3D ||
                !string.Equals(doc.FileName, fixture, StringComparison.OrdinalIgnoreCase))
                return;
            try
            {
                var view = doc.ActiveView;
                var native = view == null ? null : view.GetClippingPlanes();
                if (native == null || previous == native) return;
                File.AppendAllText(trace, native + Environment.NewLine);
                previous = native;
            }
            catch (IOException) { _timer.Stop(); }
            catch (InvalidOperationException) { }
        };
        _timer.Start();
        return 0;
    }
}
