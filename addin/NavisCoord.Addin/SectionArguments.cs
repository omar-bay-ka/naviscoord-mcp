using System;
using System.Collections.Generic;
using System.Linq;

namespace NavisCoord
{
    internal sealed class SectionArguments
    {
        private readonly Dictionary<string, object> _values;
        public SectionArguments(Dictionary<string, object> values) { _values = values; }
        public bool Has(string key) => _values.ContainsKey(key);
        public object Raw(string key) => _values.TryGetValue(key, out var value) ? value : null;
        public void Keys(params string[] allowed)
        {
            foreach (var key in _values.Keys)
                if (!allowed.Contains(key, StringComparer.Ordinal)) throw Invalid(key, "a recognized field");
        }
        public string Text(string key, string fallback = null)
        {
            if (!Has(key) && fallback != null) return fallback;
            return String(Raw(key), key);
        }
        public static string String(object raw, string key)
        {
            if (raw is string value && !string.IsNullOrWhiteSpace(value)) return value.Trim();
            throw Invalid(key, "a nonempty string");
        }
        public string Choice(string key, string fallback, params string[] values)
        {
            var value = Text(key, fallback);
            if (!values.Contains(value, StringComparer.Ordinal)) throw Invalid(key, string.Join(", ", values));
            return value;
        }
        public bool Boolean(string key, bool? fallback = null)
        {
            if (!Has(key) && fallback.HasValue) return fallback.Value;
            if (Raw(key) is bool value) return value;
            throw Invalid(key, "a Boolean");
        }
        public double Number(string key, double? fallback = null)
            => !Has(key) && fallback.HasValue ? fallback.Value : Numeric(Raw(key), key);
        public static double Numeric(object raw, string key)
        {
            if (raw is double value && SectionVector.Finite(value)) return value;
            if (raw is int integer) return integer;
            throw Invalid(key, "a finite number");
        }
        public static int Integer(object raw, string key, int min, int max)
        {
            var value = Numeric(raw, key);
            if (value < min || value > max || Math.Truncate(value) != value)
                throw Invalid(key, $"an integer from {min} to {max}");
            return (int)value;
        }
        public int Int(string key, int min, int max, int? fallback = null)
            => !Has(key) && fallback.HasValue ? fallback.Value : Integer(Raw(key), key, min, max);
        public static List<object> List(object raw, string key, int min = 0, int max = int.MaxValue)
        {
            if (raw is List<object> list && list.Count >= min && list.Count <= max) return list;
            throw Invalid(key, $"an array with {min} to {max} values");
        }
        public List<object> Array(string key, int min = 0, int max = int.MaxValue)
            => List(Raw(key), key, min, max);
        public static SectionArguments Object(object raw, string key)
        {
            if (raw is Dictionary<string, object> map) return new SectionArguments(map);
            throw Invalid(key, "an object");
        }
        public SectionArguments Object(string key) => Object(Raw(key), key);
        public static SectionVector Vector(object raw, string key)
        {
            var parts = List(raw, key, 3, 3);
            return new SectionVector(Numeric(parts[0], key), Numeric(parts[1], key), Numeric(parts[2], key));
        }
        public SectionVector Vector(string key) => Vector(Raw(key), key);
        public SectionRotation Orientation()
        {
            if (!Has("orientation")) return SectionRotation.Identity;
            var r = Object("orientation");
            r.Keys("axis", "angle_deg");
            return new SectionRotation(r.Vector("axis"), r.Number("angle_deg"));
        }
        public SectionVector Padding()
        {
            var scalar = Number("padding_m", 0);
            var pad = Has("axis_padding_m") ? Vector("axis_padding_m") : new SectionVector(scalar, scalar, scalar);
            if (scalar < 0 || !pad.Nonnegative) throw Invalid("padding_m", "nonnegative padding");
            return pad;
        }
        public double Thickness()
        {
            var value = Number("thickness_m");
            if (value <= 0) throw Invalid("thickness_m", "a positive distance");
            return value;
        }
        public double Side(string fallback = "positive")
            => Choice("retained_side", fallback, "positive", "negative") == "positive" ? 1 : -1;
        public static SectionException Invalid(string key, string expected)
            => new SectionException("invalid_arguments", $"'{key}' requires {expected}.");
    }
}
