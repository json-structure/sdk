"""Public-synthetic regressions for Python primitive/union validation.

Core binary/datetime/type-union semantics and Units/Validation companions:
https://json-structure.github.io/core/draft-vasters-json-structure-core.html
https://json-structure.github.io/units/draft-vasters-json-structure-units.html
https://json-structure.github.io/validation/draft-vasters-json-structure-validation.html
"""
import base64
import copy

import pytest

from json_structure import InstanceValidator, SchemaValidator


NUMERIC_TYPES = (
    "number", "integer", "int8", "uint8", "int16", "uint16", "int32", "uint32",
    "int64", "uint64", "int128", "uint128", "float8", "float", "double", "decimal",
)
JSON_NUMBER_TYPES = (
    "number", "integer", "int8", "uint8", "int16", "uint16", "int32", "uint32",
    "float8", "float", "double",
)


def document(prop, uses=(), root=False):
    schema = {
        "$schema": "https://json-structure.org/meta/extended/v0/#" if uses else "https://json-structure.org/meta/core/v0/#",
        "$id": "https://example.org/python-validation-regression",
        "name": "ValidationRegression",
    }
    if root:
        schema.update(prop)
    else:
        schema.update({"type": "object", "properties": {"x": prop}, "required": ["x"]})
    if uses:
        schema["$uses"] = list(uses)
    return schema


@pytest.fixture(params=["validate_instance", "validate"])
def entry_point(request):
    return request.param


def check_instance(schema, value, valid, entry_point):
    before = copy.deepcopy(value)
    # Extension activation uses the validator-owned schema fixture.
    validator = InstanceValidator(copy.deepcopy(schema), extended="JSONStructureValidation" in schema.get("$uses", []))
    errors = getattr(validator, entry_point)(value)
    assert value == before
    assert (not errors) == valid, errors


@pytest.mark.parametrize("keyword", ["unit", "ucumUnit"])
@pytest.mark.parametrize("numeric_type", NUMERIC_TYPES)
@pytest.mark.parametrize("nullable", [False, True])
def test_numeric_units_accept_primitive_and_nullable(keyword, numeric_type, nullable):
    prop = {"type": [numeric_type, "null"] if nullable else numeric_type, keyword: "km"}
    schema = document(prop, ["JSONStructureUnits"])
    before = copy.deepcopy(schema)
    assert SchemaValidator(extended=True).validate(schema) == []
    assert schema == before


@pytest.mark.parametrize("keyword", ["unit", "ucumUnit"])
@pytest.mark.parametrize("kind", ["string", "boolean", ["string", "null"], ["double", "string", "null"], ["null"]])
def test_numeric_units_still_reject_nonnumeric(keyword, kind):
    errors = SchemaValidator(extended=True).validate(document({"type": kind, keyword: "km"}, ["JSONStructureUnits"]))
    assert any(error.path == "#/properties/x/" + keyword for error in errors)


@pytest.mark.parametrize("value, valid", [
    (None, True), (0, True), (0.001, True), (524.305, True), (999.999, True),
    (-0.001, False), (1000, False), (0.0001, False), (12.3691, False),
    (False, False), (True, False),
])
def test_union_keeps_numeric_sibling_constraints(value, valid, entry_point):
    schema = document({"type": ["double", "null"], "minimum": 0, "exclusiveMaximum": 1000, "multipleOf": 0.001}, ["JSONStructureValidation"])
    check_instance(schema, {"x": value}, valid, entry_point)


@pytest.mark.parametrize("value, valid", [(None, True), ("A", True), ("AA", False), ("A\n", False), ("", False)])
def test_union_keeps_full_value_pattern(value, valid, entry_point):
    schema = document({"type": ["string", "null"], "pattern": "^[A-Z]$"}, ["JSONStructureValidation"])
    check_instance(schema, {"x": value}, valid, entry_point)


@pytest.mark.parametrize("value, valid", [(None, True), ("A", True), ("AA", False)])
def test_union_reference_keeps_union_level_pattern(value, valid, entry_point):
    schema = document({"type": ["null", {"$ref": "#/definitions/Letter"}], "pattern": "^[A-Z]$"}, ["JSONStructureValidation"])
    schema["definitions"] = {"Letter": {"name": "Letter", "type": "string"}}
    check_instance(schema, {"x": value}, valid, entry_point)


@pytest.mark.parametrize("text, valid", [
    ("", True), ("AA==", True), ("YWJjMTIz", True),
    ("!", False), ("not base64!!", False), ("a", False), ("AA==\n", False),
    ("AA===", False), ("=AAA", False), ("__8=", False), ("\u2603", False),
])
def test_binary_base64_lexical_validation(text, valid, entry_point):
    check_instance(document({"type": "binary"}), {"x": text}, valid, entry_point)


