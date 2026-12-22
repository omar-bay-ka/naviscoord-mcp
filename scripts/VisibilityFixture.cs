// Built only into the disposable acceptance add-in using VisibilityFixture.targets.
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using Autodesk.Navisworks.Api;
using Autodesk.Navisworks.Api.Clash;
using Autodesk.Navisworks.Api.ComApi;
using Autodesk.Navisworks.Api.Interop.ComApi;
using Autodesk.Navisworks.Api.Plugins;

namespace NavisCoord
{
    [Plugin("VisibilityFixture", "NCVP")]
    public sealed class VisibilityFixture : AddInPlugin
    {
        private static readonly Color FixtureColor = Color.FromByteRGB(73, 141, 205);
        private const double FixtureTransparency = 0.37;
        private static UiDispatcher _dispatcher;
        private static HttpBridge _bridge;
        private static System.Windows.Forms.Timer _timer;

        public override int Execute(params string[] args)
        {
            if (args.Length != 1) return 2;
            var folder = Path.GetFullPath(args[0]);
            var doc = Autodesk.Navisworks.Api.Application.ActiveDocument;
            if (!EqualsPath(doc.FileName, Path.Combine(folder, "visibility-a.stl"))) return 2;
            var pid = Process.GetCurrentProcess().Id;
            var bridgeMarker = Path.Combine(folder, "visibility-bridge.txt");
            try
            {
                Environment.SetEnvironmentVariable(PathPolicy.RootsEnvVar, folder);
                doc.AppendFile(Path.Combine(folder, "visibility-b.stl"));
                doc.AppendFile(Path.Combine(folder, "visibility-c.stl"));
                var roots = doc.Models.RootItems.ToArray();
                var meshes = roots.Select(root => root.Descendants.First(item => item.HasGeometry)).ToArray();
                AddProperties(meshes[0], "Mechanical", "Chilled water");
                AddProperties(meshes[1], "Structural", "");
                AddProperties(meshes[2], "Mechanical", "Supply air");
                AddClashes(doc, meshes);
                doc.Models.SetRequired(new[] { meshes[0] }, true);
                doc.Models.SetHidden(new[] { roots[1], meshes[1] }, true);
                doc.Models.OverridePermanentColor(new[] { meshes[2] }, FixtureColor);
                doc.Models.OverridePermanentTransparency(new[] { meshes[2] }, FixtureTransparency);
                using (var selection = new ModelItemCollection())
                {
                    selection.Add(roots[0]);
                    doc.CurrentSelection.CopyFrom(selection);
                    doc.SelectionSets.AddCopy(new SelectionSet(selection) { DisplayName = "Explicit A" });
                }
                using (var search = new Search())
                {
                    search.Selection.CopyFrom(new[] { roots[2] });
                    search.SearchConditions.Add(SearchCondition.HasPropertyByDisplayName("Item", "Name"));
                    doc.SelectionSets.AddCopy(new SelectionSet(search) { DisplayName = "Dynamic C" });
                }
                doc.SavedViewpoints.AddCopy(new FolderItem { DisplayName = "Visibility Fixture Folder" });

                _dispatcher = new UiDispatcher();
                _bridge = new HttpBridge(_dispatcher, new Router(), 8881);
                _bridge.Start();
                var stop = Path.Combine(folder, "visibility-stop-" + pid);
                var request = Path.Combine(folder, "verify-request.txt");
                var verified = Path.Combine(folder, "verify-result.txt");
                _timer = new System.Windows.Forms.Timer { Interval = 200 };
                _timer.Tick += (_, __) =>
                {
                    if (File.Exists(stop))
                    {
                        _timer.Stop();
                        _bridge.Dispose();
                        Autodesk.Navisworks.Api.Application.ActiveDocument.Clear();
                        System.Windows.Forms.Application.Exit();
                        return;
                    }
                    if (File.Exists(request) && !File.Exists(verified))
                    {
                        string result;
                        try { VerifyDisk(folder, Guid.Parse(File.ReadAllText(request))); result = "verified"; }
                        catch (Exception error) { result = error.ToString(); }
                        File.WriteAllText(verified, result);
                    }
                };
                _timer.Start();
                File.WriteAllText(bridgeMarker, pid.ToString(System.Globalization.CultureInfo.InvariantCulture));
                return 0;
            }
            catch (Exception error)
            {
                File.WriteAllText(bridgeMarker, error.ToString());
                return 1;
            }
        }

