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
            if (args.Length < 1 || args.Length > 2 || args.Length == 2 && args[1] != "benchmark" && args[1] != "interrogation") return 2;
            var folder = Path.GetFullPath(args[0]);
            var benchmark = args.Length == 2 && args[1] == "benchmark";
            var interrogation = args.Length == 2 && args[1] == "interrogation";
            var doc = Autodesk.Navisworks.Api.Application.ActiveDocument;
            if (!EqualsPath(doc.FileName, Path.Combine(folder, "visibility-a.stl"))) return 2;
            var pid = Process.GetCurrentProcess().Id;
            var bridgeMarker = Path.Combine(folder, "visibility-bridge.txt");
            try
            {
                Environment.SetEnvironmentVariable(PathPolicy.RootsEnvVar, folder);
                VerifyMeasurementVariants();
                if (benchmark)
                {
                    doc.AppendFile(Path.Combine(folder, "Autodesk_Hospital_Architectural.nwc"));
                    doc.AppendFile(Path.Combine(folder, "Autodesk_Hospital_Structural.nwc"));
                    WriteSearchReferences(doc, folder);
                }
                else
                {
                    doc.AppendFile(Path.Combine(folder, "visibility-b.stl"));
                    doc.AppendFile(Path.Combine(folder, "visibility-c.stl"));
                    var roots = doc.Models.RootItems.ToArray();
                    var meshes = roots.Select(root => root.Descendants.First(item => item.HasGeometry)).ToArray();
                    AddProperties(meshes[0], "Mechanical", "Chilled water", "200 mm", 3);
                    AddProperties(meshes[1], "Structural", "", "100 mm", 2);
                    AddProperties(meshes[2], "Mechanical", "Supply air", "7.874015748031496 in", 3);
                    if (interrogation)
                    {
                        VerifyInterrogationVariants();
                        var revision = new ModelRevision();
                        var beforeTransform = revision.Current(doc);
                        doc.Models.OverridePermanentTransform(new[] { meshes[2] },
                            Transform3D.CreateTranslation(new Vector3D(100, 0, 0)), false);
                        var afterTransform = revision.Current(doc);
                        AddFixtureProperties(roots[0], "Fixture Ancestor", "FixtureAncestor",
                            ("FixtureAssembly", "Fixture Assembly", "Assembly A"));
                        var afterProperty = revision.Current(doc);
                        File.WriteAllLines(Path.Combine(folder, "interrogation-revision-events.txt"), new[]
                        {
                            "item_transform_observed=" + (beforeTransform != afterTransform),
                            "custom_property_observed=" + (afterTransform != afterProperty)
                        });
                        using (var links = new HyperlinkCollection())
                        {
                            links.Add(new Hyperlink("Equipment sheet", "https://example.invalid/equipment.pdf"));
                            doc.Hyperlinks.SetHyperlinks(meshes[0], links);
                        }
                    }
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
                }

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

        private static void VerifyMeasurementVariants()
        {
            var numbers = new[]
            {
                (VariantData.FromDoubleLength(200), "mm", 1, .2),
                (VariantData.FromDoubleLength(8), "in", 1, .2032),
                (VariantData.FromDoubleArea(1), "ft2", 2, .09290304),
                (VariantData.FromDoubleVolume(1), "ft3", 3, .028316846592),
                (VariantData.FromDoubleAngle(180), "deg", 4, Math.PI)
            };
            foreach (var (native, unit, dimension, expected) in numbers)
            {
                using (native)
                {
                    var value = ModelProperties.Decode(native);
                    if (ModelPredicate.MeasurementValue(value, dimension).HasValue)
                        throw new InvalidOperationException("A native magnitude was compared before its unit was bound.");
                    value.Unit = unit;
                    var actual = ModelPredicate.MeasurementValue(value, dimension);
                    if (!actual.HasValue || Math.Abs(actual.Value - expected) > 1e-12)
                        throw new InvalidOperationException("Native measurement decoding changed the known fixture dimension.");
                }
            }
        }

        private static void VerifyInterrogationVariants()
        {
            var variants = new[]
            {
                (VariantData.FromNone(), "null_value", (object)null),
                (VariantData.FromDisplayString(""), "empty", ""),
                (VariantData.FromInt32(0), "available", 0),
                (VariantData.FromNat32(4294967295U), "available", 4294967295L),
                (VariantData.FromNat64(ulong.MaxValue), "available", "18446744073709551615"),
                (VariantData.FromInt64(long.MinValue), "available", "-9223372036854775808"),
                (VariantData.FromBoolean(false), "available", false),
                (VariantData.FromPoint3D(1, 2, 3), "available", new[] { 1.0, 2.0, 3.0 })
            };
            foreach (var (data, status, value) in variants)
            {
                using (data)
                {
                    var result = new InterrogationProperties.Observation();
                    InterrogationProperties.Decode(result, data);
                    if (result.Status != status || Json.Write(result.Raw) != Json.Write(value))
                        throw new InvalidOperationException("A native inspection variant lost its type or value.");
                }
            }
        }

        private static void WriteSearchReferences(Document doc, string folder)
        {
            NavisContext.ResetCaches();
            var root = doc.Models[1].RootItem;
            var candidates = root.Descendants.Where(item => item.HasGeometry).Take(4096).ToArray();
            foreach (var item in candidates)
            {
                var instances = item.Instances.Where(item.IsSameInstance).Take(257).ToArray();
                if (instances.Length < 2 || instances.Length > 256) continue;
                var paths = instances.Select(occurrence => NavisContext.PathId(doc, occurrence)).Distinct().ToArray();
                if (paths.Length < 2 || paths.Any(string.IsNullOrEmpty)) continue;
                File.WriteAllLines(Path.Combine(folder, "search-instance-paths.txt"),
                    new[] { NavisContext.PathId(doc, item) }.Concat(paths));
                break;
            }
            var nativeId = root.Descendants.Take(4096).Select(item => (Item: item, Identity: ModelProperties.SourceIdentity(item)))
                .FirstOrDefault(candidate => candidate.Identity != null && (string)candidate.Identity["kind"] == "revit_element_id");
            if (nativeId.Item != null)
                File.WriteAllLines(Path.Combine(folder, "search-revit-reference.txt"), new[]
                {
                    Convert.ToString(nativeId.Identity["value"], System.Globalization.CultureInfo.InvariantCulture),
                    NavisContext.PathId(doc, nativeId.Item)
                });
        }

        private static void AddProperties(ModelItem item, string discipline, string system, string diameter, int level)
        {
            var values = new System.Collections.Generic.List<(string, string, object)>
            {
                ("FixtureTrade", "Fixture Trade", discipline), ("FixtureDiameter", "Fixture Diameter", diameter),
                ("FixtureLevel", "Fixture Level", level)
            };
            if (system.Length != 0) values.Add(("FixtureService", "Fixture Service", system));
            AddFixtureProperties(item, "Fixture Data", "FixtureData", values.ToArray());
        }

        private static void AddFixtureProperties(ModelItem item, string category, string key,
            params (string Name, string Label, object Value)[] fields)
        {
            var state = ComApiBridge.State;
            using (var items = new ModelItemCollection())
            {
                items.Add(item);
                var path = ComApiBridge.ToInwOpSelection(items).Paths().Cast<InwOaPath>().Single();
                var node = (InwGUIPropertyNode2)state.GetGUIPropertyNode(path, true);
                var values = (InwOaPropertyVec)state.ObjectFactory(nwEObjectType.eObjectType_nwOaPropertyVec, null, null);
                foreach (var (name, label, value) in fields)
                {
                    var property = (InwOaProperty)state.ObjectFactory(nwEObjectType.eObjectType_nwOaProperty, null, null);
                    property.name = name;
                    property.UserName = label;
                    property.value = value;
                    values.Properties().Add(property);
                }
                node.SetUserDefined(0, category, key, values);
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
