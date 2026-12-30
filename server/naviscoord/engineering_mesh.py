"""Measurements on detached tessellation, with explicit coverage checks."""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations, product
from math import fsum, hypot, isfinite


def difference(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return fsum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def add_fraction(a, vector, fraction):
    return tuple(x + fraction * v for x, v in zip(a, vector))


def minmax(points):
    columns = list(zip(*points))
    return tuple(map(min, columns)), tuple(map(max, columns))


def registered_geometry(row):
    geometry = row.get("geometry") or {}
    primitives = [tuple(tuple(point) for point in primitive) for primitive in geometry.get("primitives_m", [])]
    box = row.get("bounds", {})
    if geometry.get("status") != "captured" or not primitives or box.get("status") != "available":
        return [], "incomplete_primitives_or_bounds"
    low, high = minmax(point for primitive in primitives for point in primitive)
    coordinate_scale = max(hypot(*low), hypot(*high), hypot(*box["max"]), 1)
    tolerance = max(1e-6, coordinate_scale * 5e-7)
    if any(abs(a - b) > tolerance for a, b in zip((*low, *high), (*box["min"], *box["max"]))):
        return [], "primitive_bounds_disagree"
    return primitives, None


def nearest_segment(point, a, b):
    direction = difference(b, a)
    squared = dot(direction, direction)
    if squared == 0:
        return a
    fraction = min(1.0, max(0.0, dot(difference(point, a), direction) / squared))
    return add_fraction(a, direction, fraction)


def triangle_projection(point, triangle):
    a, b, c = triangle
    u, v = difference(b, a), difference(c, a)
    normal = cross(u, v)
    denominator = dot(normal, normal)
    if denominator == 0:
        return None
    from_a = difference(point, a)
    s = dot(cross(from_a, v), normal) / denominator
    t = dot(cross(u, from_a), normal) / denominator
    if s >= 0 and t >= 0 and s + t <= 1:
        return add_fraction(add_fraction(a, u, s), v, t)
    return None


def edges(primitive):
    return [] if len(primitive) == 1 else [primitive] if len(primitive) == 2 else list(zip(primitive, primitive[1:] + primitive[:1]))


def nearest_point_pair(point, primitive):
    yield (point, primitive[0])
    for a, b in edges(primitive):
        yield point, nearest_segment(point, a, b)
    if len(primitive) == 3 and (plane := triangle_projection(point, primitive)) is not None:
        yield point, plane


def interior_segment_pair(a, b, c, d):
    u, v, w = difference(b, a), difference(d, c), difference(a, c)
    aa, bb, cc = dot(u, u), dot(u, v), dot(v, v)
    dd, ee = dot(u, w), dot(v, w)
    determinant = aa * cc - bb * bb
    if determinant <= aa * cc * 1e-14:
        return None
    s, t = (bb * ee - cc * dd) / determinant, (aa * ee - bb * dd) / determinant
    if 0 <= s <= 1 and 0 <= t <= 1:
        return add_fraction(a, u, s), add_fraction(c, v, t)
    return None


def segment_intersects_triangle(a, b, triangle):
    p, q, r = triangle
    normal = cross(difference(q, p), difference(r, p))
    direction = difference(b, a)
    denominator = dot(normal, direction)
    if denominator == 0:
        return None
    fraction = dot(normal, difference(p, a)) / denominator
    if not 0 <= fraction <= 1:
        return None
    intersection = add_fraction(a, direction, fraction)
    return intersection if triangle_projection(intersection, triangle) is not None else None


def primitive_witnesses(a, b):
    for point in a:
        yield from nearest_point_pair(point, b)
    for point in b:
        for first, second in nearest_point_pair(point, a):
            yield second, first
    for first, second in product(edges(a), edges(b)):
        if (pair := interior_segment_pair(*first, *second)) is not None:
            yield pair
    if len(b) == 3:
        for edge in edges(a):
            if (point := segment_intersects_triangle(*edge, b)) is not None:
                yield point, point
    if len(a) == 3:
        for edge in edges(b):
            if (point := segment_intersects_triangle(*edge, a)) is not None:
                yield point, point


def box_distance(a, b):
    return hypot(*(max(0, second_min - first_max, first_min - second_max)
                   for first_min, first_max, second_min, second_max in zip(*a, *b)))


def mesh_distance(primitives_a, primitives_b, check):
    first = [(shape, minmax(shape)) for shape in primitives_a]
    second = [(shape, minmax(shape)) for shape in primitives_b]
    best = (float("inf"), None, None)
    for index, ((a, box_a), (b, box_b)) in enumerate(product(first, second)):
        if index % 1024 == 0:
            check("Refining primitive clearance")
        if box_distance(box_a, box_b) >= best[0]:
            continue
        for x, y in primitive_witnesses(a, b):
            distance = hypot(*difference(x, y))
            if distance < best[0]:
                best = distance, x, y
        if best[0] == 0:
            break
    return best


def projected_pair_distance(primitives_a, primitives_b, metric, axis, check):
    """Measure the difference of two convex primitives in a directional frame."""
    if axis is None:
        return float("inf"), None, None
    seed = tuple(1 if i == min(range(3), key=lambda index: abs(axis[index])) else 0 for i in range(3))
    x = cross(axis, seed)
    x = tuple(value / hypot(*x) for value in x)
    y = cross(axis, x)
    best = (float("inf"), None, None)
    for index, (a, b) in enumerate(product(primitives_a, primitives_b)):
        if index % 128 == 0:
            check("Refining projected clearance")
        differences = []
        for start, end in product(a, b):
            delta = difference(end, start)
            differences.append(((dot(delta, x), dot(delta, y), dot(delta, axis)), start, end))
        epsilon = max(1e-12, max(hypot(*delta) for delta, _, _ in differences) * 1e-12)
        if metric == "vertical":
            candidates = [min(differences, key=lambda entry: entry[0][2]),
                          max(differences, key=lambda entry: entry[0][2])]
            result = nearest_along_axis(candidates, forward_only=False)
        else:
            on_axis = axis_intersections(differences, epsilon)
            if metric == "directional":
                result = nearest_along_axis(on_axis, forward_only=True)
            elif on_axis:
                _, start, end = on_axis[0]
                result = 0, start, end
            else:
                result = nearest_in_projection(differences)
        if result is not None and result[0] < best[0]:
            best = result
        if best[0] == 0:
            break
    return best


def interpolate_witness(entries, weights):
    return tuple(tuple(fsum(weight * entry[index][axis] for weight, entry in zip(weights, entries))
                       for axis in range(3)) for index in range(3))


def axis_intersections(entries, epsilon):
    # B-A is the convex hull of pairwise vertex differences. An extremum on
    # the axis needs at most three vertices under the two projection constraints.
    candidates = [entry for entry in entries if hypot(*entry[0][:2]) <= epsilon]
    for a, b in combinations(entries, 2):
        p, q = a[0][:2], b[0][:2]
        change = difference(q, p)
        squared = dot(change, change)
        if squared <= epsilon**2:
            continue
        fraction = -dot(p, change) / squared
        if 0 <= fraction <= 1 and hypot(*add_fraction(p, change, fraction)) <= epsilon:
            candidates.append(interpolate_witness((a, b), (1 - fraction, fraction)))
    for a, b, c in combinations(entries, 3):
        p, q, r = a[0][:2], b[0][:2], c[0][:2]
        u, v = difference(q, p), difference(r, p)
        det = u[0] * v[1] - u[1] * v[0]
        if abs(det) <= epsilon * max(hypot(*u), hypot(*v)):
            continue
        s, t = (v[0] * p[1] - v[1] * p[0]) / det, (u[1] * p[0] - u[0] * p[1]) / det
        if s >= 0 and t >= 0 and s + t <= 1:
            candidates.append(interpolate_witness((a, b, c), (1 - s - t, s, t)))
    return candidates


def nearest_along_axis(candidates, forward_only):
    if not candidates:
        return None
    low, high = min(candidates, key=lambda item: item[0][2]), max(candidates, key=lambda item: item[0][2])
    first, last = low[0][2], high[0][2]
    if first <= 0 <= last:
        fraction = -first / (last - first) if first != last else 0
        _, start, end = interpolate_witness((low, high), (1 - fraction, fraction))
        return 0, start, end
    if last < 0 and forward_only:
        return None
    delta, start, end = high if last < 0 else low
    return abs(delta[2]), start, end


def nearest_in_projection(entries):
    delta, first, second = min(entries, key=lambda item: hypot(*item[0][:2]))
    best = (hypot(*delta[:2]), first, second)
    for a, b in combinations(entries, 2):
        p, q = a[0][:2], b[0][:2]
        change = difference(q, p)
        squared = dot(change, change)
        if squared == 0:
            continue
        fraction = min(1, max(0, -dot(p, change) / squared))
        delta, start, end = interpolate_witness((a, b), (1 - fraction, fraction))
        distance = hypot(*delta[:2])
        if distance < best[0]:
            best = (distance, start, end)
    return best


def mesh_metrics(primitives, requested, axes, check):
    triangles = [shape for shape in primitives if len(shape) == 3]
    lines = [shape for shape in primitives if len(shape) == 2]
    metrics = {}
    for metric in requested:
        check("Measuring loaded geometry")
        if metric == "dimensions":
            points = [point for shape in primitives for point in shape]
            low, high = minmax(points)
            metrics[metric] = {
                "status": "available", "min_m": low, "max_m": high, "extents_m": difference(high, low),
                "axis_extents_m": {name: (min(values), max(values))
                                   for name, vector in axes if (values := [dot(point, vector) for point in points])},
            }
        elif metric == "surface_area" and triangles:
            metrics[metric] = {"status": "available", "value": fsum(
                hypot(*cross(difference(b, a), difference(c, a))) / 2 for a, b, c in triangles
            ), "unit": "m2"}
        elif metric == "line_length" and lines:
            segments = {tuple(sorted(edge)) for edge in lines}
            metrics[metric] = {"status": "available", "value": fsum(hypot(*difference(*line)) for line in segments),
                               "unit": "m", "geometry": "explicit_line_primitives"}
        elif metric == "perimeter" and triangles and len(triangles) == len(primitives):
            perimeter = planar_boundary(triangles)
            metrics[metric] = ({"status": "available", "value": perimeter, "unit": "m", "geometry": "planar_mesh_boundary"}
                               if perimeter is not None else {"status": "unsupported", "reason": "planar_boundary_unverified"})
        elif metric == "volume":
            volume = convex_volume(triangles, check) if len(triangles) == len(primitives) else None
            metrics[metric] = ({"status": "available", "value": volume, "unit": "m3", "geometry": "closed_convex_shell"}
                               if volume is not None else {"status": "unsupported", "reason": "closed_convex_shell_unverified"})
        else:
            metrics[metric] = {"status": "unsupported", "reason": "explicit_geometry_for_metric_unavailable"}
        metrics[metric].update(method="loaded_mesh", evidence_status="approximate"
                               if metrics[metric]["status"] == "available" else "unsupported")
    return metrics


def planar_boundary(triangles):
    normal = None
    faces = set()
    edge_usage = Counter()
    nodes = {point for triangle in triangles for point in triangle}
    origin = triangles[0][0]
    span = hypot(*difference(*minmax(nodes)))
    for triangle in triangles:
        face = tuple(sorted(triangle))
        if face in faces or len(set(face)) != 3:
            return None
        faces.add(face)
        a, b, c = triangle
        face_normal = cross(difference(b, a), difference(c, a))
        if hypot(*face_normal) == 0:
            return None
        normal = face_normal if normal is None else normal
        if dot(normal, face_normal) <= 0:
            return None
        edge_usage.update(edges(triangle))
    if any(abs(dot(normal, difference(node, origin))) > hypot(*normal) * span * 1e-10 for node in nodes):
        return None
    if any(count != 1 for count in edge_usage.values()):
        return None
    open_boundary = [(a, b) for a, b in edge_usage if (b, a) not in edge_usage]
    starts = Counter(a for a, _ in open_boundary)
    ends = Counter(b for _, b in open_boundary)
    if not open_boundary or starts != ends or any(count != 1 for count in starts.values()):
        return None
    return fsum(hypot(*difference(a, b)) for a, b in open_boundary)


def convex_volume(triangles, check):
    """Accept one consistently oriented, connected, convex closed shell."""
    if len(triangles) < 4 or len(set(tuple(sorted(face)) for face in triangles)) != len(triangles):
        return None
    counts = Counter()
    faces = defaultdict(list)
    vertices = {point for triangle in triangles for point in triangle}
    for index, triangle in enumerate(triangles):
        if len(set(triangle)) != 3:
            return None
        for a, b in edges(triangle):
            counts[(a, b)] += 1
            faces[tuple(sorted((a, b)))].append(index)
    if any(count != 1 or counts[(b, a)] != 1 for (a, b), count in counts.items()):
        return None
    adjacent = defaultdict(set)
    for a, b in faces.values():
        adjacent[a].add(b)
        adjacent[b].add(a)
    pending = [0]
    visited = {0}
    while pending:
        for neighbor in adjacent[pending.pop()] - visited:
            visited.add(neighbor)
            pending.append(neighbor)
    if len(visited) != len(triangles) or len(vertices) - len(faces) + len(triangles) != 2:
        return None
    box = minmax(vertices)
    span = hypot(*difference(*box))
    origin = triangles[0][0]
    signed = fsum(dot(difference(a, origin), cross(difference(b, origin), difference(c, origin)))
                  for a, b, c in triangles) / 6
    if signed == 0 or not isfinite(signed):
        return None
    orientation = 1 if signed > 0 else -1
    for index, (a, b, c) in enumerate(triangles):
        if index % 32 == 0:
            check("Validating closed mesh volume")
        normal = cross(difference(b, a), difference(c, a))
        length = hypot(*normal)
        if length == 0 or any(orientation * dot(normal, difference(point, a)) > length * span * 1e-10
                              for point in vertices):
            return None
    return abs(signed)