        private static void AddProperties(ModelItem item, string discipline, string system)
        {
            var state = ComApiBridge.State;
            using (var items = new ModelItemCollection())
            {
                items.Add(item);
                var path = ComApiBridge.ToInwOpSelection(items).Paths().Cast<InwOaPath>().Single();
                var node = (InwGUIPropertyNode2)state.GetGUIPropertyNode(path, true);
                var values = (InwOaPropertyVec)state.ObjectFactory(nwEObjectType.eObjectType_nwOaPropertyVec, null, null);
                void Add(string name, string label, string value)
                {
                    var property = (InwOaProperty)state.ObjectFactory(nwEObjectType.eObjectType_nwOaProperty, null, null);
                    property.name = name;
                    property.UserName = label;
                    property.value = value;
                    values.Properties().Add(property);
                }
                Add("FixtureTrade", "Fixture Trade", discipline);
                if (system.Length != 0) Add("FixtureService", "Fixture Service", system);
                node.SetUserDefined(0, "Fixture Data", "FixtureData", values);
            }
        }

        private static void AddClashes(Document doc, ModelItem[] meshes)
        {
            var tests = doc.GetClash().TestsData;
            foreach (var name in new[] { "Visibility Clash Test", "Other Visibility Clash Test" })
            {
                var test = new ClashTest { DisplayName = name, TestType = ClashTestType.Clearance, Tolerance = .1 };
                test.SelectionA.Selection.CopyFrom(new[] { meshes[0] });
                test.SelectionB.Selection.CopyFrom(new[] { meshes[1] });
                tests.TestsAddCopy(test);
                ClashTest CurrentTest() => tests.Tests.OfType<ClashTest>().Single(item => item.DisplayName == name);
                tests.TestsRunTest(CurrentTest());
                var result = CurrentTest().Children.OfType<ClashResult>().FirstOrDefault();
                if (result == null) throw new InvalidOperationException("The STL fixture did not produce a clearance clash.");
                var resultId = result.Guid;
                tests.TestsEditDisplayName(result, "Clash 124");
                if (name != "Visibility Clash Test") continue;
                tests.TestsAddCopy(CurrentTest(), new ClashResultGroup { DisplayName = "Visibility Clash Group" });
                test = CurrentTest();
                var group = test.Children.OfType<ClashResultGroup>().Single();
                tests.TestsMove(test, test.Children.IndexOf(tests.ResolveGuid(resultId)), group, group.Children.Count);
            }
        }

        private static void VerifyDisk(string folder, Guid guid)
        {
            var doc = Autodesk.Navisworks.Api.Application.ActiveDocument;
            var colored = doc.Models[2].RootItem.Descendants.First(item => item.HasGeometry).Geometry;
            var actual = colored.PermanentColor;
            if (Math.Abs(actual.R - FixtureColor.R) > 1e-6 || Math.Abs(actual.G - FixtureColor.G) > 1e-6 ||
                Math.Abs(actual.B - FixtureColor.B) > 1e-6 ||
                Math.Abs(colored.PermanentTransparency - FixtureTransparency) > 0.01)
                throw new InvalidOperationException("The visibility tools changed the working appearance overrides.");
            doc.OpenFile(Path.Combine(folder, "visibility-persisted.nwf"));
            var view = doc.SavedViewpoints.ResolveGuid(guid) as SavedViewpoint;
            if (view == null) throw new InvalidOperationException("Saved viewpoint was missing after reopening the NWF.");
            var model = new VisibilityModel(doc);
            doc.Models.ResetAllHidden();
            doc.Models.ResetAllRequired();
            doc.ActiveView.SetClippingPlanes("{\"Type\":\"ClipPlaneSet\",\"Version\":1,\"Planes\":[],\"Linked\":false,\"Enabled\":false}");
            doc.SavedViewpoints.CurrentSavedViewpoint = view;
            var roots = model.Roots;
            var expectedHidden = new bool[model.Items.Count];
            expectedHidden[roots[1]] = true;
            var meshB = model.Index(model.Items[roots[1]].Descendants.First(i => i.HasGeometry));
            expectedHidden[meshB] = true;
            var expectedRequired = new bool[model.Items.Count];
            var meshA = model.Index(model.Items[roots[0]].Descendants.First(i => i.HasGeometry));
            expectedRequired[meshA] = true;
            if (!model.Hidden().SequenceEqual(expectedHidden) || !model.Required().SequenceEqual(expectedRequired))
                throw new InvalidOperationException("Reopening the NWF did not restore the fixture's exact flags.");
            var codec = new SectionClipCodec(NavisContext.MetreScale(doc), _ => SectionRotation.Identity, _ => default);
            var clip = codec.Decode(doc.ActiveView.GetClippingPlanes());
            if (!clip.Enabled || clip.Box == null || (clip.Box.Center - new SectionVector(2.5, 3.5, 0)).MaxAbs > 1e-6 ||
                (clip.Box.Dimensions - new SectionVector(4, 4, 2)).MaxAbs > 1e-6)
                throw new InvalidOperationException("The saved clipping box did not reopen.");
        }

        private static bool EqualsPath(string a, string b) =>
            string.Equals(Path.GetFullPath(a), Path.GetFullPath(b), StringComparison.OrdinalIgnoreCase);
    }
}
