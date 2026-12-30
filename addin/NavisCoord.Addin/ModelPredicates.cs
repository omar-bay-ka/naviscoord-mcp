using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;

namespace NavisCoord
{
    internal sealed class ModelPredicate
    {
        private static readonly string[] Operators = { "equals", "not_equals", "contains", "not_contains",
            "starts_with", "ends_with", "wildcard", "greater_than", "greater_than_or_equal", "less_than",
            "less_than_or_equal", "between", "in", "not_in", "exists", "not_exists", "is_defined", "is_undefined" };
        private static readonly string[] TextOperators = { "contains", "not_contains", "starts_with", "ends_with", "wildcard" };
        private static readonly string[] PresenceOperators = { "exists", "not_exists", "is_defined", "is_undefined" };
        private static readonly CultureInfo Invariant = CultureInfo.InvariantCulture;
        private static readonly Regex Measurement = new Regex(
            @"^\s*([+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+))\s*([a-zA-Z]+[23²³]?)\s*$",
            RegexOptions.CultureInvariant, TimeSpan.FromMilliseconds(50));
        private static readonly Dictionary<string, (int Dimension, double Factor)> Units =
            new Dictionary<string, (int, double)>(StringComparer.OrdinalIgnoreCase)
        {
            ["mm"] = (1, .001), ["cm"] = (1, .01), ["m"] = (1, 1), ["in"] = (1, .0254), ["ft"] = (1, .3048),
            ["mm2"] = (2, .000001), ["cm2"] = (2, .0001), ["m2"] = (2, 1), ["in2"] = (2, .00064516), ["ft2"] = (2, .09290304),
            ["mm3"] = (3, .000000001), ["cm3"] = (3, .000001), ["m3"] = (3, 1),
            ["in3"] = (3, .000016387064), ["ft3"] = (3, .028316846592), ["rad"] = (4, 1), ["deg"] = (4, Math.PI / 180),
            ["kg"] = (5, 1), ["g"] = (5, .001), ["lb"] = (5, .45359237), ["t"] = (5, 1000),
            ["km"] = (1, 1000), ["yd"] = (1, .9144),
            ["km2"] = (2, 1000000), ["yd2"] = (2, .83612736), ["km3"] = (3, 1000000000), ["yd3"] = (3, .764554857984)
        };

        public readonly ModelProperties.Binding Binding;
        private readonly string _operator, _unit;
        private readonly object[] _operands;
        private readonly StringComparison _comparison;
        private readonly Regex _wildcard;
        public bool CanRequireNativePresence => !Binding.Name && !Binding.Inherit && !Binding.Display &&
            (_operator == "equals" || _operator == "contains");

        public ModelPredicate(SectionArguments args, bool caseSensitive)
        {
            args.Keys("binding", "op", "value", "values", "unit");
            Binding = new ModelProperties.Binding(args.Object("binding"), autoDefault: true);
            _operator = args.Choice("op", "", Operators);
            _unit = args.Has("unit") ? args.Text("unit") : null;
            _comparison = caseSensitive ? StringComparison.Ordinal : StringComparison.OrdinalIgnoreCase;
            var presence = PresenceOperators.Contains(_operator);
            var multiple = _operator == "in" || _operator == "not_in" || _operator == "between";
            if (args.Has("value") != (!presence && !multiple) || args.Has("values") != multiple ||
                _unit != null && (presence || TextOperators.Contains(_operator) || !Units.ContainsKey(_unit)))
                throw SectionArguments.Invalid("condition", "operands and unit appropriate for the operator");
            _operands = presence ? Array.Empty<object>() : multiple
                ? args.Array("values", _operator == "between" ? 2 : 1, _operator == "between" ? 2 : 64).ToArray()
                : new[] { args.Raw("value") };
            foreach (var value in _operands)
                if (!(value is string text && text.Length <= 512 || value is bool || value is double || value is int))
                    throw SectionArguments.Invalid("value", "a Boolean, number or text up to 512 characters");
            if (_unit != null && _operands.Any(value => !TryReal(value, out _)))
                throw SectionArguments.Invalid("value", "a numeric measurement");
            if (TextOperators.Contains(_operator) && !(_operands[0] is string))
                throw SectionArguments.Invalid("value", "text for a text operator");
            if (_operator == "wildcard")
                _wildcard = new Regex(@"\A" + Regex.Escape((string)_operands[0]).Replace(@"\*", ".*").Replace(@"\?", ".") + @"\z",
                    RegexOptions.CultureInvariant | RegexOptions.Singleline | (caseSensitive ? RegexOptions.None : RegexOptions.IgnoreCase),
                    TimeSpan.FromMilliseconds(25));
        }

        // Null means a present value could not be compared reliably.
        public bool? Match(ModelProperties.Value value)
        {
            if (_operator == "exists") return value != null;
            if (_operator == "not_exists") return value == null;
            if (value?.Unverifiable == true) return null;
            if (_operator == "is_defined") return value?.Defined == true;
            if (_operator == "is_undefined") return value?.Defined != true;
            if (value?.Defined != true) return false;
            if (TextOperators.Contains(_operator))
            {
                if (!(value.Data is string text) || (value.Type != "text" && value.Type != "identifier")) return null;
                var operand = (string)_operands[0];
                switch (_operator)
                {
                    case "contains": return text.IndexOf(operand, _comparison) >= 0;
                    case "not_contains": return text.IndexOf(operand, _comparison) < 0;
                    case "starts_with": return text.StartsWith(operand, _comparison);
                    case "ends_with": return text.EndsWith(operand, _comparison);
                    default:
                        try { return _wildcard.IsMatch(text); }
                        catch (RegexMatchTimeoutException) { return null; }
                }
            }
            var comparisons = _operands.Select(operand => Compare(value, operand)).ToArray();
            if (_operator == "in" || _operator == "not_in")
            {
                if (comparisons.Contains(0)) return _operator == "in";
                return comparisons.Contains(null) ? (bool?)null : _operator == "not_in";
            }
            if (comparisons.Contains(null)) return null;
            var first = comparisons[0].Value;
            switch (_operator)
            {
                case "equals": return first == 0;
                case "not_equals": return first != 0;
                case "greater_than": return first > 0;
                case "greater_than_or_equal": return first >= 0;
                case "less_than": return first < 0;
                case "less_than_or_equal": return first <= 0;
                default: return first >= 0 && comparisons[1] <= 0;
            }
        }

