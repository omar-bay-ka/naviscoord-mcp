using System;
using System.Collections.Generic;
using System.Linq;

namespace NavisCoord.Tests
{
    internal static class InterrogationTests
    {
        internal static void Run(Action<string> section, Action<object, object, string> equal, Action<bool, string> check)
        {
            section("model interrogation");
            var values = new[] { Cell("available", 0d, "m"), Cell("missing"), Cell("null_value"),
                Cell("empty"), Cell("access_error"), Cell("invalid_value") };
            var coverage = InterrogationAnalysis.Coverage(values);
            equal(6, coverage["inspected_count"], "coverage includes every inspected object");
            equal(4, coverage["present_count"], "presence includes empty, null and invalid definitions");
            equal(1, coverage["available_count"], "zero is an available value");
            equal(1, coverage["unverifiable_count"], "property access failure stays unknown");
            equal(1, coverage["missing_count"], "missing does not include null or zero");

            var options = Options(("metrics", new List<object> { "min", "sum", "average", "frequency" }),
                ("additive_columns", new List<object> { "length" }), ("average_columns", new List<object> { "length" }),
                ("references_per_group", 1), ("top_values", 2));
            var paths = new[] { "0/1", "0/2", "0/3", "1/3" };
            var rows = new[] { new[] { Cell("available", 1d, "m") }, new[] { Cell("available", 0d, "m") },
                new[] { Cell("available", 1d, "m") }, new[] { Cell("missing") } };
            var stats = InterrogationAnalysis.Statistics(paths, new[] { "length" }, rows, options, () => { }).ToArray();
            var numeric = (Dictionary<string, object>)stats[0]["numeric"];
            equal(0d, numeric["min"], "numeric min includes zero");
            equal(2d, numeric["sum"], "sum covers all compatible values");
            equal(2d / 3, numeric["average"], "missing values are absent from the average");
            equal(3, stats[0]["distinct_count"], "frequency counts distinguish missing and zero");
            equal(2, stats[1]["count"], "frequency uses the full scope");
            check(((string[])stats[1]["path_ids"]).SequenceEqual(new[] { "0/1" }), "group references are bounded");
            rows[2][0] = Cell("available", 1d, "m2");
            stats = InterrogationAnalysis.Statistics(paths, new[] { "length" }, rows, options, () => { }).ToArray();
            numeric = (Dictionary<string, object>)stats[0]["numeric"];
            equal("incompatible_units", numeric["status"], "statistics refuse mixed dimensions");
            try
            {
                InterrogationAnalysis.Statistics(new[] { "0", "0/2", "0/3", "1/3" }, new[] { "length" }, rows, options, () => { }).ToArray();
                check(false, "sum refuses overlapping paths");
            }
            catch (SectionException error) { equal("overlapping_nodes", error.Code, "sum refuses overlapping paths"); }
            var comparison = InterrogationAnalysis.Compare("length", new[] { "0", "1" },
                new[] { Cell("available", 0d, "m"), Cell("available", 0.0005d, "m") },
                Options(("absolute_tolerance", new Dictionary<string, object> { ["value"] = 0.5d, ["unit"] = "mm" })),
                _ => (0.001d, "m"));
            equal("equal", comparison["status"], "comparison honors converted absolute tolerance");
            equal("incomparable", InterrogationAnalysis.Compare("length", new[] { "0", "1" },
                new[] { Cell("available", 0d, "m"), Cell("available", 0d, "m2") }, Options(), _ => null)["status"],
                "comparison refuses mixed units");
        }

        private static SectionArguments Options(params (string Key, object Value)[] entries) =>
            new SectionArguments(entries.ToDictionary(entry => entry.Key, entry => entry.Value));

        private static Dictionary<string, object> Cell(string status, double? value = null, string unit = null)
        {
            var result = new Dictionary<string, object> { ["status"] = status };
            if (value.HasValue)
            {
                result["normalized_value"] = value.Value;
                result["normalized_unit"] = unit;
            }
            return result;
        }
    }
}
