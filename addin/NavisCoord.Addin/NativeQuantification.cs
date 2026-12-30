using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Navisworks.Api;
#if NAVISCOORD_TAKEOFF
using Autodesk.Navisworks.Api.Takeoff;
#endif

namespace NavisCoord
{
    internal static class NativeQuantification
    {
        internal const string Route = "engineering/workbook";

        internal static bool Supported =>
#if NAVISCOORD_TAKEOFF
            typeof(Document).Assembly.GetName().Version.Major == 23;
#else
            false;
#endif

        internal static Dictionary<string, object> Read(Dictionary<string, object> payload, ModelRevision revision, JobManager.Job job = null)
        {
            try
            {
#if NAVISCOORD_TAKEOFF
                if (Supported) return ReadInitialized(payload, revision, job);
#endif
                throw new SectionException("workbook_unsupported", "Native workbook reads are verified for Navisworks Manage 2026.");
            }
            catch (SectionException error) { return SpatialService.Failure(error); }
        }

#if NAVISCOORD_TAKEOFF
        private static Dictionary<string, object> ReadInitialized(Dictionary<string, object> payload, ModelRevision revision, JobManager.Job job)
        {
            var args = new SectionArguments(payload);
            args.Keys("operation", "row_id", "expected_document_fingerprint");
            var doc = Router.RequireDocument();
            var fingerprint = DocumentContext.Fingerprint(doc);
            if (args.Text("expected_document_fingerprint", "") != fingerprint)
                throw new SectionException("document_changed", "Supply the current workbook document fingerprint.");
            var workbook = doc.GetTakeoff();
            if (workbook == null || !workbook.HasDatabaseInitialized)
                throw new SectionException("workbook_uninitialized", "The active document has no initialized Quantification workbook.");
            var op = args.Choice("operation", "summary", "summary", "items", "resources", "objects");
            var check = ModelQueryService.Budget(job);
            var targetRow = args.Has("row_id") ? (int?)args.Int("row_id", 1, int.MaxValue) : null;
            if (op == "summary" && targetRow.HasValue)
                throw SectionArguments.Invalid("row_id", "a row in an item, resource or object table");
            var rows = new List<Dictionary<string, object>>();
            if (op == "summary")
            {
                rows.Add(Summary(workbook, "items", workbook.Items));
                rows.Add(Summary(workbook, "resources", workbook.Resources));
                rows.Add(Summary(workbook, "objects", workbook.Objects));
            }
            else if (op == "items")
                ReadRows(workbook, workbook.Items, new[] { workbook.Items.Name, workbook.Items.WBS, workbook.Items.Description,
                    workbook.Items.Parent, workbook.Items.CatalogId, workbook.Items.Comment }, rows, targetRow, check);
            else if (op == "resources")
                ReadRows(workbook, workbook.Resources, new[] { workbook.Resources.Name, workbook.Resources.RBS,
                    workbook.Resources.Description, workbook.Resources.Parent, workbook.Resources.CatalogId,
                    workbook.Resources.Comment }, rows, targetRow, check);
            else
                ReadRows(workbook, workbook.Objects, new[] { workbook.Objects.WBS, workbook.Objects.Parent,
                    workbook.Objects.ModelItemId, workbook.Objects.SavedViewpointId, workbook.Objects.Status,
                    workbook.Objects.Comment }, rows, targetRow, check);
            if (targetRow.HasValue && rows.Count == 0)
                throw new SectionException("workbook_row_unavailable", "The requested native workbook row does not exist.");
            return new Dictionary<string, object>
            {
                ["status"] = rows.Count <= 5000 ? "completed" : "partial", ["exhaustive"] = rows.Count <= 5000,
                ["operation"] = op, ["rows"] = rows.Take(5000).ToArray(),
                ["document_fingerprint"] = fingerprint, ["model_revision"] = revision.Current(doc),
                ["data_source"] = "native_quantification_workbook", ["access"] = "read_only",
                ["operation_limitations"] = new[] { "catalog mutation", "native refresh", "mapping edits",
                    "workbook writes", "native workbook export", "virtual takeoff creation" }
            };
        }

        private static Dictionary<string, object> Summary(DocumentTakeoff workbook, string label, TakeoffTable table)
        {
            using (var command = workbook.Database.Value.CreateCommand())
            {
                command.CommandText = "SELECT COUNT(*) FROM " + Identifier(table.DbTableName);
                return new Dictionary<string, object> { ["kind"] = label, ["row_count"] = Convert.ToInt64(command.ExecuteScalar()) };
            }
        }

        private static void ReadRows(DocumentTakeoff workbook, TakeoffTable table, TakeoffColumnDefinition[] columns,
            List<Dictionary<string, object>> rows, int? targetRow, Action check)
        {
            var fields = columns.Select(column => column.Name).Prepend(table.RowId.Name).ToArray();
            var key = Identifier(table.RowId.Name);
            using (var command = workbook.Database.Value.CreateCommand())
            {
                command.CommandText = "SELECT " + string.Join(", ", fields.Select(Identifier)) +
                    " FROM " + Identifier(table.DbTableName) +
                    (targetRow.HasValue ? " WHERE " + key + " = " + targetRow.Value.ToString(System.Globalization.CultureInfo.InvariantCulture) : "") +
                    " ORDER BY " + key + " LIMIT 5001";
                using (var reader = command.ExecuteReader())
                    while (reader.Read())
                    {
                        check();
                        var row = new Dictionary<string, object>();
                        for (var index = 0; index < fields.Length; index++)
                            row[index == 0 ? "row_id" : fields[index]] = Value(reader.GetValue(index));
                        rows.Add(row);
                    }
            }
            if (targetRow.HasValue && rows.Count == 1)
            {
                using (var variables = table is ObjectTable objects ? objects.SelectInputVariables(targetRow.Value) :
                    table.SelectVariables(targetRow.Value))
                    rows[0]["variables"] = variables.Select(DescribeVariable).ToArray();
            }
        }

        private static Dictionary<string, object> DescribeVariable(TakeoffVariable variable)
        {
            var row = new Dictionary<string, object>
            {
                ["name"] = variable.Definition.Name, ["display_name"] = variable.Definition.DisplayName,
                ["is_overridden"] = variable.IsOverridden, ["unit"] = null, ["value"] = null, ["formula"] = null,
            };
            try
            {
                using (var value = variable.ActiveValue)
                {
                    var decoded = ModelProperties.Decode(value);
                    row["value"] = decoded.Data;
                    row["value_type"] = decoded.Type;
                    row["value_status"] = decoded.Unverifiable ? "unsupported" : decoded.Defined ? "available" : "undefined";
                }
            }
            catch (NotSupportedException) { row["value_status"] = "unsupported"; }
            try { row["unit"] = variable.ActiveUnits.ToString(); }
            catch (NotSupportedException) { row["unit_status"] = "unsupported"; }
            try { row["formula"] = variable.IsAbleToGetFormula && !variable.IsFormulaNull ? variable.Formula : null; }
            catch (NotSupportedException) { row["formula_status"] = "unsupported"; }
            return row;
        }

        private static string Identifier(string name)
        {
            if (string.IsNullOrWhiteSpace(name) || name.Any(character => !char.IsLetterOrDigit(character) && character != '_'))
                throw new SectionException("unsupported_workbook_schema", "A public SDK table or column name was invalid.");
            return "\"" + name + "\"";
        }

        private static object Value(object value)
        {
            if (value == null || value == DBNull.Value) return null;
            return value is byte[] bytes ? BitConverter.ToString(bytes).Replace("-", "").ToLowerInvariant() : value;
        }
#endif
    }
}