        private int? Compare(ModelProperties.Value value, object operand)
        {
            var ordered = _operator == "between" || _operator.StartsWith("greater_", StringComparison.Ordinal) ||
                _operator.StartsWith("less_", StringComparison.Ordinal);
            if (_unit != null)
            {
                var left = MeasurementValue(value, Units[_unit].Dimension);
                if (!left.HasValue || !TryReal(operand, out var threshold)) return null;
                var right = threshold * Units[_unit].Factor;
                if (!Finite(right)) return null;
                return Math.Abs(left.Value - right) <= 1e-12 * Math.Max(Math.Abs(left.Value), Math.Abs(right)) ? 0 : left.Value.CompareTo(right);
            }
            switch (value.Type)
            {
                case "boolean": return !ordered && operand is bool flag ? ((bool)value.Data).CompareTo(flag) : (int?)null;
                case "integer":
                    if (operand is double wide && Math.Abs(wide) >= 9007199254740992d) return null;
                    return TryNumber(value.Data, out var integer) && TryNumber(operand, out var requested)
                        ? integer.CompareTo(requested) : (int?)null;
                case "number":
                    return TryReal(value.Data, out var a) && TryReal(operand, out var b) ? a.CompareTo(b) : (int?)null;
                case "date":
                    return operand is string date ? DateCompare((string)value.Data, date) : null;
                case "text":
                case "identifier":
                    return !ordered && operand is string text ? string.Compare((string)value.Data, text, _comparison) : (int?)null;
                default: return null;
            }
        }

        internal static int MeasurementDimension(string type)
        {
            switch (type)
            {
                case "length": return 1;
                case "area": return 2;
                case "volume": return 3;
                case "angle": return 4;
                default: return 0;
            }
        }

        internal static double? MeasurementValue(ModelProperties.Value value, int dimension)
        {
            if (value.Data is string text && value.Type == "text")
            {
                return TryMeasurementText(text, dimension, out _, out var normalized) ? normalized : (double?)null;
            }
            if (value.Data is double raw && value.Unit != null && Units.TryGetValue(value.Unit, out var source) &&
                source.Dimension == dimension && MeasurementDimension(value.Type) == dimension)
            {
                var scaled = raw * source.Factor;
                if (!double.IsNaN(scaled) && !double.IsInfinity(scaled)) return scaled;
            }
            return null;
        }

        internal static bool TryMeasurementText(string text, int dimension, out string unit, out double normalized)
        {
            unit = null;
            normalized = 0;
            if (text == null || text.Length > 512) return false;
            var parsed = Measurement.Match(text);
            if (!parsed.Success || !TryReal(parsed.Groups[1].Value, out var magnitude) ||
                !UnitScale(parsed.Groups[2].Value, out var parsedDimension, out var factor) ||
                parsedDimension != dimension || !Finite(magnitude * factor)) return false;
            unit = parsed.Groups[2].Value;
            normalized = magnitude * factor;
            return true;
        }

        internal static bool UnitScale(string name, out int dimension, out double factor)
        {
            dimension = 0;
            factor = 0;
            if (name == null || !Units.TryGetValue(name.Replace('\u00b2', '2').Replace('\u00b3', '3'), out var unit))
                return false;
            dimension = unit.Dimension;
            factor = unit.Factor;
            return true;
        }

        internal static string NormalizedUnit(int dimension)
        {
            switch (dimension)
            {
                case 1: return "m";
                case 2: return "m2";
                case 3: return "m3";
                case 4: return "rad";
                case 5: return "kg";
                default: return null;
            }
        }

        private static bool TryNumber(object value, out decimal number)
            => decimal.TryParse(value is double real ? real.ToString("R", Invariant) : Convert.ToString(value, Invariant),
                NumberStyles.Float, Invariant, out number);

        private static bool TryReal(object value, out double number)
            => double.TryParse(value is double real ? real.ToString("R", Invariant) : Convert.ToString(value, Invariant),
                NumberStyles.Float, Invariant, out number) && Finite(number);

        private static bool Finite(double number) => !double.IsNaN(number) && !double.IsInfinity(number);

        private static int? DateCompare(string a, string b)
        {
            if (!IsoDate(a) || !IsoDate(b)) return null;
            var aHasZone = a.EndsWith("Z", StringComparison.Ordinal) || a.LastIndexOfAny(new[] { '+', '-' }) > 9;
            var bHasZone = b.EndsWith("Z", StringComparison.Ordinal) || b.LastIndexOfAny(new[] { '+', '-' }) > 9;
            if (aHasZone != bHasZone) return null;
            return DateTimeOffset.TryParse(a, Invariant, DateTimeStyles.AssumeUniversal, out var left) &&
                DateTimeOffset.TryParse(b, Invariant, DateTimeStyles.AssumeUniversal, out var right)
                ? left.CompareTo(right) : (int?)null;
        }

        private static bool IsoDate(string text) => text.Length >= 10 && text[4] == '-' && text[7] == '-' &&
            (text.Length == 10 || text[10] == 'T');
    }
}