@pytest.mark.parametrize("encoding, text, valid", [
    ("base64", "AA==", True), ("base64", "AA===", False),
    ("base64url", "_w==", True), ("base64url", "/w==", False),
    ("base16", "00FF", True), ("base16", "00GG", False),
    ("base32", "MY======", True), ("base32", "MY=====", False),
    ("base32hex", "CO======", True), ("base32hex", "WO======", False),
])
def test_binary_respects_explicit_core_encoding(encoding, text, valid, entry_point):
    check_instance(document({"type": "binary", "contentEncoding": encoding}), {"x": text}, valid, entry_point)


def test_binary_arrays_do_not_assume_image_format_or_change_order(entry_point):
    text = [base64.b64encode(raw).decode("ascii") for raw in (b"BMsynthetic", b"\x89PNG\r\n\x1a\n", b"BMsynthetic", b"")]
    check_instance(document({"type": "array", "items": {"type": "binary"}}), {"x": text}, True, entry_point)


@pytest.mark.parametrize("text", [
    "2026-02-28T12:34:56Z",
    "2026-02-28T12:34:56.123456789Z",
    "2026-02-28T12:34:56.000000001Z",
    "2026-02-28T12:34:56.123456780Z",
    "2026-02-28T12:34:56.000000000Z",
    "2026-02-28t12:34:56.123456789z",
    "2026-02-28T12:34:56+01:30",
    "2026-02-28T12:34:56-00:00",
    "2000-02-29T00:00:00Z",
    "2016-12-31T23:59:60.123456789Z",
    "2017-01-01T00:59:60+01:00",
    "2016-12-31T15:59:60-08:00",
])
def test_datetime_preserves_native_rfc3339_lexical_values(text, entry_point):
    check_instance(document({"type": "datetime"}), {"x": text}, True, entry_point)


@pytest.mark.parametrize("text", [
    "2026-02-30T12:34:56Z", "1900-02-29T00:00:00Z", "2026-04-31T00:00:00Z",
    "2026-00-01T00:00:00Z", "2026-01-00T00:00:00Z",
    "2026-02-28T24:00:00Z", "2026-02-28T12:60:00Z", "2026-02-28T12:34:61Z",
    "2026-02-28T12:34:56+25:00", "2026-02-28T12:34:56+00:60",
    "2026-02-28T12:34:56", "2026-02-28T12:34:56.Z", "2026-02-28T12:34:56Z\n",
    "2016-12-31T12:59:60Z", "2016-12-30T23:59:60Z",
    "\uff12\uff10\uff12\uff16-02-28T12:34:56Z",
])
def test_datetime_rejects_calendar_clock_offset_and_lexical_errors(text, entry_point):
    check_instance(document({"type": "datetime"}), {"x": text}, False, entry_point)


@pytest.mark.parametrize("numeric_type", NUMERIC_TYPES)
@pytest.mark.parametrize("value", [False, True])
def test_booleans_are_not_numbers(numeric_type, value, entry_point):
    check_instance(document({"type": numeric_type}), {"x": value}, False, entry_point)


@pytest.mark.parametrize("numeric_type", JSON_NUMBER_TYPES)
def test_numeric_zero_is_not_rejected_as_false(numeric_type, entry_point):
    check_instance(document({"type": numeric_type}), {"x": 0}, True, entry_point)


@pytest.mark.parametrize("root", [False, True])
@pytest.mark.parametrize("value, valid", [
    (0, True), (0.001, True), (0.1, True), (0.3, True), (12.369, True),
    (524.305, True), (524.31, True), (999.999, True),
    (0.0001, False), (12.3691, False), (0.30000000000000004, False),
    (1.00000000000001, False), (524.3050000000001, False),
])
def test_multiple_of_uses_exact_decimal_values_without_tolerance(root, value, valid, entry_point):
    schema = document({"type": "double", "multipleOf": 0.001}, ["JSONStructureValidation"], root=root)
    check_instance(schema, value if root else {"x": value}, valid, entry_point)


@pytest.mark.parametrize("kind, value, divisor, valid", [
    ("decimal", "123456789012345678901234.125", "0.001", True),
    ("decimal", "123456789012345678901234.1251", "0.001", False),
    ("int64", "9223372036854775806", "3", True),
    ("int64", "9223372036854775807", "3", False),
])
def test_multiple_of_preserves_extended_numeric_string_precision(kind, value, divisor, valid, entry_point):
    schema = document({"type": kind, "multipleOf": divisor}, ["JSONStructureValidation"], root=True)
    check_instance(schema, value, valid, entry_point)