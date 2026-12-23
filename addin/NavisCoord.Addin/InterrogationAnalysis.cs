using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace NavisCoord
{
    // These reducers consume only captured wire values. They never call the Navisworks API.
    internal static class InterrogationAnalysis
    {
        internal static Dictionary<string, object> Coverage(IEnumerable<Dictionary<string, object>> observations, bool blank = false)
        {
            var cells = observations.ToArray();
            var counts = cells.GroupBy(cell => Status(cell, blank)).ToDictionary(group => group.Key, group => group.Count());
            int Count(string status) => counts.TryGetValue(status, out var count) ? count : 0;
            var unknownPresence = cells.Count(cell => Json.Str(cell, "status") == "access_error" && !cell.ContainsKey("property_name"));
            var present = cells.Length - Count("missing") - unknownPresence;
            return new Dictionary<string, object>
            {
                ["inspected_count"] = cells.Length, ["present_count"] = present,
                ["coverage"] = cells.Length == 0 ? (double?)null : (double)present / cells.Length,
                ["available_count"] = Count("available"), ["missing_count"] = Count("missing"),
                ["unknown_presence_count"] = unknownPresence,
                ["empty_count"] = Count("empty"), ["null_count"] = Count("null_value"),
                ["invalid_count"] = Count("invalid_value"),
                ["unverifiable_count"] = Count("access_error") + Count("unsupported_type") + Count("multiple_values"),
                ["counts_by_status"] = counts.ToDictionary(pair => pair.Key, pair => (object)pair.Value)
            };
        }

        private static string Status(Dictionary<string, object> cell, bool blank)
        {
            var status = Json.Str(cell, "status");
            return blank && status == "available" && cell.TryGetValue("raw_value", out var value) &&
                value is string text && string.IsNullOrWhiteSpace(text) ? "empty" : status;
        }

        internal static IEnumerable<Dictionary<string, object>> Statistics(string[] paths, string[] keys,
            Dictionary<string, object>[][] rows, SectionArguments options, Action check)
        {
            var metrics = options.Has("metrics") ? Strings(options, "metrics", 5) : new[] { "frequency" };
            if (metrics.Any(metric => !new[] { "frequency", "min", "max", "sum", "average" }.Contains(metric)))
                throw SectionArguments.Invalid("metrics", "supported statistical operations");
            var columns = options.Has("group_by") ? Strings(options, "group_by", 4) : Array.Empty<string>();
            var additive = options.Has("additive_columns") ? Strings(options, "additive_columns", 32) : Array.Empty<string>();
            var average = options.Has("average_columns") ? Strings(options, "average_columns", 32) : Array.Empty<string>();
            if (columns.Concat(additive).Concat(average).Any(column => !keys.Contains(column, StringComparer.Ordinal)))
                throw SectionArguments.Invalid("columns", "column keys used in the projection");
            var maxReferences = options.Int("references_per_group", 0, 20, 0);
            var top = options.Int("top_values", 1, 200, 20);
            var blank = options.Boolean("whitespace_is_empty", false);
            if (metrics.Contains("sum") && additive.Length != 0 && !options.Boolean("allow_overlapping_nodes", false))
            {
                var ordered = paths.OrderBy(path => path, StringComparer.Ordinal).ToArray();
                for (var i = 1; i < ordered.Length; i++)
                {
                    check();
                    if (ordered[i].StartsWith(ordered[i - 1] + "/", StringComparison.Ordinal))
                        throw new SectionException("overlapping_nodes", "Sum requires nonoverlapping objects or explicit acknowledgement.");
                }
            }

            for (var index = 0; index < keys.Length; index++)
            {
                check();
                var cells = rows.Select(row => row[index]).ToArray();
                var summary = Coverage(cells, blank);
                summary["column"] = keys[index];
                summary["kind"] = "summary";
                if (metrics.Any(metric => metric != "frequency"))
                    summary["numeric"] = NumericSummary(cells, metrics, additive.Contains(keys[index]), average.Contains(keys[index]));
                var distribution = metrics.Contains("frequency") ? Frequencies(cells.Select((cell, i) => (new[] { cell }, paths[i])),
                    top, maxReferences, blank, check) : default;
                if (metrics.Contains("frequency"))
                {
                    summary["distinct_count"] = distribution.Distinct;
                    summary["returned_group_count"] = distribution.Rows.Length;
                }
                yield return summary;
                foreach (var bucket in distribution.Rows ?? Array.Empty<Dictionary<string, object>>())
                {
                    bucket["kind"] = "frequency";
                    bucket["column"] = keys[index];
                    yield return bucket;
                }
            }
            if (columns.Length == 0) yield break;
            var groupIndices = columns.Select(column => Array.IndexOf(keys, column)).ToArray();
            var groups = Frequencies(rows.Select((row, i) => (groupIndices.Select(index => row[index]).ToArray(), paths[i])),
                top, maxReferences, blank, check);
            yield return new Dictionary<string, object> { ["kind"] = "group_summary", ["columns"] = columns,
                ["distinct_count"] = groups.Distinct, ["returned_group_count"] = groups.Rows.Length };
            foreach (var group in groups.Rows)
            {
                group["kind"] = "group";
                group["columns"] = columns;
                yield return group;
            }
        }

        private static Dictionary<string, object> NumericSummary(Dictionary<string, object>[] cells, string[] metrics,
            bool additive, bool canAverage)
        {
            var available = cells.Where(cell => Json.Str(cell, "status") == "available").ToArray();
            var verified = available.Where(cell => cell.TryGetValue("normalized_value", out var raw) && raw is double).ToArray();
            var dimensions = verified.Select(cell => Json.Str(cell, "normalized_unit")).Distinct(StringComparer.Ordinal).ToArray();
            var result = new Dictionary<string, object>
            {
                ["compatible_count"] = verified.Length, ["excluded_count"] = available.Length - verified.Length,
                ["status"] = dimensions.Length == 1 ? "available" : dimensions.Length == 0 ? "no_verified_numeric_values" : "incompatible_units"
            };
            if (dimensions.Length != 1) return result;
            var values = verified.Select(cell => (double)cell["normalized_value"]).ToArray();
            result["unit"] = dimensions[0];
            if (metrics.Contains("min")) result["min"] = values.Min();
            if (metrics.Contains("max")) result["max"] = values.Max();
            if (metrics.Contains("sum"))
            {
                var sum = additive ? StableSum(values) : null;
                result["sum"] = sum;
                result["sum_status"] = !additive ? "requires_additive_column" : sum.HasValue ? "available" : "numeric_overflow";
            }
            if (metrics.Contains("average"))
            {
                var average = canAverage ? StableSum(values.Select(value => value / values.Length)) : null;
                result["average"] = average;
                result["average_status"] = !canAverage ? "requires_average_column" : average.HasValue ? "available" : "numeric_overflow";
            }
            return result;
        }

        private static double? StableSum(IEnumerable<double> values)
        {
            double sum = 0, compensation = 0;
            foreach (var value in values)
            {
                var adjusted = value - compensation;
                var next = sum + adjusted;
                compensation = (next - sum) - adjusted;
                sum = next;
            }
            return SectionVector.Finite(sum) ? sum : (double?)null;
        }

        private static (int Distinct, Dictionary<string, object>[] Rows) Frequencies(
            IEnumerable<(Dictionary<string, object>[] Cells, string Path)> input, int top, int references, bool blank, Action check)
        {
            var buckets = new Dictionary<string, (object[] Values, int Count, List<string> References)>(StringComparer.Ordinal);
            foreach (var item in input)
            {
                check();
                var values = item.Cells.Select(cell => FrequencyValue(cell, blank)).ToArray();
                var handle = Json.Write(values);
                if (!buckets.TryGetValue(handle, out var bucket)) bucket = (values, 0, new List<string>());
                if (bucket.References.Count < references) bucket.References.Add(item.Path);
                buckets[handle] = (bucket.Values, bucket.Count + 1, bucket.References);
            }
            return (buckets.Count, buckets.OrderByDescending(pair => pair.Value.Count)
                .ThenBy(pair => pair.Key, StringComparer.Ordinal).Take(top).Select(pair => new Dictionary<string, object>
                {
                    ["values"] = pair.Value.Values, ["count"] = pair.Value.Count, ["path_ids"] = pair.Value.References.ToArray(),
                    ["references_truncated"] = pair.Value.Count > pair.Value.References.Count
                }).ToArray());
        }

        private static object FrequencyValue(Dictionary<string, object> cell, bool blank)
        {
            var status = Status(cell, blank);
            if (status != "available" || Json.Bool(cell, "truncated", false))
                return new Dictionary<string, object> { ["status"] = status == "available" ? "truncated_value" : status };
            if (cell.TryGetValue("normalized_value", out var normalized))
                return new Dictionary<string, object> { ["status"] = status, ["value"] = normalized,
                    ["unit"] = Json.Str(cell, "normalized_unit") };
            return new Dictionary<string, object> { ["status"] = status, ["value"] = cell["raw_value"],
                ["value_type"] = Json.Str(cell, "value_type"), ["unit_status"] = Json.Str(cell, "unit_status") };
        }

        internal static Dictionary<string, object> Compare(string key, string[] paths, Dictionary<string, object>[] cells,
            SectionArguments options, Func<string, (double Factor, string Unit)?> unitScale)
        {
            var relative = options.Number("relative_tolerance", 0);
            if (relative < 0 || relative > 1) throw SectionArguments.Invalid("relative_tolerance", "a number from 0 to 1");
            double absolute = 0;
            string toleranceUnit = null;
            if (options.Has("absolute_tolerance"))
            {
                var tolerance = options.Object("absolute_tolerance");
                tolerance.Keys("value", "unit");
                absolute = tolerance.Number("value");
                if (absolute < 0) throw SectionArguments.Invalid("absolute_tolerance", "a nonnegative tolerance");
                if (tolerance.Has("unit"))
                {
                    var unit = unitScale(tolerance.Text("unit"));
                    if (!unit.HasValue) throw SectionArguments.Invalid("unit", "a supported measurement unit");
                    absolute *= unit.Value.Factor;
                    toleranceUnit = unit.Value.Unit;
                }
                else toleranceUnit = "1";
            }
            var sensitive = options.Boolean("case_sensitive", true);
            var differences = new List<Dictionary<string, object>>();
            var baseline = cells[0];
            for (var i = 1; i < cells.Length; i++)
            {
                var candidate = cells[i];
                var status = ComparePair(baseline, candidate, absolute, toleranceUnit, relative, sensitive, out var delta, out var unit);
                differences.Add(new Dictionary<string, object>
                {
                    ["path_id"] = paths[i], ["status"] = status, ["difference"] = delta, ["unit"] = unit
                });
            }
            var statuses = differences.Select(row => Json.Str(row, "status")).ToArray();
            return new Dictionary<string, object>
            {
                ["column"] = key, ["baseline_path_id"] = paths[0],
                ["status"] = statuses.Contains("different") ? "different" : statuses.All(status => status == "equal") ? "equal" :
                    statuses.Contains("partially_available") ? "partially_available" : "incomparable",
                ["observations"] = cells.Select((value, i) => new Dictionary<string, object>
                    { ["path_id"] = paths[i], ["cell"] = value }).ToArray(),
                ["comparisons"] = differences.ToArray()
            };
        }

        private static string ComparePair(Dictionary<string, object> a, Dictionary<string, object> b,
            double absolute, string toleranceUnit, double relative, bool sensitive, out double? delta, out string unit)
        {
            delta = null;
            unit = null;
            var leftStatus = Json.Str(a, "status");
            var rightStatus = Json.Str(b, "status");
            if (leftStatus == "empty" && rightStatus == "empty") return "equal";
            if (leftStatus != "available" || rightStatus != "available")
                return leftStatus == "multiple_values" || rightStatus == "multiple_values" ? "incomparable" : "partially_available";
            if (Json.Bool(a, "truncated", false) || Json.Bool(b, "truncated", false)) return "incomparable";
            if (a.TryGetValue("normalized_value", out var x) && x is double first &&
                b.TryGetValue("normalized_value", out var y) && y is double second)
            {
                unit = Json.Str(a, "normalized_unit");
                if (unit != Json.Str(b, "normalized_unit") || toleranceUnit != null && toleranceUnit != unit) return "incomparable";
                var difference = second - first;
                if (!SectionVector.Finite(difference)) return "incomparable";
                delta = difference;
                return Math.Abs(difference) <= Math.Max(absolute, relative * Math.Max(Math.Abs(first), Math.Abs(second))) ? "equal" : "different";
            }
            var type = Json.Str(a, "value_type");
            if (type != Json.Str(b, "value_type") || !new[] { "text", "identifier", "boolean", "date" }.Contains(type) ||
                a.ContainsKey("normalized_value") || b.ContainsKey("normalized_value"))
                return "incomparable";
            var comparison = sensitive || type != "text" ? StringComparison.Ordinal : StringComparison.OrdinalIgnoreCase;
            return string.Equals(Json.Write(a["raw_value"]), Json.Write(b["raw_value"]), comparison) ? "equal" : "different";
        }

        private static string[] Strings(SectionArguments args, string key, int max) =>
            args.Array(key, 1, max).Select(value => SectionArguments.String(value, key)).ToArray();
    }
}
