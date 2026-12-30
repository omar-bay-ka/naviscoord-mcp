# NavisCoord tool reference

147 tools generated from the registered server. Names and input schemas are authoritative.

Document mutations check the intended document fingerprint. Where a tool exposes `dry_run`, inspect the preview before execution.

## `navis_analysis_export`

Export an engineering result with provenance and evidence to an authorized JSON, CSV or XLSX file.

```json
{
  "properties": {
    "result_id": {
      "pattern": "^[0-9a-f]{32}$",
      "title": "Result Id",
      "type": "string"
    },
    "path": {
      "title": "Path",
      "type": "string"
    },
    "format": {
      "default": "json",
      "enum": [
        "json",
        "csv",
        "xlsx"
      ],
      "title": "Format",
      "type": "string"
    },
    "overwrite": {
      "default": false,
      "title": "Overwrite",
      "type": "boolean"
    }
  },
  "required": [
    "result_id",
    "path"
  ],
  "title": "navis_analysis_exportArguments",
  "type": "object"
}
```

## `navis_analysis_state`

Lee la revisión del documento; identifica si el análisis cacheado necesita repetirse.

```json
{
  "properties": {},
  "title": "navis_analysis_stateArguments",
  "type": "object"
}
```

## `navis_analyze`

Extrae los cruces de Navisworks y corre el motor de coordinación.

Este es el comando central. Filtra ruido, colapsa cruces redundantes en
problemas reales, puntúa cada uno con justificación, detecta causas raíz
sistémicas y pliega los problemas que una sola decisión cierra.

Devuelve un resumen compacto — nunca la lista cruda — con los problemas
mejor puntuados y las causas raíz. El resultado completo queda en memoria
para navis_issue_detail, navis_apply_groups y el resto.

**Federaciones grandes.** La extracción corre en Navisworks como trabajo
(`clash/export`). Esta llamada espera hasta `wait_seconds` (40 s por
defecto, por debajo del límite de 60 s del cliente); si el trabajo no ha
terminado responde `state: "running"` con `job_id` y su avance. Entonces:
`navis_job_status(job_id)` para ver el avance, `navis_cancel_job(job_id)`
para detenerlo, y `navis_analyze(job_id=...)` para recoger el análisis
cuando termine. NO repitas navis_analyze sin `job_id` mientras tanto: se
une al trabajo en curso en vez de encolar otra extracción completa.

```json
{
  "properties": {
    "tests": {
      "anyOf": [
        {
          "items": {
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Tests"
    },
    "limit": {
      "default": 0,
      "title": "Limit",
      "type": "integer"
    },
    "top": {
      "default": 15,
      "title": "Top",
      "type": "integer"
    },
    "job_id": {
      "default": "",
      "title": "Job Id",
      "type": "string"
    },
    "wait_seconds": {
      "default": 40.0,
      "title": "Wait Seconds",
      "type": "number"
    }
  },
  "title": "navis_analyzeArguments",
  "type": "object"
}
```

## `navis_appearance_apply`

Preview permanent appearance rules or reevaluate a saved profile. Higher priority wins per channel and later rules win ties.

```json
{
  "$defs": {
    "AppearanceRule": {
      "additionalProperties": false,
      "properties": {
        "id": {
          "minLength": 1,
          "title": "Id",
          "type": "string"
        },
        "target": {
          "discriminator": {
            "mapping": {
              "clash": "#/$defs/ClashTarget",
              "model": "#/$defs/ScopeTarget",
              "paths": "#/$defs/PathsTarget",
              "query": "#/$defs/QueryTarget",
              "region": "#/$defs/RegionTarget",
              "result": "#/$defs/ResultTarget",
              "selection": "#/$defs/ScopeTarget",
              "set": "#/$defs/SetTarget",
              "visible": "#/$defs/ScopeTarget"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ScopeTarget"
            },
            {
              "$ref": "#/$defs/PathsTarget"
            },
            {
              "$ref": "#/$defs/SetTarget"
            },
            {
              "$ref": "#/$defs/ResultTarget"
            },
            {
              "$ref": "#/$defs/QueryTarget"
            },
            {
              "$ref": "#/$defs/ClashTarget"
            },
            {
              "$ref": "#/$defs/RegionTarget"
            }
          ],
          "title": "Target"
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "exclude_targets": {
          "anyOf": [
            {
              "items": {
                "discriminator": {
                  "mapping": {
                    "clash": "#/$defs/ClashTarget",
                    "model": "#/$defs/ScopeTarget",
                    "paths": "#/$defs/PathsTarget",
                    "query": "#/$defs/QueryTarget",
                    "region": "#/$defs/RegionTarget",
                    "result": "#/$defs/ResultTarget",
                    "selection": "#/$defs/ScopeTarget",
                    "set": "#/$defs/SetTarget",
                    "visible": "#/$defs/ScopeTarget"
                  },
                  "propertyName": "kind"
                },
                "oneOf": [
                  {
                    "$ref": "#/$defs/ScopeTarget"
                  },
                  {
                    "$ref": "#/$defs/PathsTarget"
                  },
                  {
                    "$ref": "#/$defs/SetTarget"
                  },
                  {
                    "$ref": "#/$defs/ResultTarget"
                  },
                  {
                    "$ref": "#/$defs/QueryTarget"
                  },
                  {
                    "$ref": "#/$defs/ClashTarget"
                  },
                  {
                    "$ref": "#/$defs/RegionTarget"
                  }
                ]
              },
              "maxItems": 32,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Exclude Targets"
        },
        "style": {
          "anyOf": [
            {
              "$ref": "#/$defs/AppearanceStyle"
            },
            {
              "$ref": "#/$defs/Classification"
            }
          ],
          "title": "Style"
        },
        "priority": {
          "default": 0,
          "maximum": 100000,
          "minimum": -100000,
          "title": "Priority",
          "type": "integer"
        },
        "enabled": {
          "default": true,
          "title": "Enabled",
          "type": "boolean"
        }
      },
      "required": [
        "id",
        "target",
        "style"
      ],
      "title": "AppearanceRule",
      "type": "object"
    },
    "AppearanceStyle": {
      "additionalProperties": false,
      "properties": {
        "color": {
          "anyOf": [
            {
              "pattern": "^#[0-9A-Fa-f]{6}$",
              "type": "string"
            },
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "maximum": 255,
                  "minimum": 0,
                  "type": "integer"
                },
                {
                  "maximum": 255,
                  "minimum": 0,
                  "type": "integer"
                },
                {
                  "maximum": 255,
                  "minimum": 0,
                  "type": "integer"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Color"
        },
        "transparency_percent": {
          "anyOf": [
            {
              "maximum": 100,
              "minimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Transparency Percent"
        }
      },
      "title": "AppearanceStyle",
      "type": "object"
    },
    "ClashTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clash",
          "title": "Kind",
          "type": "string"
        },
        "clash_guid": {
          "minLength": 1,
          "title": "Clash Guid",
          "type": "string"
        },
        "test_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "scope": {
          "default": "elements",
          "enum": [
            "location",
            "elements"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "clash_guid"
      ],
      "title": "ClashTarget",
      "type": "object"
    },
    "Classification": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/PropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "mode": {
          "enum": [
            "categorical",
            "mapping",
            "ranges"
          ],
          "title": "Mode",
          "type": "string"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "$ref": "#/$defs/ValueStyle"
              },
              "maxItems": 256,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "ranges": {
          "anyOf": [
            {
              "items": {
                "$ref": "#/$defs/RangeStyle"
              },
              "maxItems": 256,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Ranges"
        },
        "missing_style": {
          "anyOf": [
            {
              "$ref": "#/$defs/AppearanceStyle"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "unmatched_style": {
          "anyOf": [
            {
              "$ref": "#/$defs/AppearanceStyle"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "binding",
        "mode"
      ],
      "title": "Classification",
      "type": "object"
    },
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "ElevationRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "elevation",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "ElevationRegion",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "ItemRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "item_bounds",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ItemRegion",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PathsTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        },
        "expected_model_revision": {
          "minLength": 1,
          "title": "Expected Model Revision",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "path_ids",
        "expected_model_revision"
      ],
      "title": "PathsTarget",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "QueryTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "query",
          "title": "Kind",
          "type": "string"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind"
      ],
      "title": "QueryTarget",
      "type": "object"
    },
    "RangeStyle": {
      "additionalProperties": false,
      "properties": {
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "style": {
          "$ref": "#/$defs/AppearanceStyle"
        }
      },
      "required": [
        "min",
        "max",
        "style"
      ],
      "title": "RangeStyle",
      "type": "object"
    },
    "RegionTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "region",
          "title": "Kind",
          "type": "string"
        },
        "region": {
          "discriminator": {
            "mapping": {
              "elevation": "#/$defs/ElevationRegion",
              "item_bounds": "#/$defs/ItemRegion",
              "xyz": "#/$defs/XYZRegion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/XYZRegion"
            },
            {
              "$ref": "#/$defs/ItemRegion"
            },
            {
              "$ref": "#/$defs/ElevationRegion"
            }
          ],
          "title": "Region"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        }
      },
      "required": [
        "kind",
        "region"
      ],
      "title": "RegionTarget",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "ResultTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "ResultTarget",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "ScopeTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "model",
            "visible",
            "selection"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "ScopeTarget",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SetTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "set",
          "title": "Kind",
          "type": "string"
        },
        "reference": {
          "anyOf": [
            {
              "$ref": "#/$defs/SetGuid"
            },
            {
              "$ref": "#/$defs/SetName"
            }
          ],
          "title": "Reference"
        }
      },
      "required": [
        "kind",
        "reference"
      ],
      "title": "SetTarget",
      "type": "object"
    },
    "ValueStyle": {
      "additionalProperties": false,
      "properties": {
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            }
          ],
          "title": "Value"
        },
        "style": {
          "$ref": "#/$defs/AppearanceStyle"
        }
      },
      "required": [
        "value",
        "style"
      ],
      "title": "ValueStyle",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    },
    "XYZRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "xyz",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "XYZRegion",
      "type": "object"
    }
  },
  "properties": {
    "rules": {
      "anyOf": [
        {
          "items": {
            "$ref": "#/$defs/AppearanceRule"
          },
          "maxItems": 64,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Rules"
    },
    "profile_id": {
      "anyOf": [
        {
          "pattern": "^[0-9a-f]{32}$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Profile Id"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_appearance_applyArguments",
  "type": "object"
}
```

## `navis_appearance_get_state`

Read original, permanent and active geometry materials. Transparency is the fourth component, from zero to one.

```json
{
  "$defs": {
    "ClashTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clash",
          "title": "Kind",
          "type": "string"
        },
        "clash_guid": {
          "minLength": 1,
          "title": "Clash Guid",
          "type": "string"
        },
        "test_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "scope": {
          "default": "elements",
          "enum": [
            "location",
            "elements"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "clash_guid"
      ],
      "title": "ClashTarget",
      "type": "object"
    },
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "ElevationRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "elevation",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "ElevationRegion",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "ItemRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "item_bounds",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ItemRegion",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PathsTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        },
        "expected_model_revision": {
          "minLength": 1,
          "title": "Expected Model Revision",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "path_ids",
        "expected_model_revision"
      ],
      "title": "PathsTarget",
      "type": "object"
    },
    "QueryTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "query",
          "title": "Kind",
          "type": "string"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind"
      ],
      "title": "QueryTarget",
      "type": "object"
    },
    "RegionTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "region",
          "title": "Kind",
          "type": "string"
        },
        "region": {
          "discriminator": {
            "mapping": {
              "elevation": "#/$defs/ElevationRegion",
              "item_bounds": "#/$defs/ItemRegion",
              "xyz": "#/$defs/XYZRegion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/XYZRegion"
            },
            {
              "$ref": "#/$defs/ItemRegion"
            },
            {
              "$ref": "#/$defs/ElevationRegion"
            }
          ],
          "title": "Region"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        }
      },
      "required": [
        "kind",
        "region"
      ],
      "title": "RegionTarget",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "ResultTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "ResultTarget",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "ScopeTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "model",
            "visible",
            "selection"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "ScopeTarget",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SetTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "set",
          "title": "Kind",
          "type": "string"
        },
        "reference": {
          "anyOf": [
            {
              "$ref": "#/$defs/SetGuid"
            },
            {
              "$ref": "#/$defs/SetName"
            }
          ],
          "title": "Reference"
        }
      },
      "required": [
        "kind",
        "reference"
      ],
      "title": "SetTarget",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    },
    "XYZRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "xyz",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "XYZRegion",
      "type": "object"
    }
  },
  "properties": {
    "target": {
      "discriminator": {
        "mapping": {
          "clash": "#/$defs/ClashTarget",
          "model": "#/$defs/ScopeTarget",
          "paths": "#/$defs/PathsTarget",
          "query": "#/$defs/QueryTarget",
          "region": "#/$defs/RegionTarget",
          "result": "#/$defs/ResultTarget",
          "selection": "#/$defs/ScopeTarget",
          "set": "#/$defs/SetTarget",
          "visible": "#/$defs/ScopeTarget"
        },
        "propertyName": "kind"
      },
      "oneOf": [
        {
          "$ref": "#/$defs/ScopeTarget"
        },
        {
          "$ref": "#/$defs/PathsTarget"
        },
        {
          "$ref": "#/$defs/SetTarget"
        },
        {
          "$ref": "#/$defs/ResultTarget"
        },
        {
          "$ref": "#/$defs/QueryTarget"
        },
        {
          "$ref": "#/$defs/ClashTarget"
        },
        {
          "$ref": "#/$defs/RegionTarget"
        }
      ],
      "title": "Target"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    }
  },
  "required": [
    "target"
  ],
  "title": "navis_appearance_get_stateArguments",
  "type": "object"
}
```

## `navis_appearance_profile_list`

List stored rule profiles or inspect a profile's current rules and revision.

```json
{
  "properties": {
    "profile_id": {
      "anyOf": [
        {
          "pattern": "^[0-9a-f]{32}$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Profile Id"
    },
    "offset": {
      "default": 0,
      "minimum": 0,
      "title": "Offset",
      "type": "integer"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    }
  },
  "title": "navis_appearance_profile_listArguments",
  "type": "object"
}
```

## `navis_appearance_profile_manage`

Preview create, update, duplicate, delete, import or export of an independent appearance rule profile. Apply with the plan ID.

```json
{
  "$defs": {
    "AppearanceRule": {
      "additionalProperties": false,
      "properties": {
        "id": {
          "minLength": 1,
          "title": "Id",
          "type": "string"
        },
        "target": {
          "discriminator": {
            "mapping": {
              "clash": "#/$defs/ClashTarget",
              "model": "#/$defs/ScopeTarget",
              "paths": "#/$defs/PathsTarget",
              "query": "#/$defs/QueryTarget",
              "region": "#/$defs/RegionTarget",
              "result": "#/$defs/ResultTarget",
              "selection": "#/$defs/ScopeTarget",
              "set": "#/$defs/SetTarget",
              "visible": "#/$defs/ScopeTarget"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ScopeTarget"
            },
            {
              "$ref": "#/$defs/PathsTarget"
            },
            {
              "$ref": "#/$defs/SetTarget"
            },
            {
              "$ref": "#/$defs/ResultTarget"
            },
            {
              "$ref": "#/$defs/QueryTarget"
            },
            {
              "$ref": "#/$defs/ClashTarget"
            },
            {
              "$ref": "#/$defs/RegionTarget"
            }
          ],
          "title": "Target"
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "exclude_targets": {
          "anyOf": [
            {
              "items": {
                "discriminator": {
                  "mapping": {
                    "clash": "#/$defs/ClashTarget",
                    "model": "#/$defs/ScopeTarget",
                    "paths": "#/$defs/PathsTarget",
                    "query": "#/$defs/QueryTarget",
                    "region": "#/$defs/RegionTarget",
                    "result": "#/$defs/ResultTarget",
                    "selection": "#/$defs/ScopeTarget",
                    "set": "#/$defs/SetTarget",
                    "visible": "#/$defs/ScopeTarget"
                  },
                  "propertyName": "kind"
                },
                "oneOf": [
                  {
                    "$ref": "#/$defs/ScopeTarget"
                  },
                  {
                    "$ref": "#/$defs/PathsTarget"
                  },
                  {
                    "$ref": "#/$defs/SetTarget"
                  },
                  {
                    "$ref": "#/$defs/ResultTarget"
                  },
                  {
                    "$ref": "#/$defs/QueryTarget"
                  },
                  {
                    "$ref": "#/$defs/ClashTarget"
                  },
                  {
                    "$ref": "#/$defs/RegionTarget"
                  }
                ]
              },
              "maxItems": 32,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Exclude Targets"
        },
        "style": {
          "anyOf": [
            {
              "$ref": "#/$defs/AppearanceStyle"
            },
            {
              "$ref": "#/$defs/Classification"
            }
          ],
          "title": "Style"
        },
        "priority": {
          "default": 0,
          "maximum": 100000,
          "minimum": -100000,
          "title": "Priority",
          "type": "integer"
        },
        "enabled": {
          "default": true,
          "title": "Enabled",
          "type": "boolean"
        }
      },
      "required": [
        "id",
        "target",
        "style"
      ],
      "title": "AppearanceRule",
      "type": "object"
    },
    "AppearanceStyle": {
      "additionalProperties": false,
      "properties": {
        "color": {
          "anyOf": [
            {
              "pattern": "^#[0-9A-Fa-f]{6}$",
              "type": "string"
            },
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "maximum": 255,
                  "minimum": 0,
                  "type": "integer"
                },
                {
                  "maximum": 255,
                  "minimum": 0,
                  "type": "integer"
                },
                {
                  "maximum": 255,
                  "minimum": 0,
                  "type": "integer"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Color"
        },
        "transparency_percent": {
          "anyOf": [
            {
              "maximum": 100,
              "minimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Transparency Percent"
        }
      },
      "title": "AppearanceStyle",
      "type": "object"
    },
    "ClashTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clash",
          "title": "Kind",
          "type": "string"
        },
        "clash_guid": {
          "minLength": 1,
          "title": "Clash Guid",
          "type": "string"
        },
        "test_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "scope": {
          "default": "elements",
          "enum": [
            "location",
            "elements"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "clash_guid"
      ],
      "title": "ClashTarget",
      "type": "object"
    },
    "Classification": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/PropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "mode": {
          "enum": [
            "categorical",
            "mapping",
            "ranges"
          ],
          "title": "Mode",
          "type": "string"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "$ref": "#/$defs/ValueStyle"
              },
              "maxItems": 256,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "ranges": {
          "anyOf": [
            {
              "items": {
                "$ref": "#/$defs/RangeStyle"
              },
              "maxItems": 256,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Ranges"
        },
        "missing_style": {
          "anyOf": [
            {
              "$ref": "#/$defs/AppearanceStyle"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "unmatched_style": {
          "anyOf": [
            {
              "$ref": "#/$defs/AppearanceStyle"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "binding",
        "mode"
      ],
      "title": "Classification",
      "type": "object"
    },
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "Create": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "create",
          "title": "Kind",
          "type": "string"
        },
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "rules": {
          "items": {
            "$ref": "#/$defs/AppearanceRule"
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Rules",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "name",
        "rules"
      ],
      "title": "Create",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "Delete": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "delete",
          "title": "Kind",
          "type": "string"
        },
        "profile_id": {
          "pattern": "^[0-9a-f]{32}$",
          "title": "Profile Id",
          "type": "string"
        },
        "expected_revision": {
          "minimum": 1,
          "title": "Expected Revision",
          "type": "integer"
        }
      },
      "required": [
        "kind",
        "profile_id",
        "expected_revision"
      ],
      "title": "Delete",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "Duplicate": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "duplicate",
          "title": "Kind",
          "type": "string"
        },
        "profile_id": {
          "pattern": "^[0-9a-f]{32}$",
          "title": "Profile Id",
          "type": "string"
        },
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "profile_id",
        "name"
      ],
      "title": "Duplicate",
      "type": "object"
    },
    "ElevationRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "elevation",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "ElevationRegion",
      "type": "object"
    },
    "Export": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "export",
          "title": "Kind",
          "type": "string"
        },
        "profile_id": {
          "pattern": "^[0-9a-f]{32}$",
          "title": "Profile Id",
          "type": "string"
        },
        "path": {
          "minLength": 1,
          "title": "Path",
          "type": "string"
        },
        "overwrite": {
          "default": false,
          "title": "Overwrite",
          "type": "boolean"
        }
      },
      "required": [
        "kind",
        "profile_id",
        "path"
      ],
      "title": "Export",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "Import": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "import",
          "title": "Kind",
          "type": "string"
        },
        "path": {
          "minLength": 1,
          "title": "Path",
          "type": "string"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        }
      },
      "required": [
        "kind",
        "path"
      ],
      "title": "Import",
      "type": "object"
    },
    "ItemRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "item_bounds",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ItemRegion",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PathsTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        },
        "expected_model_revision": {
          "minLength": 1,
          "title": "Expected Model Revision",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "path_ids",
        "expected_model_revision"
      ],
      "title": "PathsTarget",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "QueryTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "query",
          "title": "Kind",
          "type": "string"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind"
      ],
      "title": "QueryTarget",
      "type": "object"
    },
    "RangeStyle": {
      "additionalProperties": false,
      "properties": {
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "style": {
          "$ref": "#/$defs/AppearanceStyle"
        }
      },
      "required": [
        "min",
        "max",
        "style"
      ],
      "title": "RangeStyle",
      "type": "object"
    },
    "RegionTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "region",
          "title": "Kind",
          "type": "string"
        },
        "region": {
          "discriminator": {
            "mapping": {
              "elevation": "#/$defs/ElevationRegion",
              "item_bounds": "#/$defs/ItemRegion",
              "xyz": "#/$defs/XYZRegion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/XYZRegion"
            },
            {
              "$ref": "#/$defs/ItemRegion"
            },
            {
              "$ref": "#/$defs/ElevationRegion"
            }
          ],
          "title": "Region"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        }
      },
      "required": [
        "kind",
        "region"
      ],
      "title": "RegionTarget",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "ResultTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "ResultTarget",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "ScopeTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "model",
            "visible",
            "selection"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "ScopeTarget",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SetTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "set",
          "title": "Kind",
          "type": "string"
        },
        "reference": {
          "anyOf": [
            {
              "$ref": "#/$defs/SetGuid"
            },
            {
              "$ref": "#/$defs/SetName"
            }
          ],
          "title": "Reference"
        }
      },
      "required": [
        "kind",
        "reference"
      ],
      "title": "SetTarget",
      "type": "object"
    },
    "Update": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "update",
          "title": "Kind",
          "type": "string"
        },
        "profile_id": {
          "pattern": "^[0-9a-f]{32}$",
          "title": "Profile Id",
          "type": "string"
        },
        "expected_revision": {
          "minimum": 1,
          "title": "Expected Revision",
          "type": "integer"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "rules": {
          "anyOf": [
            {
              "items": {
                "$ref": "#/$defs/AppearanceRule"
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Rules"
        }
      },
      "required": [
        "kind",
        "profile_id",
        "expected_revision"
      ],
      "title": "Update",
      "type": "object"
    },
    "ValueStyle": {
      "additionalProperties": false,
      "properties": {
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            }
          ],
          "title": "Value"
        },
        "style": {
          "$ref": "#/$defs/AppearanceStyle"
        }
      },
      "required": [
        "value",
        "style"
      ],
      "title": "ValueStyle",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    },
    "XYZRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "xyz",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "XYZRegion",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "create": "#/$defs/Create",
              "delete": "#/$defs/Delete",
              "duplicate": "#/$defs/Duplicate",
              "export": "#/$defs/Export",
              "import": "#/$defs/Import",
              "update": "#/$defs/Update"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Create"
            },
            {
              "$ref": "#/$defs/Update"
            },
            {
              "$ref": "#/$defs/Duplicate"
            },
            {
              "$ref": "#/$defs/Delete"
            },
            {
              "$ref": "#/$defs/Import"
            },
            {
              "$ref": "#/$defs/Export"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Request"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    }
  },
  "title": "navis_appearance_profile_manageArguments",
  "type": "object"
}
```

## `navis_appearance_reset`

Preview clearing selected permanent materials or restoring an appearance operation. Confirm a federation-wide reset in both calls.

```json
{
  "$defs": {
    "ClashTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clash",
          "title": "Kind",
          "type": "string"
        },
        "clash_guid": {
          "minLength": 1,
          "title": "Clash Guid",
          "type": "string"
        },
        "test_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "scope": {
          "default": "elements",
          "enum": [
            "location",
            "elements"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "clash_guid"
      ],
      "title": "ClashTarget",
      "type": "object"
    },
    "ClearAll": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clear_all",
          "title": "Kind",
          "type": "string"
        },
        "confirm_global": {
          "const": true,
          "title": "Confirm Global",
          "type": "boolean"
        }
      },
      "required": [
        "kind",
        "confirm_global"
      ],
      "title": "ClearAll",
      "type": "object"
    },
    "ClearTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clear_target",
          "title": "Kind",
          "type": "string"
        },
        "target": {
          "discriminator": {
            "mapping": {
              "clash": "#/$defs/ClashTarget",
              "model": "#/$defs/ScopeTarget",
              "paths": "#/$defs/PathsTarget",
              "query": "#/$defs/QueryTarget",
              "region": "#/$defs/RegionTarget",
              "result": "#/$defs/ResultTarget",
              "selection": "#/$defs/ScopeTarget",
              "set": "#/$defs/SetTarget",
              "visible": "#/$defs/ScopeTarget"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ScopeTarget"
            },
            {
              "$ref": "#/$defs/PathsTarget"
            },
            {
              "$ref": "#/$defs/SetTarget"
            },
            {
              "$ref": "#/$defs/ResultTarget"
            },
            {
              "$ref": "#/$defs/QueryTarget"
            },
            {
              "$ref": "#/$defs/ClashTarget"
            },
            {
              "$ref": "#/$defs/RegionTarget"
            }
          ],
          "title": "Target"
        }
      },
      "required": [
        "kind",
        "target"
      ],
      "title": "ClearTarget",
      "type": "object"
    },
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "ElevationRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "elevation",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "ElevationRegion",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "ItemRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "item_bounds",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ItemRegion",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PathsTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        },
        "expected_model_revision": {
          "minLength": 1,
          "title": "Expected Model Revision",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "path_ids",
        "expected_model_revision"
      ],
      "title": "PathsTarget",
      "type": "object"
    },
    "QueryTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "query",
          "title": "Kind",
          "type": "string"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind"
      ],
      "title": "QueryTarget",
      "type": "object"
    },
    "RegionTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "region",
          "title": "Kind",
          "type": "string"
        },
        "region": {
          "discriminator": {
            "mapping": {
              "elevation": "#/$defs/ElevationRegion",
              "item_bounds": "#/$defs/ItemRegion",
              "xyz": "#/$defs/XYZRegion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/XYZRegion"
            },
            {
              "$ref": "#/$defs/ItemRegion"
            },
            {
              "$ref": "#/$defs/ElevationRegion"
            }
          ],
          "title": "Region"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        }
      },
      "required": [
        "kind",
        "region"
      ],
      "title": "RegionTarget",
      "type": "object"
    },
    "RestoreAppearance": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "restore_operation",
          "title": "Kind",
          "type": "string"
        },
        "appearance_operation_id": {
          "minLength": 1,
          "title": "Appearance Operation Id",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "appearance_operation_id"
      ],
      "title": "RestoreAppearance",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "ResultTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "ResultTarget",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "ScopeTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "model",
            "visible",
            "selection"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "ScopeTarget",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SetTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "set",
          "title": "Kind",
          "type": "string"
        },
        "reference": {
          "anyOf": [
            {
              "$ref": "#/$defs/SetGuid"
            },
            {
              "$ref": "#/$defs/SetName"
            }
          ],
          "title": "Reference"
        }
      },
      "required": [
        "kind",
        "reference"
      ],
      "title": "SetTarget",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    },
    "XYZRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "xyz",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "XYZRegion",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "clear_all": "#/$defs/ClearAll",
              "clear_target": "#/$defs/ClearTarget",
              "restore_operation": "#/$defs/RestoreAppearance"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ClearTarget"
            },
            {
              "$ref": "#/$defs/ClearAll"
            },
            {
              "$ref": "#/$defs/RestoreAppearance"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Request"
    },
    "confirm_global": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Confirm Global"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_appearance_resetArguments",
  "type": "object"
}
```

## `navis_apply_clash_rules`

Marca con un estado los cruces cuyos dos lados casan un par a ignorar.

Es el triaje explícito: el llamador nombra los pares y sus conjuntos, a
diferencia de `navis_run_rules_workflow`, que los deriva del perfil.

`sets_index`: {"EST": {"scope_model_contains": "-EST-",
                       "category_ids": ["-2000011"]}, ...}
`pairs`: [{"test": "EST vs HID", "a": "EST", "b": "HID"}]

Un par casa en cualquiera de los dos sentidos. Con `only_new=True` solo
toca los cruces en estado New, que es lo que hace la repetición inocua:
lo ya aprobado no se vuelve a tocar.

```json
{
  "properties": {
    "pairs": {
      "items": {
        "additionalProperties": true,
        "type": "object"
      },
      "title": "Pairs",
      "type": "array"
    },
    "sets_index": {
      "additionalProperties": true,
      "title": "Sets Index",
      "type": "object"
    },
    "status": {
      "default": "Approved",
      "title": "Status",
      "type": "string"
    },
    "only_new": {
      "default": true,
      "title": "Only New",
      "type": "boolean"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    }
  },
  "required": [
    "pairs",
    "sets_index"
  ],
  "title": "navis_apply_clash_rulesArguments",
  "type": "object"
}
```

## `navis_apply_groups`

Escribe los problemas calculados como grupos de clash en Navisworks.

Es lo que hace que el análisis aterrice en el .nwf que el equipo abre, en
vez de quedarse en un reporte aparte. Los nombres llevan prioridad y
responsable para que la lista sea legible dentro de Clash Detective.

Idempotente: el complemento reutiliza un grupo que ya exista con el mismo
nombre en lugar de duplicarlo, y `idempotency_key` hace que un reintento
devuelva el resultado original sin volver a tocar el documento.

```json
{
  "properties": {
    "limit": {
      "default": 30,
      "title": "Limit",
      "type": "integer"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    }
  },
  "title": "navis_apply_groupsArguments",
  "type": "object"
}
```

## `navis_audit_models`

Paso 0 — audita los modelos anexados ANTES de coordinar.

Comprueba co-ubicación por caja envolvente (un modelo publicado sin las
coordenadas compartidas correctas queda a kilómetros y TODOS sus tests dan
cero: el falso verde más peligroso de la coordinación), la nomenclatura
BEP, y la pureza de cada vista de coordinación — muros dentro del modelo
eléctrico delatan una plantilla de vista sin filtrar en el Revit de origen.

No modifica nada.

```json
{
  "properties": {
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_audit_modelsArguments",
  "type": "object"
}
```

## `navis_build_clash_matrix`

Genera la suite completa de tests disciplina contra disciplina.

Cada par recibe el tipo (Hard / HardConservative / Clearance) y la
tolerancia que dicta el perfil — estructura contra instalaciones a 1 mm,
holguras de mantenimiento a 50 mm.

Usa los conjuntos de selección que YA tiene el documento, emparejando el
nombre de cada uno con una especialidad. Un equipo que coordina ya los
tiene hechos, y construir otros paralelos obliga a recorrer el modelo
entero — que es lento y no hace falta. Si existe un conjunto `<prefijo> -
<CÓDIGO>` se usa ese y se ignoran los del proyecto para esa especialidad.

Los pares que no se pueden armar salen en `skipped` con el motivo: que no
se comparara estructura contra sanitaria y que no haya sanitaria en el
modelo son cosas distintas.

```json
{
  "$defs": {
    "ClashPair": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "maxLength": 256,
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "sets_a": {
          "items": {
            "$ref": "#/$defs/GuidRef"
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets A",
          "type": "array"
        },
        "sets_b": {
          "items": {
            "$ref": "#/$defs/GuidRef"
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets B",
          "type": "array"
        },
        "type": {
          "default": "Hard",
          "enum": [
            "Hard",
            "HardConservative",
            "Clearance",
            "Duplicates"
          ],
          "title": "Type",
          "type": "string"
        },
        "tolerance_m": {
          "default": 0.001,
          "minimum": 0,
          "title": "Tolerance M",
          "type": "number"
        }
      },
      "required": [
        "name",
        "sets_a",
        "sets_b"
      ],
      "title": "ClashPair",
      "type": "object"
    },
    "GuidRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "GuidRef",
      "type": "object"
    }
  },
  "properties": {
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "prefix": {
      "default": "NC",
      "title": "Prefix",
      "type": "string"
    },
    "replace_existing": {
      "default": false,
      "title": "Replace Existing",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    },
    "pairs": {
      "anyOf": [
        {
          "items": {
            "$ref": "#/$defs/ClashPair"
          },
          "maxItems": 128,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Pairs"
    }
  },
  "title": "navis_build_clash_matrixArguments",
  "type": "object"
}
```

## `navis_build_search_sets`

Crea carpetas de search sets definidos por criterio, no por lista.

Complementa `navis_build_sets`, no lo reemplaza: aquel congela QUÉ
elementos se probaron, para que dos corridas de la matriz sigan siendo
comparables; éste guarda la REGLA, de modo que la plantilla sobreviva a
una actualización del federado. Ancla: alcance por modelo
(`scope_model_contains`) y la categoría de Revit. En un NWC exportado
localmente desde Revit usa `{"tab": "Element", "property": "Category",
"value": "Walls"}` con el nombre en el idioma del Revit que publicó;
`CategoryId` solo existe en los agregados de ACC y en un NWC local captura
cero. Navisworks une las condiciones de un set con Y: un set por valor.

Un set que no captura nada se reporta en `empty_sets` con su causa
probable y la llamada no sale `completed`. «created/updated/unchanged» se
deciden releyendo el GUID de cada carpeta antes y después; una carpeta
que no se pudo reemplazar sale en `blocked` y sus sets en `stale_sets`.

`folders`: [{"folder": "MEP", "scope_model_contains": "-MEP-",
             "sets": [{"name": "Tubería", ...criterios}]}]

Con `replace_existing=False` una carpeta que ya existe se respeta en vez
de recrearse: los clash tests la referencian, y recrearla rompería el
enlace y borraría resultados corridos.

```json
{
  "properties": {
    "folders": {
      "items": {
        "additionalProperties": true,
        "type": "object"
      },
      "title": "Folders",
      "type": "array"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "replace_existing": {
      "default": true,
      "title": "Replace Existing",
      "type": "boolean"
    },
    "observe_categories": {
      "default": false,
      "title": "Observe Categories",
      "type": "boolean"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    }
  },
  "required": [
    "folders"
  ],
  "title": "navis_build_search_setsArguments",
  "type": "object"
}
```

## `navis_build_sets`

Crea un conjunto de selección explícito por disciplina.

Conjuntos explícitos y no de búsqueda, a propósito: un search set se
reevalúa cuando cambia el modelo, y entonces dos corridas de la matriz
dejan de ser comparables. Un conjunto explícito es una declaración
congelada y auditable de qué se probó.

Con dry_run=True (por defecto) solo reporta cuántos elementos caerían en
cada disciplina.

```json
{
  "properties": {
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "prefix": {
      "default": "NC",
      "title": "Prefix",
      "type": "string"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    }
  },
  "title": "navis_build_setsArguments",
  "type": "object"
}
```

## `navis_camera_fit`

Frame live bounds with a per-edge margin. Use selection, a saved set, a complete result, a clash or world bounds.

```json
{
  "$defs": {
    "Angles": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "euler",
          "title": "Kind",
          "type": "string"
        },
        "yaw_deg": {
          "default": 0,
          "title": "Yaw Deg",
          "type": "number"
        },
        "pitch_deg": {
          "default": 0,
          "title": "Pitch Deg",
          "type": "number"
        },
        "roll_deg": {
          "default": 0,
          "title": "Roll Deg",
          "type": "number"
        }
      },
      "required": [
        "kind"
      ],
      "title": "Angles",
      "type": "object"
    },
    "BoxTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "box",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "default": "m",
          "minLength": 1,
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max"
      ],
      "title": "BoxTarget",
      "type": "object"
    },
    "ClashTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clash",
          "title": "Kind",
          "type": "string"
        },
        "clash_guid": {
          "minLength": 1,
          "title": "Clash Guid",
          "type": "string"
        },
        "test_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "scope": {
          "default": "elements",
          "enum": [
            "location",
            "elements"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "clash_guid"
      ],
      "title": "ClashTarget",
      "type": "object"
    },
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "Direction": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "direction",
          "title": "Kind",
          "type": "string"
        },
        "direction": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Direction",
          "type": "array"
        },
        "up": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Up"
        }
      },
      "required": [
        "kind",
        "direction"
      ],
      "title": "Direction",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "ElevationRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "elevation",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "ElevationRegion",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "ItemRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "item_bounds",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ItemRegion",
      "type": "object"
    },
    "LookAt": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "look_at",
          "title": "Kind",
          "type": "string"
        },
        "target": {
          "discriminator": {
            "mapping": {
              "box": "#/$defs/BoxTarget",
              "clash": "#/$defs/ClashTarget",
              "model": "#/$defs/ScopeTarget",
              "paths": "#/$defs/PathsTarget",
              "point": "#/$defs/PointTarget",
              "query": "#/$defs/QueryTarget",
              "region": "#/$defs/RegionTarget",
              "result": "#/$defs/ResultTarget",
              "selection": "#/$defs/ScopeTarget",
              "set": "#/$defs/SetTarget",
              "visible": "#/$defs/ScopeTarget"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ScopeTarget"
            },
            {
              "$ref": "#/$defs/PathsTarget"
            },
            {
              "$ref": "#/$defs/SetTarget"
            },
            {
              "$ref": "#/$defs/ResultTarget"
            },
            {
              "$ref": "#/$defs/QueryTarget"
            },
            {
              "$ref": "#/$defs/ClashTarget"
            },
            {
              "$ref": "#/$defs/RegionTarget"
            },
            {
              "$ref": "#/$defs/PointTarget"
            },
            {
              "$ref": "#/$defs/BoxTarget"
            }
          ],
          "title": "Target"
        },
        "up": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Up"
        }
      },
      "required": [
        "kind",
        "target"
      ],
      "title": "LookAt",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PathsTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        },
        "expected_model_revision": {
          "minLength": 1,
          "title": "Expected Model Revision",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "path_ids",
        "expected_model_revision"
      ],
      "title": "PathsTarget",
      "type": "object"
    },
    "PointTarget": {
      "additionalProperties": false,
      "properties": {
        "xyz": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyz",
          "type": "array"
        },
        "frame": {
          "default": "world",
          "enum": [
            "world",
            "document"
          ],
          "title": "Frame",
          "type": "string"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        },
        "kind": {
          "const": "point",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "xyz",
        "kind"
      ],
      "title": "PointTarget",
      "type": "object"
    },
    "Preset": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "preset",
          "title": "Kind",
          "type": "string"
        },
        "name": {
          "enum": [
            "top",
            "bottom",
            "front",
            "back",
            "left",
            "right",
            "iso"
          ],
          "title": "Name",
          "type": "string"
        },
        "octant": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                },
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                },
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Octant"
        }
      },
      "required": [
        "kind",
        "name"
      ],
      "title": "Preset",
      "type": "object"
    },
    "Quaternion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "quaternion",
          "title": "Kind",
          "type": "string"
        },
        "xyzw": {
          "maxItems": 4,
          "minItems": 4,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyzw",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "xyzw"
      ],
      "title": "Quaternion",
      "type": "object"
    },
    "QueryTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "query",
          "title": "Kind",
          "type": "string"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind"
      ],
      "title": "QueryTarget",
      "type": "object"
    },
    "RegionTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "region",
          "title": "Kind",
          "type": "string"
        },
        "region": {
          "discriminator": {
            "mapping": {
              "elevation": "#/$defs/ElevationRegion",
              "item_bounds": "#/$defs/ItemRegion",
              "xyz": "#/$defs/XYZRegion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/XYZRegion"
            },
            {
              "$ref": "#/$defs/ItemRegion"
            },
            {
              "$ref": "#/$defs/ElevationRegion"
            }
          ],
          "title": "Region"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        }
      },
      "required": [
        "kind",
        "region"
      ],
      "title": "RegionTarget",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "ResultTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "ResultTarget",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "ScopeTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "model",
            "visible",
            "selection"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "ScopeTarget",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SetTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "set",
          "title": "Kind",
          "type": "string"
        },
        "reference": {
          "anyOf": [
            {
              "$ref": "#/$defs/SetGuid"
            },
            {
              "$ref": "#/$defs/SetName"
            }
          ],
          "title": "Reference"
        }
      },
      "required": [
        "kind",
        "reference"
      ],
      "title": "SetTarget",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    },
    "XYZRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "xyz",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "XYZRegion",
      "type": "object"
    }
  },
  "properties": {
    "target": {
      "discriminator": {
        "mapping": {
          "box": "#/$defs/BoxTarget",
          "clash": "#/$defs/ClashTarget",
          "model": "#/$defs/ScopeTarget",
          "paths": "#/$defs/PathsTarget",
          "point": "#/$defs/PointTarget",
          "query": "#/$defs/QueryTarget",
          "region": "#/$defs/RegionTarget",
          "result": "#/$defs/ResultTarget",
          "selection": "#/$defs/ScopeTarget",
          "set": "#/$defs/SetTarget",
          "visible": "#/$defs/ScopeTarget"
        },
        "propertyName": "kind"
      },
      "oneOf": [
        {
          "$ref": "#/$defs/ScopeTarget"
        },
        {
          "$ref": "#/$defs/PathsTarget"
        },
        {
          "$ref": "#/$defs/SetTarget"
        },
        {
          "$ref": "#/$defs/ResultTarget"
        },
        {
          "$ref": "#/$defs/QueryTarget"
        },
        {
          "$ref": "#/$defs/ClashTarget"
        },
        {
          "$ref": "#/$defs/RegionTarget"
        },
        {
          "$ref": "#/$defs/PointTarget"
        },
        {
          "$ref": "#/$defs/BoxTarget"
        }
      ],
      "title": "Target"
    },
    "orientation": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "direction": "#/$defs/Direction",
              "euler": "#/$defs/Angles",
              "look_at": "#/$defs/LookAt",
              "preset": "#/$defs/Preset",
              "quaternion": "#/$defs/Quaternion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Preset"
            },
            {
              "$ref": "#/$defs/Direction"
            },
            {
              "$ref": "#/$defs/LookAt"
            },
            {
              "$ref": "#/$defs/Angles"
            },
            {
              "$ref": "#/$defs/Quaternion"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Orientation"
    },
    "margin": {
      "default": 0.1,
      "exclusiveMaximum": 0.5,
      "minimum": 0,
      "title": "Margin",
      "type": "number"
    },
    "include_hidden": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Include Hidden"
    },
    "bounds_mode": {
      "default": "unclipped",
      "enum": [
        "unclipped",
        "section_intersection"
      ],
      "title": "Bounds Mode",
      "type": "string"
    },
    "expected_camera_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Camera State Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "target"
  ],
  "title": "navis_camera_fitArguments",
  "type": "object"
}
```

## `navis_camera_get_state`

Read the active 3D camera in federation-world metres. Optionally keep a restore snapshot for this view.

```json
{
  "properties": {
    "capture": {
      "default": false,
      "title": "Capture",
      "type": "boolean"
    }
  },
  "title": "navis_camera_get_stateArguments",
  "type": "object"
}
```

## `navis_camera_move`

Move in federation or camera axes, pan parallel to the image plane, or magnify by a positive zoom factor.

```json
{
  "$defs": {
    "CameraMotion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "translate_camera",
          "title": "Kind",
          "type": "string"
        },
        "right": {
          "default": 0,
          "title": "Right",
          "type": "number"
        },
        "up": {
          "default": 0,
          "title": "Up",
          "type": "number"
        },
        "forward": {
          "default": 0,
          "title": "Forward",
          "type": "number"
        },
        "unit": {
          "default": "m",
          "minLength": 1,
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CameraMotion",
      "type": "object"
    },
    "Pan": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "pan",
          "title": "Kind",
          "type": "string"
        },
        "right": {
          "default": 0,
          "title": "Right",
          "type": "number"
        },
        "up": {
          "default": 0,
          "title": "Up",
          "type": "number"
        },
        "unit": {
          "default": "m",
          "minLength": 1,
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "Pan",
      "type": "object"
    },
    "WorldMotion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "translate_world",
          "title": "Kind",
          "type": "string"
        },
        "delta": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Delta",
          "type": "array"
        },
        "unit": {
          "default": "m",
          "minLength": 1,
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "delta"
      ],
      "title": "WorldMotion",
      "type": "object"
    },
    "Zoom": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "zoom",
          "title": "Kind",
          "type": "string"
        },
        "factor": {
          "exclusiveMinimum": 0,
          "title": "Factor",
          "type": "number"
        }
      },
      "required": [
        "kind",
        "factor"
      ],
      "title": "Zoom",
      "type": "object"
    }
  },
  "properties": {
    "motion": {
      "discriminator": {
        "mapping": {
          "pan": "#/$defs/Pan",
          "translate_camera": "#/$defs/CameraMotion",
          "translate_world": "#/$defs/WorldMotion",
          "zoom": "#/$defs/Zoom"
        },
        "propertyName": "kind"
      },
      "oneOf": [
        {
          "$ref": "#/$defs/WorldMotion"
        },
        {
          "$ref": "#/$defs/Pan"
        },
        {
          "$ref": "#/$defs/CameraMotion"
        },
        {
          "$ref": "#/$defs/Zoom"
        }
      ],
      "title": "Motion"
    },
    "expected_camera_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Camera State Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "required": [
    "motion"
  ],
  "title": "navis_camera_moveArguments",
  "type": "object"
}
```

## `navis_camera_orbit`

Rotate around live target bounds or the current focal point at a fixed distance. Angles are in degrees.

```json
{
  "$defs": {
    "BoxTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "box",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "default": "m",
          "minLength": 1,
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max"
      ],
      "title": "BoxTarget",
      "type": "object"
    },
    "ClashTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clash",
          "title": "Kind",
          "type": "string"
        },
        "clash_guid": {
          "minLength": 1,
          "title": "Clash Guid",
          "type": "string"
        },
        "test_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "scope": {
          "default": "elements",
          "enum": [
            "location",
            "elements"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "clash_guid"
      ],
      "title": "ClashTarget",
      "type": "object"
    },
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "ElevationRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "elevation",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "ElevationRegion",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "ItemRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "item_bounds",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ItemRegion",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PathsTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        },
        "expected_model_revision": {
          "minLength": 1,
          "title": "Expected Model Revision",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "path_ids",
        "expected_model_revision"
      ],
      "title": "PathsTarget",
      "type": "object"
    },
    "PointTarget": {
      "additionalProperties": false,
      "properties": {
        "xyz": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyz",
          "type": "array"
        },
        "frame": {
          "default": "world",
          "enum": [
            "world",
            "document"
          ],
          "title": "Frame",
          "type": "string"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        },
        "kind": {
          "const": "point",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "xyz",
        "kind"
      ],
      "title": "PointTarget",
      "type": "object"
    },
    "QueryTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "query",
          "title": "Kind",
          "type": "string"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind"
      ],
      "title": "QueryTarget",
      "type": "object"
    },
    "RegionTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "region",
          "title": "Kind",
          "type": "string"
        },
        "region": {
          "discriminator": {
            "mapping": {
              "elevation": "#/$defs/ElevationRegion",
              "item_bounds": "#/$defs/ItemRegion",
              "xyz": "#/$defs/XYZRegion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/XYZRegion"
            },
            {
              "$ref": "#/$defs/ItemRegion"
            },
            {
              "$ref": "#/$defs/ElevationRegion"
            }
          ],
          "title": "Region"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        }
      },
      "required": [
        "kind",
        "region"
      ],
      "title": "RegionTarget",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "ResultTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "ResultTarget",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "ScopeTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "model",
            "visible",
            "selection"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "ScopeTarget",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SetTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "set",
          "title": "Kind",
          "type": "string"
        },
        "reference": {
          "anyOf": [
            {
              "$ref": "#/$defs/SetGuid"
            },
            {
              "$ref": "#/$defs/SetName"
            }
          ],
          "title": "Reference"
        }
      },
      "required": [
        "kind",
        "reference"
      ],
      "title": "SetTarget",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    },
    "XYZRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "xyz",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "XYZRegion",
      "type": "object"
    }
  },
  "properties": {
    "pivot": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "box": "#/$defs/BoxTarget",
              "clash": "#/$defs/ClashTarget",
              "model": "#/$defs/ScopeTarget",
              "paths": "#/$defs/PathsTarget",
              "point": "#/$defs/PointTarget",
              "query": "#/$defs/QueryTarget",
              "region": "#/$defs/RegionTarget",
              "result": "#/$defs/ResultTarget",
              "selection": "#/$defs/ScopeTarget",
              "set": "#/$defs/SetTarget",
              "visible": "#/$defs/ScopeTarget"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ScopeTarget"
            },
            {
              "$ref": "#/$defs/PathsTarget"
            },
            {
              "$ref": "#/$defs/SetTarget"
            },
            {
              "$ref": "#/$defs/ResultTarget"
            },
            {
              "$ref": "#/$defs/QueryTarget"
            },
            {
              "$ref": "#/$defs/ClashTarget"
            },
            {
              "$ref": "#/$defs/RegionTarget"
            },
            {
              "$ref": "#/$defs/PointTarget"
            },
            {
              "$ref": "#/$defs/BoxTarget"
            }
          ]
        },
        {
          "const": "focal_point",
          "type": "string"
        }
      ],
      "title": "Pivot"
    },
    "azimuth_deg": {
      "default": 0,
      "title": "Azimuth Deg",
      "type": "number"
    },
    "elevation_deg": {
      "default": 0,
      "title": "Elevation Deg",
      "type": "number"
    },
    "mode": {
      "default": "world_up",
      "enum": [
        "world_up",
        "free"
      ],
      "title": "Mode",
      "type": "string"
    },
    "world_up": {
      "anyOf": [
        {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "World Up"
    },
    "expected_camera_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Camera State Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "required": [
    "pivot"
  ],
  "title": "navis_camera_orbitArguments",
  "type": "object"
}
```

## `navis_camera_restore`

Restore the previous MCP camera or a captured snapshot in the current active view.

```json
{
  "properties": {
    "previous": {
      "default": false,
      "title": "Previous",
      "type": "boolean"
    },
    "snapshot_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Snapshot Id"
    },
    "expected_camera_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Camera State Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_camera_restoreArguments",
  "type": "object"
}
```

## `navis_camera_set_pose`

Place or orient a 3D camera. Position, look-at target and projection can be set independently. Presets use federation axes.

```json
{
  "$defs": {
    "Angles": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "euler",
          "title": "Kind",
          "type": "string"
        },
        "yaw_deg": {
          "default": 0,
          "title": "Yaw Deg",
          "type": "number"
        },
        "pitch_deg": {
          "default": 0,
          "title": "Pitch Deg",
          "type": "number"
        },
        "roll_deg": {
          "default": 0,
          "title": "Roll Deg",
          "type": "number"
        }
      },
      "required": [
        "kind"
      ],
      "title": "Angles",
      "type": "object"
    },
    "BoxTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "box",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "default": "m",
          "minLength": 1,
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max"
      ],
      "title": "BoxTarget",
      "type": "object"
    },
    "ClashTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clash",
          "title": "Kind",
          "type": "string"
        },
        "clash_guid": {
          "minLength": 1,
          "title": "Clash Guid",
          "type": "string"
        },
        "test_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "scope": {
          "default": "elements",
          "enum": [
            "location",
            "elements"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "clash_guid"
      ],
      "title": "ClashTarget",
      "type": "object"
    },
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "Direction": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "direction",
          "title": "Kind",
          "type": "string"
        },
        "direction": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Direction",
          "type": "array"
        },
        "up": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Up"
        }
      },
      "required": [
        "kind",
        "direction"
      ],
      "title": "Direction",
      "type": "object"
    },
    "Display": {
      "additionalProperties": false,
      "properties": {
        "render_style": {
          "anyOf": [
            {
              "enum": [
                "shaded",
                "wireframe",
                "hidden_line",
                "preview",
                "full_render"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Render Style"
        },
        "lighting": {
          "anyOf": [
            {
              "enum": [
                "headlight",
                "scene",
                "full",
                "none"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Lighting"
        }
      },
      "title": "Display",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "ElevationRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "elevation",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "ElevationRegion",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "ItemRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "item_bounds",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ItemRegion",
      "type": "object"
    },
    "LookAt": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "look_at",
          "title": "Kind",
          "type": "string"
        },
        "target": {
          "discriminator": {
            "mapping": {
              "box": "#/$defs/BoxTarget",
              "clash": "#/$defs/ClashTarget",
              "model": "#/$defs/ScopeTarget",
              "paths": "#/$defs/PathsTarget",
              "point": "#/$defs/PointTarget",
              "query": "#/$defs/QueryTarget",
              "region": "#/$defs/RegionTarget",
              "result": "#/$defs/ResultTarget",
              "selection": "#/$defs/ScopeTarget",
              "set": "#/$defs/SetTarget",
              "visible": "#/$defs/ScopeTarget"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ScopeTarget"
            },
            {
              "$ref": "#/$defs/PathsTarget"
            },
            {
              "$ref": "#/$defs/SetTarget"
            },
            {
              "$ref": "#/$defs/ResultTarget"
            },
            {
              "$ref": "#/$defs/QueryTarget"
            },
            {
              "$ref": "#/$defs/ClashTarget"
            },
            {
              "$ref": "#/$defs/RegionTarget"
            },
            {
              "$ref": "#/$defs/PointTarget"
            },
            {
              "$ref": "#/$defs/BoxTarget"
            }
          ],
          "title": "Target"
        },
        "up": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Up"
        }
      },
      "required": [
        "kind",
        "target"
      ],
      "title": "LookAt",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PathsTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        },
        "expected_model_revision": {
          "minLength": 1,
          "title": "Expected Model Revision",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "path_ids",
        "expected_model_revision"
      ],
      "title": "PathsTarget",
      "type": "object"
    },
    "Point": {
      "additionalProperties": false,
      "properties": {
        "xyz": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyz",
          "type": "array"
        },
        "frame": {
          "default": "world",
          "enum": [
            "world",
            "document"
          ],
          "title": "Frame",
          "type": "string"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "xyz"
      ],
      "title": "Point",
      "type": "object"
    },
    "PointTarget": {
      "additionalProperties": false,
      "properties": {
        "xyz": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyz",
          "type": "array"
        },
        "frame": {
          "default": "world",
          "enum": [
            "world",
            "document"
          ],
          "title": "Frame",
          "type": "string"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        },
        "kind": {
          "const": "point",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "xyz",
        "kind"
      ],
      "title": "PointTarget",
      "type": "object"
    },
    "Preset": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "preset",
          "title": "Kind",
          "type": "string"
        },
        "name": {
          "enum": [
            "top",
            "bottom",
            "front",
            "back",
            "left",
            "right",
            "iso"
          ],
          "title": "Name",
          "type": "string"
        },
        "octant": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                },
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                },
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Octant"
        }
      },
      "required": [
        "kind",
        "name"
      ],
      "title": "Preset",
      "type": "object"
    },
    "Quaternion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "quaternion",
          "title": "Kind",
          "type": "string"
        },
        "xyzw": {
          "maxItems": 4,
          "minItems": 4,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyzw",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "xyzw"
      ],
      "title": "Quaternion",
      "type": "object"
    },
    "QueryTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "query",
          "title": "Kind",
          "type": "string"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind"
      ],
      "title": "QueryTarget",
      "type": "object"
    },
    "RegionTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "region",
          "title": "Kind",
          "type": "string"
        },
        "region": {
          "discriminator": {
            "mapping": {
              "elevation": "#/$defs/ElevationRegion",
              "item_bounds": "#/$defs/ItemRegion",
              "xyz": "#/$defs/XYZRegion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/XYZRegion"
            },
            {
              "$ref": "#/$defs/ItemRegion"
            },
            {
              "$ref": "#/$defs/ElevationRegion"
            }
          ],
          "title": "Region"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        }
      },
      "required": [
        "kind",
        "region"
      ],
      "title": "RegionTarget",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "ResultTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "ResultTarget",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "ScopeTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "model",
            "visible",
            "selection"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "ScopeTarget",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SetTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "set",
          "title": "Kind",
          "type": "string"
        },
        "reference": {
          "anyOf": [
            {
              "$ref": "#/$defs/SetGuid"
            },
            {
              "$ref": "#/$defs/SetName"
            }
          ],
          "title": "Reference"
        }
      },
      "required": [
        "kind",
        "reference"
      ],
      "title": "SetTarget",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    },
    "XYZRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "xyz",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "XYZRegion",
      "type": "object"
    }
  },
  "properties": {
    "position": {
      "anyOf": [
        {
          "$ref": "#/$defs/Point"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "orientation": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "direction": "#/$defs/Direction",
              "euler": "#/$defs/Angles",
              "look_at": "#/$defs/LookAt",
              "preset": "#/$defs/Preset",
              "quaternion": "#/$defs/Quaternion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Preset"
            },
            {
              "$ref": "#/$defs/Direction"
            },
            {
              "$ref": "#/$defs/LookAt"
            },
            {
              "$ref": "#/$defs/Angles"
            },
            {
              "$ref": "#/$defs/Quaternion"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Orientation"
    },
    "projection": {
      "anyOf": [
        {
          "enum": [
            "perspective",
            "orthographic"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Projection"
    },
    "vertical_fov_deg": {
      "anyOf": [
        {
          "exclusiveMinimum": 0,
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Vertical Fov Deg"
    },
    "ortho_height_m": {
      "anyOf": [
        {
          "exclusiveMinimum": 0,
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Ortho Height M"
    },
    "focal_point": {
      "anyOf": [
        {
          "$ref": "#/$defs/Point"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "preserve_framing": {
      "default": true,
      "title": "Preserve Framing",
      "type": "boolean"
    },
    "display": {
      "anyOf": [
        {
          "$ref": "#/$defs/Display"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "expected_camera_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Camera State Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_camera_set_poseArguments",
  "type": "object"
}
```

## `navis_cancel_job`

Cancela un trabajo, cuando cancelarlo es realmente seguro.

Uno que sigue en cola no ha tocado el documento: se descarta y ya. Uno en
curso está dentro de una llamada del API en el hilo de UI y no existe
interrupción soportada — abortar el hilo corrompe el documento en vez de
detener el trabajo. Si el paso recorre unidades, se detiene en el próximo
límite seguro y reporta «partial»; si es atómico, se te dice que no se
puede y que terminará solo.

```json
{
  "properties": {
    "job_id": {
      "title": "Job Id",
      "type": "string"
    }
  },
  "required": [
    "job_id"
  ],
  "title": "navis_cancel_jobArguments",
  "type": "object"
}
```

## `navis_capabilities`

Qué sabe hacer el complemento instalado, antes de pedírselo.

Versión de contrato, rutas disponibles, operaciones soportadas, versión de
Navisworks, si puede guardar y guardar como, si admite trabajos asíncronos
y qué versión de esquema de perfil lee.

El servidor MCP y el complemento se actualizan por separado, así que
consultar esto es lo que convierte «unknown_route» en «actualiza el
complemento a esta versión».

```json
{
  "properties": {
    "refresh": {
      "default": false,
      "title": "Refresh",
      "type": "boolean"
    }
  },
  "title": "navis_capabilitiesArguments",
  "type": "object"
}
```

## `navis_clash_image`

Renderiza UNA interferencia y dice si la imagen sirve.

Para afinar el encuadre antes de gastar veinticinco renders en un PDF, y
para comprobar una que salió mal. Devuelve las métricas completas —qué
cámara se usó, qué fracción de la pantalla ocupa cada elemento, cuántos
píxeles de cada color se contaron, qué intentos hubo y por qué— sin meter
la imagen en la conversación.

Con `save_to` escribe el PNG (dentro de las rutas autorizadas); sin él solo
informa. La imagen nunca se devuelve en base64 al modelo: son cientos de
kilobytes que no aportan nada a la decisión.

Para inspeccionar por qué se descartó una imagen, `keep_rejected=True`
guarda igualmente el mejor intento: mirar el encuadre rechazado es lo único
que distingue «el muro tapaba el tubo» de «el control se pasó de estricto».

```json
{
  "properties": {
    "issue_id": {
      "default": "",
      "title": "Issue Id",
      "type": "string"
    },
    "clash_guid": {
      "default": "",
      "title": "Clash Guid",
      "type": "string"
    },
    "save_to": {
      "default": "",
      "title": "Save To",
      "type": "string"
    },
    "camera_mode": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Camera Mode"
    },
    "margin_percent": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Margin Percent"
    },
    "min_distance": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Min Distance"
    },
    "max_distance": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Max Distance"
    },
    "image_width": {
      "anyOf": [
        {
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Image Width"
    },
    "image_height": {
      "anyOf": [
        {
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Image Height"
    },
    "background_color": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Background Color"
    },
    "hide_unrelated_geometry": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Hide Unrelated Geometry"
    },
    "colorize_by_discipline": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Colorize By Discipline"
    },
    "show_clash_marker": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Show Clash Marker"
    },
    "show_level": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Show Level"
    },
    "show_grid": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Show Grid"
    },
    "render_quality": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Render Quality"
    },
    "min_screen_fraction": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Min Screen Fraction"
    },
    "min_pixel_fraction": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Min Pixel Fraction"
    },
    "max_attempts": {
      "anyOf": [
        {
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Max Attempts"
    },
    "keep_rejected": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Keep Rejected"
    },
    "overwrite": {
      "default": false,
      "title": "Overwrite",
      "type": "boolean"
    }
  },
  "title": "navis_clash_imageArguments",
  "type": "object"
}
```

## `navis_clash_manage_groups`

Preview or apply native group creation, rename, membership changes, merge, split or ungroup within one test.

```json
{
  "$defs": {
    "GroupRequest": {
      "additionalProperties": false,
      "properties": {
        "operation": {
          "enum": [
            "create",
            "rename",
            "move",
            "merge",
            "split",
            "ungroup",
            "remove"
          ],
          "title": "Operation",
          "type": "string"
        },
        "test_guid": {
          "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
          "title": "Test Guid",
          "type": "string"
        },
        "group_guid": {
          "anyOf": [
            {
              "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Group Guid"
        },
        "destination_group_guid": {
          "anyOf": [
            {
              "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Destination Group Guid"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "result_guids": {
          "anyOf": [
            {
              "items": {
                "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
                "type": "string"
              },
              "maxItems": 256,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Guids"
        }
      },
      "required": [
        "operation",
        "test_guid"
      ],
      "title": "GroupRequest",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "anyOf": [
        {
          "$ref": "#/$defs/GroupRequest"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "candidates_result_id": {
      "anyOf": [
        {
          "pattern": "^[0-9a-f]{32}$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Candidates Result Id"
    },
    "candidate_by": {
      "anyOf": [
        {
          "enum": [
            "shared_element",
            "level",
            "discipline",
            "source",
            "proximity"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Candidate By"
    },
    "proximity_radius_m": {
      "anyOf": [
        {
          "exclusiveMinimum": 0,
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Proximity Radius M"
    }
  },
  "title": "navis_clash_manage_groupsArguments",
  "type": "object"
}
```

## `navis_clash_manage_rules`

Inspect one test's native detection exclusions or preview and apply an existing rule's enabled state.

```json
{
  "$defs": {
    "RuleRequest": {
      "additionalProperties": false,
      "properties": {
        "test_guid": {
          "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
          "title": "Test Guid",
          "type": "string"
        },
        "rule_index": {
          "minimum": 0,
          "title": "Rule Index",
          "type": "integer"
        },
        "enabled": {
          "title": "Enabled",
          "type": "boolean"
        }
      },
      "required": [
        "test_guid",
        "rule_index",
        "enabled"
      ],
      "title": "RuleRequest",
      "type": "object"
    }
  },
  "properties": {
    "test_guid": {
      "anyOf": [
        {
          "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Test Guid"
    },
    "request": {
      "anyOf": [
        {
          "$ref": "#/$defs/RuleRequest"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_clash_manage_rulesArguments",
  "type": "object"
}
```

## `navis_clash_manage_test`

Preview or apply one native test creation, edit, rename, duplication, move, deletion, reset or compaction.

```json
{
  "$defs": {
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "NativeCondition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/PropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        },
        "value_type": {
          "anyOf": [
            {
              "enum": [
                "display_string",
                "identifier_string",
                "boolean",
                "int32",
                "double"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value Type"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "NativeCondition",
      "type": "object"
    },
    "NativeDefinition": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "search",
          "default": "search",
          "title": "Kind",
          "type": "string"
        },
        "where": {
          "$ref": "#/$defs/NativeWhere"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/NativeScope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "case_sensitive": {
          "default": true,
          "title": "Case Sensitive",
          "type": "boolean"
        },
        "prune_below_match": {
          "default": false,
          "title": "Prune Below Match",
          "type": "boolean"
        }
      },
      "required": [
        "where"
      ],
      "title": "NativeDefinition",
      "type": "object"
    },
    "NativeGroup": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/NativeCondition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "NativeGroup",
      "type": "object"
    },
    "NativeScope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        }
      },
      "title": "NativeScope",
      "type": "object"
    },
    "NativeWhere": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/NativeGroup"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "NativeWhere",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "TestRequest": {
      "additionalProperties": false,
      "properties": {
        "operation": {
          "enum": [
            "create",
            "edit",
            "rename",
            "duplicate",
            "move",
            "delete",
            "reset",
            "compact"
          ],
          "title": "Operation",
          "type": "string"
        },
        "test_guid": {
          "anyOf": [
            {
              "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "type": {
          "anyOf": [
            {
              "enum": [
                "Hard",
                "HardConservative",
                "Clearance",
                "Duplicate"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Type"
        },
        "tolerance_m": {
          "anyOf": [
            {
              "minimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Tolerance M"
        },
        "first": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "$ref": "#/$defs/NativeDefinition"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "First"
        },
        "second": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "$ref": "#/$defs/NativeDefinition"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Second"
        },
        "primitives_a": {
          "anyOf": [
            {
              "items": {
                "enum": [
                  "Triangles",
                  "Lines",
                  "Points"
                ],
                "type": "string"
              },
              "maxItems": 3,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Primitives A"
        },
        "primitives_b": {
          "anyOf": [
            {
              "items": {
                "enum": [
                  "Triangles",
                  "Lines",
                  "Points"
                ],
                "type": "string"
              },
              "maxItems": 3,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Primitives B"
        },
        "confirm_result_loss": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Confirm Result Loss"
        },
        "folder_guid": {
          "anyOf": [
            {
              "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Guid"
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        }
      },
      "required": [
        "operation"
      ],
      "title": "TestRequest",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "anyOf": [
        {
          "$ref": "#/$defs/TestRequest"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_clash_manage_testArguments",
  "type": "object"
}
```

## `navis_clash_query_results`

Capture and page native individual clashes and groups directly by their GUIDs, scope and result attributes.

```json
{
  "$defs": {
    "LiveScope": {
      "additionalProperties": false,
      "properties": {
        "scope": {
          "$ref": "#/$defs/Scope"
        },
        "granularity": {
          "default": "engineering_object",
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "title": "Granularity",
          "type": "string"
        },
        "expected_document_fingerprint": {
          "default": "",
          "title": "Expected Document Fingerprint",
          "type": "string"
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        },
        "target_id": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Target Id"
        }
      },
      "required": [
        "scope"
      ],
      "title": "LiveScope",
      "type": "object"
    },
    "ResultFilters": {
      "additionalProperties": false,
      "properties": {
        "test_guid": {
          "anyOf": [
            {
              "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "group_guid": {
          "anyOf": [
            {
              "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Group Guid"
        },
        "guid": {
          "anyOf": [
            {
              "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Guid"
        },
        "kind": {
          "anyOf": [
            {
              "enum": [
                "result",
                "group"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Kind"
        },
        "statuses": {
          "items": {
            "enum": [
              "New",
              "Active",
              "Reviewed",
              "Approved",
              "Resolved"
            ],
            "type": "string"
          },
          "maxItems": 5,
          "title": "Statuses",
          "type": "array"
        },
        "test_type": {
          "anyOf": [
            {
              "enum": [
                "Hard",
                "HardConservative",
                "Clearance",
                "Duplicate"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Type"
        },
        "assignee": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Assignee"
        },
        "priority": {
          "anyOf": [
            {
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Priority"
        },
        "min_distance_m": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Min Distance M"
        },
        "max_distance_m": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Max Distance M"
        },
        "source": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source"
        },
        "discipline": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Discipline"
        },
        "category": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Category"
        },
        "level": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Level"
        },
        "region": {
          "anyOf": [
            {
              "maxItems": 2,
              "minItems": 2,
              "prefixItems": [
                {
                  "maxItems": 3,
                  "minItems": 3,
                  "prefixItems": [
                    {
                      "type": "number"
                    },
                    {
                      "type": "number"
                    },
                    {
                      "type": "number"
                    }
                  ],
                  "type": "array"
                },
                {
                  "maxItems": 3,
                  "minItems": 3,
                  "prefixItems": [
                    {
                      "type": "number"
                    },
                    {
                      "type": "number"
                    },
                    {
                      "type": "number"
                    }
                  ],
                  "type": "array"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Region"
        },
        "item_paths": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 1000,
          "title": "Item Paths",
          "type": "array"
        },
        "item_scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/LiveScope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "title": "ResultFilters",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "filters": {
      "anyOf": [
        {
          "$ref": "#/$defs/ResultFilters"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "result_id": {
      "anyOf": [
        {
          "pattern": "^[0-9a-f]{32}$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Result Id"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_clash_query_resultsArguments",
  "type": "object"
}
```

## `navis_clash_update_results`

Preview or apply explicit native result changes. Approval, resolution and propagation to group children require explicit intent.

```json
{
  "$defs": {
    "ResultsPatch": {
      "additionalProperties": false,
      "properties": {
        "result_guids": {
          "items": {
            "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
            "type": "string"
          },
          "maxItems": 256,
          "minItems": 1,
          "title": "Result Guids",
          "type": "array"
        },
        "status": {
          "anyOf": [
            {
              "enum": [
                "New",
                "Active",
                "Reviewed",
                "Approved",
                "Resolved"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Status"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "description": {
          "anyOf": [
            {
              "maxLength": 4096,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Description"
        },
        "comment": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Comment"
        },
        "priority": {
          "anyOf": [
            {
              "maximum": 2147483647,
              "minimum": 0,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Priority"
        },
        "assignee": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Assignee"
        },
        "unassign": {
          "anyOf": [
            {
              "const": true,
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unassign"
        },
        "apply_to_group_children": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Apply To Group Children"
        },
        "confirm_disposition": {
          "anyOf": [
            {
              "const": true,
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Confirm Disposition"
        }
      },
      "required": [
        "result_guids"
      ],
      "title": "ResultsPatch",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "anyOf": [
        {
          "$ref": "#/$defs/ResultsPatch"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_clash_update_resultsArguments",
  "type": "object"
}
```

## `navis_close_document`

Cierra el documento sin dejar una decisión de guardado a un diálogo.

`disposition` es obligatorio: `save` guarda en la ruta actual antes de
cerrar, `discard` descarta los cambios de forma explícita y
`require_clean` se niega si queda algo sin guardar. Exige la huella del
documento y por defecto solo muestra el plan (`dry_run=true`). Para un
archivo sin destino local, usa primero `navis_save_as`.

```json
{
  "properties": {
    "disposition": {
      "title": "Disposition",
      "type": "string"
    },
    "expected_document_fingerprint": {
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    }
  },
  "required": [
    "disposition",
    "expected_document_fingerprint"
  ],
  "title": "navis_close_documentArguments",
  "type": "object"
}
```

## `navis_color_by_priority`

Colorea en el modelo los elementos de los problemas más graves.

Rojo crítico, naranja alto, amarillo medio. Colorea el lado que DEBE
MOVERSE, que es el que alguien tiene que encontrar.

Qué lado es se resuelve por la disciplina del propio elemento, no
comparando el responsable contra la pareja ordenada de disciplinas: esa
inferencia acertaba aproximadamente la mitad de las veces y pintaba la
estructura inamovible en rojo mientras el tubo que había que correr
quedaba gris.

```json
{
  "properties": {
    "limit": {
      "default": 50,
      "title": "Limit",
      "type": "integer"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_color_by_priorityArguments",
  "type": "object"
}
```

## `navis_color_items`

Aplica un color #RRGGBB a elementos del documento abierto, sin guardarlo.

Indica exactamente un selector entre use_current_selection=true, path_ids
o item_name. El nombre es el del árbol del modelo y debe coincidir completo
sin distinguir mayúsculas. Si hay varios candidatos, elige por path_ids.
Para colorear por nombre o selección, previsualiza primero y usa los
path_ids devueltos junto con document_fingerprint_before al aplicar con
dry_run=false. Un grupo incluye su geometría descendiente. Reutiliza una
idempotency_key solo para reintentar la misma aplicación.

```json
{
  "properties": {
    "color": {
      "title": "Color",
      "type": "string"
    },
    "use_current_selection": {
      "default": false,
      "title": "Use Current Selection",
      "type": "boolean"
    },
    "path_ids": {
      "anyOf": [
        {
          "items": {
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Path Ids"
    },
    "item_name": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Item Name"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "result_ref": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Result Ref"
    }
  },
  "required": [
    "color"
  ],
  "title": "navis_color_itemsArguments",
  "type": "object"
}
```

## `navis_compare_item_properties`

Compare the same exact bindings on two or more resolved items. Tolerances apply only to verified compatible values.

Use next_cursor to continue this tool, or navis_job_status for an accepted job.

```json
{
  "$defs": {
    "Column": {
      "additionalProperties": false,
      "properties": {
        "key": {
          "minLength": 1,
          "title": "Key",
          "type": "string"
        },
        "binding": {
          "$ref": "#/$defs/PropertyBinding"
        },
        "dimensionless": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Dimensionless"
        },
        "model_bindings": {
          "anyOf": [
            {
              "patternProperties": {
                "^(0|[1-9][0-9]*)$": {
                  "$ref": "#/$defs/PropertyBinding"
                }
              },
              "type": "object"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Bindings"
        }
      },
      "required": [
        "key",
        "binding"
      ],
      "title": "Column",
      "type": "object"
    },
    "ComparisonOptions": {
      "additionalProperties": false,
      "properties": {
        "include_internal": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include Internal"
        },
        "ancestor_mode": {
          "anyOf": [
            {
              "enum": [
                "direct",
                "nearest",
                "all"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Ancestor Mode"
        },
        "max_ancestor_depth": {
          "anyOf": [
            {
              "maximum": 32,
              "minimum": 0,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Max Ancestor Depth"
        },
        "all_comparable": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "All Comparable"
        },
        "absolute_tolerance": {
          "anyOf": [
            {
              "$ref": "#/$defs/Tolerance"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "relative_tolerance": {
          "anyOf": [
            {
              "maximum": 1,
              "minimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Relative Tolerance"
        },
        "case_sensitive": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Case Sensitive"
        },
        "baseline_path_id": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Baseline Path Id"
        }
      },
      "title": "ComparisonOptions",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "Tolerance": {
      "additionalProperties": false,
      "properties": {
        "value": {
          "minimum": 0,
          "title": "Value",
          "type": "number"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "value"
      ],
      "title": "Tolerance",
      "type": "object"
    }
  },
  "properties": {
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "options": {
      "anyOf": [
        {
          "$ref": "#/$defs/ComparisonOptions"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "columns": {
      "anyOf": [
        {
          "items": {
            "$ref": "#/$defs/Column"
          },
          "maxItems": 32,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Columns"
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "expected_document_fingerprint": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Document Fingerprint"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "run_async": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Run Async"
    }
  },
  "title": "navis_compare_item_propertiesArguments",
  "type": "object"
}
```

## `navis_compare_snapshot`

Compara una revisión guardada con el análisis vigente: nuevos, persistentes y cambios.

```json
{
  "properties": {
    "path": {
      "title": "Path",
      "type": "string"
    },
    "mode": {
      "default": "issues",
      "enum": [
        "issues",
        "native"
      ],
      "title": "Mode",
      "type": "string"
    }
  },
  "required": [
    "path"
  ],
  "title": "navis_compare_snapshotArguments",
  "type": "object"
}
```

## `navis_configure`

Paso 1 — crea los search sets por disciplina y la matriz de clash.

Lee el perfil corporativo y aplica exactamente lo mismo que el botón
«1. Configurar» de la cinta: no hay dos implementaciones que puedan
discrepar. Nunca destruye resultados ya corridos en silencio; un test con
definición cambiada pero con resultados se conserva y se reporta como
desactualizado, para que la decisión sea humana.

Los conteos se releen del documento: `sets.matches` suma solo los sets
que quedaron con la definición pedida; los de una carpeta conservada
salen en `sets.stale_sets` (con `planned_matches` aparte) y bajan el
estado a `partial`. Un test SIN resultados que esta misma configuración
rehace ya no congela los sets viejos que usaba. `tests_not_in_profile` y
`folders_not_in_profile` nombran lo que el documento trae y el perfil no.

```json
{
  "properties": {
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    }
  },
  "title": "navis_configureArguments",
  "type": "object"
}
```

## `navis_coordination_matrix`

Matriz de coordinación: decisiones abiertas por cruce de disciplinas.

Responde una pregunta distinta a la lista priorizada. La lista dice qué
abrir primero; la matriz dice **qué dos equipos tienen que sentarse**, que
es lo que decide a quién se convoca a la reunión.

```json
{
  "properties": {},
  "title": "navis_coordination_matrixArguments",
  "type": "object"
}
```

## `navis_create_set`

Preview creation of one native static set, dynamic search set, or folder.

Static sets accept current selection, occurrence paths, evaluated sets, or a
complete result_ref. Apply using the preview plan and an idempotency key.

```json
{
  "$defs": {
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "ExplicitDefinition": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "explicit",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ExplicitDefinition",
      "type": "object"
    },
    "FolderDefinition": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "folder",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "FolderDefinition",
      "type": "object"
    },
    "NativeCondition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/PropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        },
        "value_type": {
          "anyOf": [
            {
              "enum": [
                "display_string",
                "identifier_string",
                "boolean",
                "int32",
                "double"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value Type"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "NativeCondition",
      "type": "object"
    },
    "NativeDefinition": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "search",
          "default": "search",
          "title": "Kind",
          "type": "string"
        },
        "where": {
          "$ref": "#/$defs/NativeWhere"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/NativeScope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "case_sensitive": {
          "default": true,
          "title": "Case Sensitive",
          "type": "boolean"
        },
        "prune_below_match": {
          "default": false,
          "title": "Prune Below Match",
          "type": "boolean"
        }
      },
      "required": [
        "where"
      ],
      "title": "NativeDefinition",
      "type": "object"
    },
    "NativeGroup": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/NativeCondition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "NativeGroup",
      "type": "object"
    },
    "NativeScope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        }
      },
      "title": "NativeScope",
      "type": "object"
    },
    "NativeWhere": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/NativeGroup"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "NativeWhere",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "name": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Name"
    },
    "definition": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "explicit": "#/$defs/ExplicitDefinition",
              "folder": "#/$defs/FolderDefinition",
              "search": "#/$defs/NativeDefinition"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/NativeDefinition"
            },
            {
              "$ref": "#/$defs/ExplicitDefinition"
            },
            {
              "$ref": "#/$defs/FolderDefinition"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Definition"
    },
    "parent_guid": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Parent Guid"
    },
    "allow_empty": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Allow Empty"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_create_setArguments",
  "type": "object"
}
```

## `navis_current_target`

Qué instancia y qué documento están seleccionados ahora mismo.

```json
{
  "properties": {},
  "title": "navis_current_targetArguments",
  "type": "object"
}
```

## `navis_decisions`

Los problemas a atacar, ya sin los que otra decisión cierra.

Filtra opcionalmente por prioridad: critical, high, medium, low.

```json
{
  "properties": {
    "limit": {
      "default": 20,
      "title": "Limit",
      "type": "integer"
    },
    "priority": {
      "default": "",
      "title": "Priority",
      "type": "string"
    }
  },
  "title": "navis_decisionsArguments",
  "type": "object"
}
```

## `navis_delete_set`

Preview deletion, inspect dependency coverage, then apply using the bound plan.

Nonempty folders require recursive=true. Known dependencies block deletion.

```json
{
  "$defs": {
    "GuidRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "GuidRef",
      "type": "object"
    }
  },
  "properties": {
    "set_ref": {
      "anyOf": [
        {
          "$ref": "#/$defs/GuidRef"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "recursive": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Recursive"
    },
    "acknowledge_unverified_dependencies": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Acknowledge Unverified Dependencies"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_delete_setArguments",
  "type": "object"
}
```

## `navis_discover`

Lee cómo está estructurado ESTE modelo, sin asumir nada.

Muestrea el modelo y reporta cada propiedad que existe con su cobertura
real, detecta sistemas de clasificación por la FORMA de los valores
(OmniClass, Uniclass, MasterFormat, UniFormat, IFC, códigos corporativos) —no por
el nombre del parámetro, que cambia según quién armó el modelo— y evalúa
qué propiedad separa de verdad las especialidades.

La prueba clave: una llave de disciplina agrupa por QUÉ SON las cosas; una
de nivel agrupa por DÓNDE ESTÁN. Se mide con información mutua contra la
categoría, así que funciona en cualquier idioma.

Después infiere el rol de cada grupo por su CONTENIDO, no por su nombre:
un grupo lleno de ductos es ventilación se llame como se llame.

```json
{
  "properties": {
    "sample": {
      "default": 30000,
      "title": "Sample",
      "type": "integer"
    }
  },
  "title": "navis_discoverArguments",
  "type": "object"
}
```

## `navis_evaluate_set`

Evaluate current membership without changing selection. A complete result_ref covers every page.

```json
{
  "$defs": {
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "GuidRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "GuidRef",
      "type": "object"
    },
    "NamedRef": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 64,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "NamedRef",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    }
  },
  "properties": {
    "set_ref": {
      "anyOf": [
        {
          "$ref": "#/$defs/GuidRef"
        },
        {
          "$ref": "#/$defs/NamedRef"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Set Ref"
    },
    "where": {
      "anyOf": [
        {
          "$ref": "#/$defs/Where"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "case_sensitive": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Case Sensitive"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_evaluate_setArguments",
  "type": "object"
}
```

## `navis_exit`

Cierra el documento y sale de Navisworks de forma verificable.

Usa las mismas disposiciones explícitas de `navis_close_document`. El
puente responde antes de solicitar WM_CLOSE y este servidor comprueba que
el PID terminó. Si Navisworks sigue abierto —por ejemplo, por un diálogo
de otro complemento— devuelve `partial`, nunca un falso `completed`.
Con `dry_run=true` no cierra nada.

Espera hasta `verify_timeout` segundos (45 por defecto, máximo 50; en la
prueba en vivo del comité Navisworks tardó 36 s en terminar el proceso):
descargar un federado tarda, y con 15 s un cierre en curso se reportaba
como rechazado. Si el proceso sigue vivo pero el puente ya no responde,
lo dice (`exit_in_progress: true`) en vez de sugerir un diálogo bloqueado.

```json
{
  "properties": {
    "disposition": {
      "title": "Disposition",
      "type": "string"
    },
    "expected_document_fingerprint": {
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "verify_timeout": {
      "default": 45.0,
      "title": "Verify Timeout",
      "type": "number"
    }
  },
  "required": [
    "disposition",
    "expected_document_fingerprint"
  ],
  "title": "navis_exitArguments",
  "type": "object"
}
```

## `navis_expand_selection`

Preview replacing each selected node with related hierarchy nodes. Unresolved mappings retain their input. Apply using the returned preview identifiers.

```json
{
  "properties": {
    "expansion": {
      "anyOf": [
        {
          "enum": [
            "parent",
            "children",
            "descendants",
            "siblings",
            "engineering_object",
            "composite",
            "geometry",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expansion"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_selection_state": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Selection State"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_expand_selectionArguments",
  "type": "object"
}
```

## `navis_find_by_id`

Find every occurrence with an identifier. Use source scoping for file-local IDs and a live property binding for custom, IFC, or Revit unique IDs. Path IDs require a current model revision.

```json
{
  "$defs": {
    "Identifier": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "path_id",
            "instance_guid",
            "revit_element_id",
            "revit_unique_id",
            "ifc_global_id",
            "autocad_handle",
            "custom"
          ],
          "title": "Kind",
          "type": "string"
        },
        "value": {
          "minLength": 1,
          "title": "Value",
          "type": "string"
        },
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/PropertyBinding"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind",
        "value"
      ],
      "title": "Identifier",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "identifier": {
      "anyOf": [
        {
          "$ref": "#/$defs/Identifier"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "run_async": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Run Async"
    }
  },
  "title": "navis_find_by_idArguments",
  "type": "object"
}
```

## `navis_find_similar_items`

Match verified properties or native instance relationships against explicit reference nodes. Property matching defaults to all bindings per reference and union across references.

```json
{
  "$defs": {
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Reference": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "current_selection",
            "paths",
            "result"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        }
      },
      "required": [
        "kind"
      ],
      "title": "Reference",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "reference": {
      "anyOf": [
        {
          "$ref": "#/$defs/Reference"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "bindings": {
      "anyOf": [
        {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/PropertyBinding"
              },
              {
                "$ref": "#/$defs/DisplayName"
              }
            ]
          },
          "maxItems": 8,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Bindings"
    },
    "mode": {
      "anyOf": [
        {
          "enum": [
            "properties",
            "repeated_instance"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Mode"
    },
    "properties": {
      "anyOf": [
        {
          "enum": [
            "all",
            "any"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Properties"
    },
    "references": {
      "anyOf": [
        {
          "enum": [
            "union",
            "intersection"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "References"
    },
    "include_references": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Include References"
    },
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "case_sensitive": {
      "default": false,
      "title": "Case Sensitive",
      "type": "boolean"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_find_similar_itemsArguments",
  "type": "object"
}
```

## `navis_get_item_bounds`

Read approximate axis-aligned item or combined bounds in federation world metres, with elevation where up is defined.

Use next_cursor to continue this tool, or navis_job_status for an accepted job.

```json
{
  "$defs": {
    "BoundsOptions": {
      "additionalProperties": false,
      "properties": {
        "include_hidden": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include Hidden"
        },
        "mode": {
          "anyOf": [
            {
              "enum": [
                "individual",
                "combined",
                "both"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Mode"
        }
      },
      "title": "BoundsOptions",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "options": {
      "anyOf": [
        {
          "$ref": "#/$defs/BoundsOptions"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "expected_document_fingerprint": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Document Fingerprint"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "run_async": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Run Async"
    }
  },
  "title": "navis_get_item_boundsArguments",
  "type": "object"
}
```

## `navis_get_item_details`

Read selected or referenced item identity, source, node flags and optional evidence-backed engineering context.

Use next_cursor to continue this tool, or navis_job_status for an accepted job.

```json
{
  "$defs": {
    "DetailOptions": {
      "additionalProperties": false,
      "properties": {
        "include_context": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include Context"
        },
        "include_file_reference": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include File Reference"
        },
        "context_fields": {
          "anyOf": [
            {
              "items": {
                "enum": [
                  "discipline",
                  "category",
                  "building",
                  "zone",
                  "level",
                  "grid",
                  "room",
                  "system",
                  "assembly",
                  "family",
                  "type",
                  "source_model",
                  "classification",
                  "revit_unique_id",
                  "ifc_global_id",
                  "revit_element_id",
                  "autocad_handle"
                ],
                "type": "string"
              },
              "maxItems": 16,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Context Fields"
        },
        "property_mappings": {
          "anyOf": [
            {
              "additionalProperties": {
                "$ref": "#/$defs/PropertyBinding"
              },
              "propertyNames": {
                "enum": [
                  "discipline",
                  "category",
                  "building",
                  "zone",
                  "level",
                  "grid",
                  "room",
                  "system",
                  "assembly",
                  "family",
                  "type",
                  "source_model",
                  "classification",
                  "revit_unique_id",
                  "ifc_global_id",
                  "revit_element_id",
                  "autocad_handle"
                ]
              },
              "type": "object"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Property Mappings"
        },
        "include_spatial_inference": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include Spatial Inference"
        },
        "grid_system_id": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Grid System Id"
        }
      },
      "title": "DetailOptions",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "options": {
      "anyOf": [
        {
          "$ref": "#/$defs/DetailOptions"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "expected_document_fingerprint": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Document Fingerprint"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "run_async": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Run Async"
    }
  },
  "title": "navis_get_item_detailsArguments",
  "type": "object"
}
```

## `navis_get_item_hierarchy`

Read bounded model-tree relationships and return canonical paths without changing the selection.

Use next_cursor to continue this tool, or navis_job_status for an accepted job.

```json
{
  "$defs": {
    "HierarchyOptions": {
      "additionalProperties": false,
      "properties": {
        "relationships": {
          "anyOf": [
            {
              "items": {
                "enum": [
                  "parent",
                  "ancestors",
                  "children",
                  "descendants",
                  "siblings",
                  "source_root",
                  "full_path"
                ],
                "type": "string"
              },
              "maxItems": 7,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Relationships"
        },
        "max_depth": {
          "anyOf": [
            {
              "maximum": 128,
              "minimum": 1,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Max Depth"
        },
        "max_nodes": {
          "anyOf": [
            {
              "maximum": 10000,
              "minimum": 1,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Max Nodes"
        }
      },
      "title": "HierarchyOptions",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "options": {
      "anyOf": [
        {
          "$ref": "#/$defs/HierarchyOptions"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "expected_document_fingerprint": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Document Fingerprint"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "run_async": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Run Async"
    }
  },
  "title": "navis_get_item_hierarchyArguments",
  "type": "object"
}
```

## `navis_get_item_links`

Read native attached links and explicitly mapped reference properties as inert metadata.

Use next_cursor to continue this tool, or navis_job_status for an accepted job.

```json
{
  "$defs": {
    "LinkOptions": {
      "additionalProperties": false,
      "properties": {
        "include_internal": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include Internal"
        },
        "ancestor_mode": {
          "anyOf": [
            {
              "enum": [
                "direct",
                "nearest",
                "all"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Ancestor Mode"
        },
        "max_ancestor_depth": {
          "anyOf": [
            {
              "maximum": 32,
              "minimum": 0,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Max Ancestor Depth"
        },
        "reference_properties": {
          "anyOf": [
            {
              "items": {
                "$ref": "#/$defs/PropertyBinding"
              },
              "maxItems": 16,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Reference Properties"
        }
      },
      "title": "LinkOptions",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "options": {
      "anyOf": [
        {
          "$ref": "#/$defs/LinkOptions"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "expected_document_fingerprint": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Document Fingerprint"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "run_async": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Run Async"
    }
  },
  "title": "navis_get_item_linksArguments",
  "type": "object"
}
```

## `navis_get_item_properties`

Read typed properties and their origin paths. Filter by exact catalog bindings or categories and opt into ancestor or internal properties.

Use next_cursor to continue this tool, or navis_job_status for an accepted job.

```json
{
  "$defs": {
    "DefinitionOptions": {
      "additionalProperties": false,
      "properties": {
        "include_internal": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include Internal"
        },
        "ancestor_mode": {
          "anyOf": [
            {
              "enum": [
                "direct",
                "nearest",
                "all"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Ancestor Mode"
        },
        "max_ancestor_depth": {
          "anyOf": [
            {
              "maximum": 32,
              "minimum": 0,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Max Ancestor Depth"
        },
        "categories": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Categories"
        },
        "properties": {
          "anyOf": [
            {
              "items": {
                "$ref": "#/$defs/PropertyBinding"
              },
              "maxItems": 32,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Properties"
        }
      },
      "title": "DefinitionOptions",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "options": {
      "anyOf": [
        {
          "$ref": "#/$defs/DefinitionOptions"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "expected_document_fingerprint": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Document Fingerprint"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "run_async": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Run Async"
    }
  },
  "title": "navis_get_item_propertiesArguments",
  "type": "object"
}
```

## `navis_get_property_schema`

Inspect a scoped property's observed definitions, types, units, coverage and sample values.

Use next_cursor to continue this tool, or navis_job_status for an accepted job.

```json
{
  "$defs": {
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "SchemaOptions": {
      "additionalProperties": false,
      "properties": {
        "include_internal": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include Internal"
        },
        "ancestor_mode": {
          "anyOf": [
            {
              "enum": [
                "direct",
                "nearest",
                "all"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Ancestor Mode"
        },
        "max_ancestor_depth": {
          "anyOf": [
            {
              "maximum": 32,
              "minimum": 0,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Max Ancestor Depth"
        },
        "categories": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Categories"
        },
        "properties": {
          "anyOf": [
            {
              "items": {
                "$ref": "#/$defs/PropertyBinding"
              },
              "maxItems": 32,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Properties"
        },
        "sample_size": {
          "anyOf": [
            {
              "maximum": 10000,
              "minimum": 1,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sample Size"
        },
        "samples_per_property": {
          "anyOf": [
            {
              "maximum": 8,
              "minimum": 0,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Samples Per Property"
        }
      },
      "title": "SchemaOptions",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "options": {
      "anyOf": [
        {
          "$ref": "#/$defs/SchemaOptions"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "expected_document_fingerprint": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Document Fingerprint"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "run_async": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Run Async"
    }
  },
  "title": "navis_get_property_schemaArguments",
  "type": "object"
}
```

## `navis_get_property_statistics`

Calculate counts, frequencies and compatible numeric summaries over a complete scope or an explicit sample.

Use next_cursor to continue this tool, or navis_job_status for an accepted job.

```json
{
  "$defs": {
    "Column": {
      "additionalProperties": false,
      "properties": {
        "key": {
          "minLength": 1,
          "title": "Key",
          "type": "string"
        },
        "binding": {
          "$ref": "#/$defs/PropertyBinding"
        },
        "dimensionless": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Dimensionless"
        },
        "model_bindings": {
          "anyOf": [
            {
              "patternProperties": {
                "^(0|[1-9][0-9]*)$": {
                  "$ref": "#/$defs/PropertyBinding"
                }
              },
              "type": "object"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Bindings"
        }
      },
      "required": [
        "key",
        "binding"
      ],
      "title": "Column",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "StatisticsOptions": {
      "additionalProperties": false,
      "properties": {
        "include_internal": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include Internal"
        },
        "ancestor_mode": {
          "anyOf": [
            {
              "enum": [
                "direct",
                "nearest",
                "all"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Ancestor Mode"
        },
        "max_ancestor_depth": {
          "anyOf": [
            {
              "maximum": 32,
              "minimum": 0,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Max Ancestor Depth"
        },
        "group_by": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 4,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Group By"
        },
        "metrics": {
          "anyOf": [
            {
              "items": {
                "enum": [
                  "frequency",
                  "min",
                  "max",
                  "sum",
                  "average"
                ],
                "type": "string"
              },
              "maxItems": 5,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Metrics"
        },
        "additive_columns": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Additive Columns"
        },
        "average_columns": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Average Columns"
        },
        "allow_overlapping_nodes": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Allow Overlapping Nodes"
        },
        "top_values": {
          "anyOf": [
            {
              "maximum": 200,
              "minimum": 1,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Top Values"
        },
        "references_per_group": {
          "anyOf": [
            {
              "maximum": 20,
              "minimum": 0,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "References Per Group"
        },
        "sample_size": {
          "anyOf": [
            {
              "maximum": 10000,
              "minimum": 1,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sample Size"
        },
        "whitespace_is_empty": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Whitespace Is Empty"
        }
      },
      "title": "StatisticsOptions",
      "type": "object"
    }
  },
  "properties": {
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "options": {
      "anyOf": [
        {
          "$ref": "#/$defs/StatisticsOptions"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "columns": {
      "anyOf": [
        {
          "items": {
            "$ref": "#/$defs/Column"
          },
          "maxItems": 32,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Columns"
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "expected_document_fingerprint": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Document Fingerprint"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "run_async": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Run Async"
    }
  },
  "title": "navis_get_property_statisticsArguments",
  "type": "object"
}
```

## `navis_get_property_table`

Project named columns over a complete scope with typed cells, missing states and coverage.

Use next_cursor to continue this tool, or navis_job_status for an accepted job.

```json
{
  "$defs": {
    "Column": {
      "additionalProperties": false,
      "properties": {
        "key": {
          "minLength": 1,
          "title": "Key",
          "type": "string"
        },
        "binding": {
          "$ref": "#/$defs/PropertyBinding"
        },
        "dimensionless": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Dimensionless"
        },
        "model_bindings": {
          "anyOf": [
            {
              "patternProperties": {
                "^(0|[1-9][0-9]*)$": {
                  "$ref": "#/$defs/PropertyBinding"
                }
              },
              "type": "object"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Bindings"
        }
      },
      "required": [
        "key",
        "binding"
      ],
      "title": "Column",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "TableOptions": {
      "additionalProperties": false,
      "properties": {
        "include_internal": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include Internal"
        },
        "ancestor_mode": {
          "anyOf": [
            {
              "enum": [
                "direct",
                "nearest",
                "all"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Ancestor Mode"
        },
        "max_ancestor_depth": {
          "anyOf": [
            {
              "maximum": 32,
              "minimum": 0,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Max Ancestor Depth"
        },
        "metadata_columns": {
          "anyOf": [
            {
              "items": {
                "enum": [
                  "display_name",
                  "source_name",
                  "model_index"
                ],
                "type": "string"
              },
              "maxItems": 3,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Metadata Columns"
        },
        "statuses": {
          "anyOf": [
            {
              "additionalProperties": {
                "items": {
                  "enum": [
                    "missing",
                    "null_value",
                    "empty",
                    "available",
                    "multiple_values",
                    "invalid_value",
                    "unsupported_type",
                    "access_error"
                  ],
                  "type": "string"
                },
                "maxItems": 8,
                "minItems": 1,
                "type": "array"
              },
              "propertyNames": {
                "minLength": 1
              },
              "type": "object"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Statuses"
        },
        "include_display_values": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include Display Values"
        }
      },
      "title": "TableOptions",
      "type": "object"
    }
  },
  "properties": {
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "options": {
      "anyOf": [
        {
          "$ref": "#/$defs/TableOptions"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "columns": {
      "anyOf": [
        {
          "items": {
            "$ref": "#/$defs/Column"
          },
          "maxItems": 32,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Columns"
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "expected_document_fingerprint": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Document Fingerprint"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "run_async": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Run Async"
    }
  },
  "title": "navis_get_property_tableArguments",
  "type": "object"
}
```

## `navis_get_selection`

Read explicit nodes from the live selection. Request capture for a restore state ID. Continue with next_cursor while the selection and document match.

```json
{
  "$defs": {
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    }
  },
  "properties": {
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "project": {
      "anyOf": [
        {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/PropertyBinding"
              },
              {
                "$ref": "#/$defs/DisplayName"
              }
            ]
          },
          "maxItems": 8,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Project"
    },
    "capture": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Capture"
    }
  },
  "title": "navis_get_selectionArguments",
  "type": "object"
}
```

## `navis_get_set`

Read saved-item metadata and stored explicit members or native search criteria.

```json
{
  "$defs": {
    "GuidRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "GuidRef",
      "type": "object"
    },
    "NamedRef": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 64,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "NamedRef",
      "type": "object"
    }
  },
  "properties": {
    "set_ref": {
      "anyOf": [
        {
          "$ref": "#/$defs/GuidRef"
        },
        {
          "$ref": "#/$defs/NamedRef"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Set Ref"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_get_setArguments",
  "type": "object"
}
```

## `navis_group_levels`

Paso 3 — agrupa los resultados de cada test por nivel.

Es la organización con la que se preparan las incidencias en ACC. Solo
toca resultados sueltos: lo ya agrupado, por una corrida anterior o a
mano, se respeta, así el paso es re-ejecutable tras cada Update All.

Además renombra los choques con nombre por defecto (Clash 1, Conflicto 2)
a «NNN · elemento vs elemento» y detecta interferencias-tipo repetidas en
tres o más niveles, para abrir UNA incidencia por serie en vez de una por
piso. Recuerda guardar: nada de esto queda en disco hasta hacerlo.

```json
{
  "properties": {
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    }
  },
  "title": "navis_group_levelsArguments",
  "type": "object"
}
```

## `navis_handoff`

Genera los artefactos que consumen las herramientas que consumen la coordinación.

Escribe:
  · coordination_handoff.json — el contrato compartido, con los problemas
    resueltos hasta ElementId de Revit y código de presupuesto
  · revit_worklist.json — el trabajo agrupado por modelo de autoría, listo
    para que el MCP de Revit lo ejecute modelo por modelo
  · fct_issues.csv + brg_issue_elements.csv + dimensiones — esquema
    estrella para Power BI, unido por el mismo código de presupuesto que
    ya usa el tablero

Reporta cuántos problemas son rastreables hasta Revit; los que no lo son
se declaran en 'caveats' en vez de desaparecer.

La carpeta se resuelve contra la política de salida (navis_output_policy).

```json
{
  "properties": {
    "directory": {
      "title": "Directory",
      "type": "string"
    }
  },
  "required": [
    "directory"
  ],
  "title": "navis_handoffArguments",
  "type": "object"
}
```

## `navis_health`

Estado del puente y del documento abierto en Navisworks.

Llama esto PRIMERO. Reporta la versión de Navisworks, qué documento está
activo, cuántos modelos tiene la federación y cuántos tests y resultados
de clash existen. Todo lo demás actúa sobre ese documento.

Si hay varias instancias de Navisworks abiertas, responde la seleccionada
con navis_target o, si no elegiste ninguna, la más reciente — y lo dice.

```json
{
  "properties": {},
  "title": "navis_healthArguments",
  "type": "object"
}
```

## `navis_hotspots`

Zonas del modelo con más severidad acumulada, para recorrerlas en orden.

`cell_size_m` discretiza el modelo en una rejilla, así que es un divisor:
con cero, el motor falla varias llamadas más adentro y el error no señala
al argumento que lo causó.

```json
{
  "properties": {
    "cell_size_m": {
      "default": 5.0,
      "title": "Cell Size M",
      "type": "number"
    },
    "limit": {
      "default": 10,
      "title": "Limit",
      "type": "integer"
    }
  },
  "title": "navis_hotspotsArguments",
  "type": "object"
}
```

## `navis_issue_detail`

Detalle completo de un problema: elementos, propiedades, por qué puntúa así.

```json
{
  "properties": {
    "issue_id": {
      "title": "Issue Id",
      "type": "string"
    }
  },
  "required": [
    "issue_id"
  ],
  "title": "navis_issue_detailArguments",
  "type": "object"
}
```

## `navis_job_status`

Estado, fase y avance de un trabajo en curso.

Se responde sin tocar el documento, así que sigue contestando mientras
Navisworks está ocupado con el trabajo. El avance es honesto: cuando el
paso recorre unidades reporta unidades y porcentaje; cuando es una sola
llamada atómica del API dice «indeterminate» y la fase, en vez de inventar
una barra.

```json
{
  "properties": {
    "job_id": {
      "title": "Job Id",
      "type": "string"
    }
  },
  "required": [
    "job_id"
  ],
  "title": "navis_job_statusArguments",
  "type": "object"
}
```

## `navis_jobs`

Los trabajos de esta sesión del puente, con el que esté activo.

```json
{
  "properties": {},
  "title": "navis_jobsArguments",
  "type": "object"
}
```

## `navis_list_search_sets`

Lista los conjuntos de selección del documento. No modifica nada.

Es la lectura con la que se comprueba lo que `navis_build_search_sets`
dejó escrito, y la única de este grupo que no exige huella ni destino
para mutar: sin escritura no hay nada que proteger.

`item_count` solo es real para conjuntos explícitos. Un search set guarda
la regla, no la lista, así que Navisworks no reporta un tamaño hasta
reevaluarla — se devuelve `null` en vez de un cero que se leería como
«vacío».

```json
{
  "$defs": {
    "GuidRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "GuidRef",
      "type": "object"
    },
    "NamedRef": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 64,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "NamedRef",
      "type": "object"
    }
  },
  "properties": {
    "name": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Name"
    },
    "folder": {
      "anyOf": [
        {
          "$ref": "#/$defs/GuidRef"
        },
        {
          "$ref": "#/$defs/NamedRef"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Folder"
    },
    "kind": {
      "anyOf": [
        {
          "enum": [
            "all",
            "folder",
            "explicit",
            "search",
            "unknown"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Kind"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_list_search_setsArguments",
  "type": "object"
}
```

## `navis_list_tests`

List clash tests. Request the native catalog or a test GUID for full settings and review counts.

```json
{
  "properties": {
    "test_guid": {
      "anyOf": [
        {
          "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Test Guid"
    },
    "native": {
      "default": false,
      "title": "Native",
      "type": "boolean"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    }
  },
  "title": "navis_list_testsArguments",
  "type": "object"
}
```

## `navis_load_profile`

Carga un perfil de proyecto (pesos, tolerancias, reglas de disciplina).

Sin argumento recarga el perfil por defecto. El perfil es la única fuente
de criterio: cambiarlo cambia qué se considera grave, sin tocar código.

El perfil se instala en LOS DOS lados: aquí y en el complemento, que lo
recibe por el puerto autenticado y lo usa para `workflow/rules`,
Configurar, los search sets y la matriz. Antes solo se cargaba aquí y el
complemento seguía leyendo su propio archivo del disco, así que cargar un
perfil y correr las reglas aplicaba criterios distintos sin decirlo.

La respuesta trae `checksum`: el mismo valor a ambos lados identifica los
criterios con los que se produjo un resultado.

Cambiar de perfil INVALIDA el análisis en memoria: mueve severidad,
tolerancias, reglas de disciplina y filtro de ruido a la vez, así que un
resultado calculado con el anterior no está «algo desactualizado» —
responde a otra pregunta.

```json
{
  "properties": {
    "path": {
      "default": "",
      "title": "Path",
      "type": "string"
    }
  },
  "title": "navis_load_profileArguments",
  "type": "object"
}
```

## `navis_measure_clearances`

Screen a caller-supplied minimum clearance across two live scopes and retain pair-level evidence.

```json
{
  "$defs": {
    "ClearanceRequest": {
      "additionalProperties": false,
      "properties": {
        "first": {
          "$ref": "#/$defs/LiveScope"
        },
        "second": {
          "$ref": "#/$defs/LiveScope"
        },
        "minimum": {
          "minimum": 0,
          "title": "Minimum",
          "type": "number"
        },
        "unit": {
          "enum": [
            "m",
            "mm",
            "cm",
            "km",
            "ft",
            "in",
            "yd"
          ],
          "title": "Unit",
          "type": "string"
        },
        "metric": {
          "default": "surface",
          "enum": [
            "surface",
            "horizontal",
            "vertical",
            "directional",
            "centerline"
          ],
          "title": "Metric",
          "type": "string"
        },
        "direction": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Direction"
        },
        "tolerance_m": {
          "default": 0,
          "minimum": 0,
          "title": "Tolerance M",
          "type": "number"
        },
        "nearest": {
          "default": 10,
          "maximum": 50,
          "minimum": 1,
          "title": "Nearest",
          "type": "integer"
        },
        "include_mesh": {
          "default": false,
          "title": "Include Mesh",
          "type": "boolean"
        },
        "native_test_guid": {
          "anyOf": [
            {
              "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Native Test Guid"
        }
      },
      "required": [
        "first",
        "second",
        "minimum",
        "unit"
      ],
      "title": "ClearanceRequest",
      "type": "object"
    },
    "LiveScope": {
      "additionalProperties": false,
      "properties": {
        "scope": {
          "$ref": "#/$defs/Scope"
        },
        "granularity": {
          "default": "engineering_object",
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "title": "Granularity",
          "type": "string"
        },
        "expected_document_fingerprint": {
          "default": "",
          "title": "Expected Document Fingerprint",
          "type": "string"
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        },
        "target_id": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Target Id"
        }
      },
      "required": [
        "scope"
      ],
      "title": "LiveScope",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "$ref": "#/$defs/ClearanceRequest"
    },
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "request"
  ],
  "title": "navis_measure_clearancesArguments",
  "type": "object"
}
```

## `navis_measure_geometry`

Return bounding extents, bound nominal properties and optional metrics on supported loaded tessellation.

```json
{
  "$defs": {
    "Axis": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "direction": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Direction",
          "type": "array"
        }
      },
      "required": [
        "name",
        "direction"
      ],
      "title": "Axis",
      "type": "object"
    },
    "Column": {
      "additionalProperties": false,
      "properties": {
        "key": {
          "minLength": 1,
          "title": "Key",
          "type": "string"
        },
        "binding": {
          "$ref": "#/$defs/PropertyBinding"
        },
        "dimensionless": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Dimensionless"
        },
        "model_bindings": {
          "anyOf": [
            {
              "patternProperties": {
                "^(0|[1-9][0-9]*)$": {
                  "$ref": "#/$defs/PropertyBinding"
                }
              },
              "type": "object"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Bindings"
        }
      },
      "required": [
        "key",
        "binding"
      ],
      "title": "Column",
      "type": "object"
    },
    "GeometryRequest": {
      "additionalProperties": false,
      "properties": {
        "scope": {
          "$ref": "#/$defs/Scope"
        },
        "granularity": {
          "default": "engineering_object",
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "title": "Granularity",
          "type": "string"
        },
        "expected_document_fingerprint": {
          "default": "",
          "title": "Expected Document Fingerprint",
          "type": "string"
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        },
        "target_id": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Target Id"
        },
        "metrics": {
          "items": {
            "enum": [
              "dimensions",
              "surface_area",
              "volume",
              "perimeter",
              "line_length"
            ],
            "type": "string"
          },
          "maxItems": 5,
          "minItems": 1,
          "title": "Metrics",
          "type": "array"
        },
        "axes": {
          "items": {
            "$ref": "#/$defs/Axis"
          },
          "maxItems": 3,
          "title": "Axes",
          "type": "array"
        },
        "nominal": {
          "items": {
            "$ref": "#/$defs/Column"
          },
          "maxItems": 16,
          "title": "Nominal",
          "type": "array"
        },
        "grouping": {
          "default": "individual",
          "enum": [
            "individual",
            "combined"
          ],
          "title": "Grouping",
          "type": "string"
        },
        "include_mesh": {
          "default": false,
          "title": "Include Mesh",
          "type": "boolean"
        }
      },
      "required": [
        "scope"
      ],
      "title": "GeometryRequest",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "$ref": "#/$defs/GeometryRequest"
    },
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "request"
  ],
  "title": "navis_measure_geometryArguments",
  "type": "object"
}
```

## `navis_measure_item_distance`

Screen two scopes or a point against a scope, optionally refining surface distances against loaded tessellation.

```json
{
  "$defs": {
    "DistanceRequest": {
      "additionalProperties": false,
      "properties": {
        "first": {
          "anyOf": [
            {
              "$ref": "#/$defs/LiveScope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "point_m": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Point M"
        },
        "second": {
          "$ref": "#/$defs/LiveScope"
        },
        "metric": {
          "default": "surface",
          "enum": [
            "surface",
            "horizontal",
            "vertical",
            "directional",
            "centerline"
          ],
          "title": "Metric",
          "type": "string"
        },
        "direction": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Direction"
        },
        "tolerance_m": {
          "default": 0,
          "minimum": 0,
          "title": "Tolerance M",
          "type": "number"
        },
        "include_mesh": {
          "default": false,
          "title": "Include Mesh",
          "type": "boolean"
        },
        "centerline_a_m": {
          "anyOf": [
            {
              "items": {
                "maxItems": 3,
                "minItems": 3,
                "prefixItems": [
                  {
                    "type": "number"
                  },
                  {
                    "type": "number"
                  },
                  {
                    "type": "number"
                  }
                ],
                "type": "array"
              },
              "maxItems": 200,
              "minItems": 2,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Centerline A M"
        },
        "centerline_b_m": {
          "anyOf": [
            {
              "items": {
                "maxItems": 3,
                "minItems": 3,
                "prefixItems": [
                  {
                    "type": "number"
                  },
                  {
                    "type": "number"
                  },
                  {
                    "type": "number"
                  }
                ],
                "type": "array"
              },
              "maxItems": 200,
              "minItems": 2,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Centerline B M"
        }
      },
      "required": [
        "second"
      ],
      "title": "DistanceRequest",
      "type": "object"
    },
    "LiveScope": {
      "additionalProperties": false,
      "properties": {
        "scope": {
          "$ref": "#/$defs/Scope"
        },
        "granularity": {
          "default": "engineering_object",
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "title": "Granularity",
          "type": "string"
        },
        "expected_document_fingerprint": {
          "default": "",
          "title": "Expected Document Fingerprint",
          "type": "string"
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        },
        "target_id": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Target Id"
        }
      },
      "required": [
        "scope"
      ],
      "title": "LiveScope",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "$ref": "#/$defs/DistanceRequest"
    },
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "request"
  ],
  "title": "navis_measure_item_distanceArguments",
  "type": "object"
}
```

## `navis_measure_points`

Measure distance, coordinate differences, route length, angle, slope or planar polygon area in a declared frame.

```json
{
  "$defs": {
    "CoordinateFrame": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "explicit",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "up": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Up"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CoordinateFrame",
      "type": "object"
    },
    "NativeEndpoint": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "native_first",
            "native_end"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "NativeEndpoint",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "PropertyEndpoint": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "property",
          "title": "Kind",
          "type": "string"
        },
        "path_id": {
          "minLength": 1,
          "title": "Path Id",
          "type": "string"
        },
        "binding": {
          "$ref": "#/$defs/PropertyBinding"
        },
        "property_length_unit": {
          "enum": [
            "m",
            "mm",
            "cm",
            "km",
            "ft",
            "in",
            "yd"
          ],
          "title": "Property Length Unit",
          "type": "string"
        },
        "expected_model_revision": {
          "minLength": 1,
          "title": "Expected Model Revision",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "path_id",
        "binding",
        "property_length_unit",
        "expected_model_revision"
      ],
      "title": "PropertyEndpoint",
      "type": "object"
    }
  },
  "properties": {
    "operation": {
      "enum": [
        "distance",
        "distances",
        "differences",
        "route_length",
        "angle",
        "slope",
        "polygon"
      ],
      "title": "Operation",
      "type": "string"
    },
    "points": {
      "items": {
        "anyOf": [
          {
            "maxItems": 3,
            "minItems": 3,
            "prefixItems": [
              {
                "type": "number"
              },
              {
                "type": "number"
              },
              {
                "type": "number"
              }
            ],
            "type": "array"
          },
          {
            "$ref": "#/$defs/NativeEndpoint"
          },
          {
            "$ref": "#/$defs/PropertyEndpoint"
          }
        ]
      },
      "maxItems": 1000,
      "minItems": 2,
      "title": "Points",
      "type": "array"
    },
    "frame": {
      "$ref": "#/$defs/CoordinateFrame"
    },
    "length_unit": {
      "default": "m",
      "enum": [
        "m",
        "mm",
        "cm",
        "km",
        "ft",
        "in",
        "yd"
      ],
      "title": "Length Unit",
      "type": "string"
    },
    "planarity_tolerance_m": {
      "default": 0,
      "minimum": 0,
      "title": "Planarity Tolerance M",
      "type": "number"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "required": [
    "operation",
    "points",
    "frame"
  ],
  "title": "navis_measure_pointsArguments",
  "type": "object"
}
```

## `navis_measure_visualize`

Inspect a witness row by framing its endpoints, highlighting involved elements, saving a viewpoint or generating an annotated PNG.

```json
{
  "properties": {
    "result_id": {
      "pattern": "^[0-9a-f]{32}$",
      "title": "Result Id",
      "type": "string"
    },
    "row_number": {
      "default": 1,
      "minimum": 1,
      "title": "Row Number",
      "type": "integer"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "focus": {
      "default": true,
      "title": "Focus",
      "type": "boolean"
    },
    "image_path": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Image Path"
    },
    "highlight": {
      "default": false,
      "title": "Highlight",
      "type": "boolean"
    },
    "save_viewpoint_name": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Save Viewpoint Name"
    }
  },
  "required": [
    "result_id"
  ],
  "title": "navis_measure_visualizeArguments",
  "type": "object"
}
```

## `navis_model_capture_snapshot`

Capture source-scoped identities, hierarchy, bounds, transforms and projected properties as a reusable revision.

```json
{
  "$defs": {
    "CaptureRequest": {
      "additionalProperties": false,
      "properties": {
        "scope": {
          "$ref": "#/$defs/Scope"
        },
        "granularity": {
          "default": "engineering_object",
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "title": "Granularity",
          "type": "string"
        },
        "expected_document_fingerprint": {
          "default": "",
          "title": "Expected Document Fingerprint",
          "type": "string"
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        },
        "target_id": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Target Id"
        },
        "columns": {
          "items": {
            "$ref": "#/$defs/Column"
          },
          "maxItems": 32,
          "title": "Columns",
          "type": "array"
        },
        "revision_label": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Revision Label"
        },
        "geometry_mode": {
          "default": "bounds",
          "enum": [
            "bounds",
            "signature",
            "primitives"
          ],
          "title": "Geometry Mode",
          "type": "string"
        }
      },
      "required": [
        "scope"
      ],
      "title": "CaptureRequest",
      "type": "object"
    },
    "Column": {
      "additionalProperties": false,
      "properties": {
        "key": {
          "minLength": 1,
          "title": "Key",
          "type": "string"
        },
        "binding": {
          "$ref": "#/$defs/PropertyBinding"
        },
        "dimensionless": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Dimensionless"
        },
        "model_bindings": {
          "anyOf": [
            {
              "patternProperties": {
                "^(0|[1-9][0-9]*)$": {
                  "$ref": "#/$defs/PropertyBinding"
                }
              },
              "type": "object"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Bindings"
        }
      },
      "required": [
        "key",
        "binding"
      ],
      "title": "Column",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "$ref": "#/$defs/CaptureRequest"
    },
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "request"
  ],
  "title": "navis_model_capture_snapshotArguments",
  "type": "object"
}
```

## `navis_model_census`

Inventario de la federación: archivos, tamaños e histograma de categorías.

Úsalo antes de armar la matriz de tests. El histograma de categorías por
archivo es lo que permite decidir la disciplina de cada modelo con
evidencia en lugar de adivinar por el nombre del archivo.

```json
{
  "properties": {},
  "title": "navis_model_censusArguments",
  "type": "object"
}
```

## `navis_model_compare_revisions`

Compare live or saved inventories, preserving evidence about source alignment and ambiguous element identity.

```json
{
  "$defs": {
    "CaptureRequest": {
      "additionalProperties": false,
      "properties": {
        "scope": {
          "$ref": "#/$defs/Scope"
        },
        "granularity": {
          "default": "engineering_object",
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "title": "Granularity",
          "type": "string"
        },
        "expected_document_fingerprint": {
          "default": "",
          "title": "Expected Document Fingerprint",
          "type": "string"
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        },
        "target_id": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Target Id"
        },
        "columns": {
          "items": {
            "$ref": "#/$defs/Column"
          },
          "maxItems": 32,
          "title": "Columns",
          "type": "array"
        },
        "revision_label": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Revision Label"
        },
        "geometry_mode": {
          "default": "bounds",
          "enum": [
            "bounds",
            "signature",
            "primitives"
          ],
          "title": "Geometry Mode",
          "type": "string"
        }
      },
      "required": [
        "scope"
      ],
      "title": "CaptureRequest",
      "type": "object"
    },
    "Column": {
      "additionalProperties": false,
      "properties": {
        "key": {
          "minLength": 1,
          "title": "Key",
          "type": "string"
        },
        "binding": {
          "$ref": "#/$defs/PropertyBinding"
        },
        "dimensionless": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Dimensionless"
        },
        "model_bindings": {
          "anyOf": [
            {
              "patternProperties": {
                "^(0|[1-9][0-9]*)$": {
                  "$ref": "#/$defs/PropertyBinding"
                }
              },
              "type": "object"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Bindings"
        }
      },
      "required": [
        "key",
        "binding"
      ],
      "title": "Column",
      "type": "object"
    },
    "CompareRequest": {
      "additionalProperties": false,
      "properties": {
        "baseline": {
          "$ref": "#/$defs/SnapshotSource"
        },
        "current": {
          "$ref": "#/$defs/SnapshotSource"
        },
        "position_tolerance_m": {
          "minimum": 0,
          "title": "Position Tolerance M",
          "type": "number"
        },
        "dimension_tolerance_m": {
          "minimum": 0,
          "title": "Dimension Tolerance M",
          "type": "number"
        },
        "numeric_property_tolerance": {
          "default": 0,
          "minimum": 0,
          "title": "Numeric Property Tolerance",
          "type": "number"
        },
        "rotation_tolerance_degrees": {
          "anyOf": [
            {
              "maximum": 180,
              "minimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Rotation Tolerance Degrees"
        },
        "geometry_tolerance_m": {
          "anyOf": [
            {
              "minimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Geometry Tolerance M"
        },
        "source_pairs": {
          "items": {
            "$ref": "#/$defs/SourcePair"
          },
          "maxItems": 1024,
          "title": "Source Pairs",
          "type": "array"
        }
      },
      "required": [
        "baseline",
        "current",
        "position_tolerance_m",
        "dimension_tolerance_m"
      ],
      "title": "CompareRequest",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SnapshotSource": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "result",
            "file",
            "live"
          ],
          "title": "Kind",
          "type": "string"
        },
        "result_id": {
          "anyOf": [
            {
              "pattern": "^[0-9a-f]{32}$",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Id"
        },
        "path": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path"
        },
        "live": {
          "anyOf": [
            {
              "$ref": "#/$defs/CaptureRequest"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind"
      ],
      "title": "SnapshotSource",
      "type": "object"
    },
    "SourcePair": {
      "additionalProperties": false,
      "properties": {
        "baseline_index": {
          "minimum": 0,
          "title": "Baseline Index",
          "type": "integer"
        },
        "current_index": {
          "minimum": 0,
          "title": "Current Index",
          "type": "integer"
        },
        "current_to_baseline_translation_m": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Current To Baseline Translation M"
        }
      },
      "required": [
        "baseline_index",
        "current_index"
      ],
      "title": "SourcePair",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "$ref": "#/$defs/CompareRequest"
    },
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "request"
  ],
  "title": "navis_model_compare_revisionsArguments",
  "type": "object"
}
```

## `navis_model_query_changes`

Page filtered model changes or explain one change ID with its before/after evidence.

```json
{
  "$defs": {
    "ChangeFilters": {
      "additionalProperties": false,
      "properties": {
        "types": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 14,
          "title": "Types",
          "type": "array"
        },
        "source": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source"
        },
        "modified_property": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Modified Property"
        },
        "min_displacement_m": {
          "anyOf": [
            {
              "minimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Min Displacement M"
        },
        "matching": {
          "anyOf": [
            {
              "enum": [
                "authoring_id",
                "ambiguous",
                "unmatched"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Matching"
        },
        "category": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Category"
        },
        "discipline": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Discipline"
        },
        "level": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Level"
        },
        "region": {
          "anyOf": [
            {
              "maxItems": 2,
              "minItems": 2,
              "prefixItems": [
                {
                  "maxItems": 3,
                  "minItems": 3,
                  "prefixItems": [
                    {
                      "type": "number"
                    },
                    {
                      "type": "number"
                    },
                    {
                      "type": "number"
                    }
                  ],
                  "type": "array"
                },
                {
                  "maxItems": 3,
                  "minItems": 3,
                  "prefixItems": [
                    {
                      "type": "number"
                    },
                    {
                      "type": "number"
                    },
                    {
                      "type": "number"
                    }
                  ],
                  "type": "array"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Region"
        }
      },
      "title": "ChangeFilters",
      "type": "object"
    }
  },
  "properties": {
    "result_id": {
      "pattern": "^[0-9a-f]{32}$",
      "title": "Result Id",
      "type": "string"
    },
    "filters": {
      "anyOf": [
        {
          "$ref": "#/$defs/ChangeFilters"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "change_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Change Id"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "publish_result_ref": {
      "default": false,
      "title": "Publish Result Ref",
      "type": "boolean"
    }
  },
  "required": [
    "result_id"
  ],
  "title": "navis_model_query_changesArguments",
  "type": "object"
}
```

## `navis_narrative_report`

El informe redactado: qué le pasa a este modelo, en prosa.

Separa lo que es problema de DISEÑO (decisiones que no se tomaron), de
MODELADO (el modelo no representa el alcance real) y de COORDINACIÓN (dos
especialidades que no han hablado) — que es la distinción que una lista de
cruces nunca hace y de la que depende a quién se le pide qué.

Emite además un veredicto de si el modelo está en condiciones de
coordinarse punto por punto.

```json
{
  "properties": {},
  "title": "navis_narrative_reportArguments",
  "type": "object"
}
```

## `navis_organize_set`

Preview one native rename or move. Omit the destination GUID to move to the Sets root.

```json
{
  "$defs": {
    "GuidRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "GuidRef",
      "type": "object"
    },
    "Move": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "move",
          "title": "Kind",
          "type": "string"
        },
        "parent_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Parent Guid"
        }
      },
      "required": [
        "kind"
      ],
      "title": "Move",
      "type": "object"
    },
    "Rename": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "rename",
          "title": "Kind",
          "type": "string"
        },
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "name"
      ],
      "title": "Rename",
      "type": "object"
    }
  },
  "properties": {
    "set_ref": {
      "anyOf": [
        {
          "$ref": "#/$defs/GuidRef"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "change": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "move": "#/$defs/Move",
              "rename": "#/$defs/Rename"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Rename"
            },
            {
              "$ref": "#/$defs/Move"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Change"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_organize_setArguments",
  "type": "object"
}
```

## `navis_output_policy`

Dónde puede escribir este servidor, y cómo autorizar otra carpeta.

Toda salida —PDF, handoff, CSV, export, save_as— se resuelve contra esta
política. Una ruta fuera de las raíces permitidas se rechaza con el
motivo, en vez de escribirse en cualquier sitio que pida quien llama.

```json
{
  "properties": {},
  "title": "navis_output_policyArguments",
  "type": "object"
}
```

## `navis_pdf_report`

Genera el informe PDF de coordinación.

Portada con el resumen y las causas raíz, la matriz de coordinación con
la agenda sugerida, y **una página por interferencia** con su imagen 3D
renderizada por Navisworks, la ubicación, quién mueve, por qué importa y
qué hacer.

**Las imágenes se verifican, no se asumen.** De cada una se comprueba que
los dos elementos en conflicto están dentro del encuadre (proyectando sus
cajas por la cámara que se aplicó de verdad) y que ambos aparecen en los
píxeles, que es lo único que detecta que un muro tapaba el cruce. La que no
pasa se vuelve a tomar más abierta o aislando la geometría de por medio, y
si aun así no sirve se descarta contándolo, en vez de publicar una foto que
no muestra el problema. El resultado trae el recuento de pedidas,
generadas, fallidas y descartadas, con el motivo de cada descarte.

Todos los argumentos visuales son opcionales: sin ninguno, el informe sale
igual que siempre pero con el encuadre nuevo.

- `camera_mode`: `closeup` (por defecto), `context` o `plan`.
- `margin_percent`: aire alrededor del cruce, 25 por defecto.
- `min_distance` / `max_distance`: metros; acotan la cámara sin cambiar lo
  que entra en el cuadro.
- `hide_unrelated_geometry`: aísla los dos elementos ocultando lo demás;
  se restaura al terminar cada captura.
- `colorize_by_discipline`: un color estable por disciplina (por defecto).
  Con `False`, rojo es quien mueve y azul quien no se toca.
- `render_quality`: `draft`, `standard` (por defecto) o `high`.

Las imágenes se piden una por una y Navisworks tiene que posicionar cámara
y renderizar cada vez, así que 25 problemas tardan algo. Usa
with_images=False para un borrador rápido.

```json
{
  "properties": {
    "path": {
      "title": "Path",
      "type": "string"
    },
    "max_issues": {
      "default": 25,
      "title": "Max Issues",
      "type": "integer"
    },
    "with_images": {
      "default": true,
      "title": "With Images",
      "type": "boolean"
    },
    "overwrite": {
      "default": false,
      "title": "Overwrite",
      "type": "boolean"
    },
    "camera_mode": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Camera Mode"
    },
    "margin_percent": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Margin Percent"
    },
    "min_distance": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Min Distance"
    },
    "max_distance": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Max Distance"
    },
    "image_width": {
      "anyOf": [
        {
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Image Width"
    },
    "image_height": {
      "anyOf": [
        {
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Image Height"
    },
    "background_color": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Background Color"
    },
    "hide_unrelated_geometry": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Hide Unrelated Geometry"
    },
    "colorize_by_discipline": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Colorize By Discipline"
    },
    "show_clash_marker": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Show Clash Marker"
    },
    "show_level": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Show Level"
    },
    "show_grid": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Show Grid"
    },
    "render_quality": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Render Quality"
    },
    "min_screen_fraction": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Min Screen Fraction"
    },
    "min_pixel_fraction": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Min Pixel Fraction"
    },
    "max_attempts": {
      "anyOf": [
        {
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Max Attempts"
    },
    "keep_rejected": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Keep Rejected"
    }
  },
  "required": [
    "path"
  ],
  "title": "navis_pdf_reportArguments",
  "type": "object"
}
```

## `navis_profile_info`

Qué perfil usará de verdad el complemento en el próximo paso.

Reporta esquema, checksum, nombre, cuándo se cargó, la sesión a la que
pertenece y de dónde salió: `explicit_mcp` si lo enviaste con
`navis_load_profile`, `plugin_default` o `packaged_default` si el
complemento lo encontró en disco.

Trae también el perfil del servidor, para que la pregunta «¿los dos lados
están usando el mismo?» se responda con dos checksums en la misma
respuesta en vez de con dos llamadas y una suposición.

```json
{
  "properties": {},
  "title": "navis_profile_infoArguments",
  "type": "object"
}
```

## `navis_propose_disciplines`

Propone el mapeo archivo → disciplina, para revisión humana.

No aplica nada. Un mapeo equivocado envenena en silencio toda la
priorización posterior y termina culpando al equipo incorrecto, así que
la propuesta se confirma antes de usarse.

```json
{
  "properties": {},
  "title": "navis_propose_disciplinesArguments",
  "type": "object"
}
```

## `navis_quantification_workbook`

Read an initialized native Quantification workbook on verified hosts. Page catalogs and object records or inspect a row's quantities and formulas.

```json
{
  "properties": {
    "operation": {
      "default": "summary",
      "enum": [
        "summary",
        "items",
        "resources",
        "objects"
      ],
      "title": "Operation",
      "type": "string"
    },
    "row_id": {
      "anyOf": [
        {
          "maximum": 2147483647,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Row Id"
    },
    "result_id": {
      "anyOf": [
        {
          "pattern": "^[0-9a-f]{32}$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Result Id"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_quantification_workbookArguments",
  "type": "object"
}
```

## `navis_quantity_compare`

Compare previous and current totals, line items and uniquely matched quantity contributions.

```json
{
  "$defs": {
    "TakeoffSource": {
      "additionalProperties": false,
      "properties": {
        "result_id": {
          "anyOf": [
            {
              "pattern": "^[0-9a-f]{32}$",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Id"
        },
        "path": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path"
        }
      },
      "title": "TakeoffSource",
      "type": "object"
    }
  },
  "properties": {
    "baseline": {
      "$ref": "#/$defs/TakeoffSource"
    },
    "current": {
      "$ref": "#/$defs/TakeoffSource"
    }
  },
  "required": [
    "baseline",
    "current"
  ],
  "title": "navis_quantity_compareArguments",
  "type": "object"
}
```

## `navis_quantity_manage_profile`

Read quantity profiles or preview and apply versioned profile creation, updates, duplication, import, export and deletion.

```json
{
  "$defs": {
    "Column": {
      "additionalProperties": false,
      "properties": {
        "key": {
          "minLength": 1,
          "title": "Key",
          "type": "string"
        },
        "binding": {
          "$ref": "#/$defs/PropertyBinding"
        },
        "dimensionless": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Dimensionless"
        },
        "model_bindings": {
          "anyOf": [
            {
              "patternProperties": {
                "^(0|[1-9][0-9]*)$": {
                  "$ref": "#/$defs/PropertyBinding"
                }
              },
              "type": "object"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Bindings"
        }
      },
      "required": [
        "key",
        "binding"
      ],
      "title": "Column",
      "type": "object"
    },
    "ProfileRequest": {
      "additionalProperties": false,
      "properties": {
        "operation": {
          "enum": [
            "list",
            "read",
            "create",
            "update",
            "duplicate",
            "delete",
            "import",
            "export"
          ],
          "title": "Operation",
          "type": "string"
        },
        "profile_id": {
          "anyOf": [
            {
              "pattern": "^[0-9a-f]{32}$",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Profile Id"
        },
        "expected_revision": {
          "anyOf": [
            {
              "minimum": 1,
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Revision"
        },
        "profile": {
          "anyOf": [
            {
              "$ref": "#/$defs/QuantityProfile"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "path": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path"
        },
        "overwrite": {
          "default": false,
          "title": "Overwrite",
          "type": "boolean"
        }
      },
      "required": [
        "operation"
      ],
      "title": "ProfileRequest",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Quantity": {
      "additionalProperties": false,
      "properties": {
        "key": {
          "minLength": 1,
          "title": "Key",
          "type": "string"
        },
        "method": {
          "enum": [
            "count",
            "published",
            "calculated",
            "geometry"
          ],
          "title": "Method",
          "type": "string"
        },
        "unit": {
          "minLength": 1,
          "title": "Unit",
          "type": "string"
        },
        "additive": {
          "title": "Additive",
          "type": "boolean"
        },
        "property_keys": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 8,
          "title": "Property Keys",
          "type": "array"
        },
        "expression": {
          "anyOf": [
            {
              "$ref": "#/$defs/QuantityExpression"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "geometry_metric": {
          "anyOf": [
            {
              "enum": [
                "surface_area",
                "volume",
                "perimeter",
                "line_length"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Geometry Metric"
        },
        "required": {
          "default": true,
          "title": "Required",
          "type": "boolean"
        },
        "allow_negative": {
          "default": false,
          "title": "Allow Negative",
          "type": "boolean"
        }
      },
      "required": [
        "key",
        "method",
        "unit",
        "additive"
      ],
      "title": "Quantity",
      "type": "object"
    },
    "QuantityExpression": {
      "additionalProperties": false,
      "properties": {
        "operator": {
          "enum": [
            "add",
            "subtract",
            "multiply",
            "divide"
          ],
          "title": "Operator",
          "type": "string"
        },
        "left": {
          "minLength": 1,
          "title": "Left",
          "type": "string"
        },
        "right": {
          "minLength": 1,
          "title": "Right",
          "type": "string"
        }
      },
      "required": [
        "operator",
        "left",
        "right"
      ],
      "title": "QuantityExpression",
      "type": "object"
    },
    "QuantityProfile": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "granularity": {
          "default": "engineering_object",
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "title": "Granularity",
          "type": "string"
        },
        "columns": {
          "items": {
            "$ref": "#/$defs/Column"
          },
          "maxItems": 32,
          "title": "Columns",
          "type": "array"
        },
        "quantities": {
          "items": {
            "$ref": "#/$defs/Quantity"
          },
          "maxItems": 32,
          "minItems": 1,
          "title": "Quantities",
          "type": "array"
        },
        "group_by": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 8,
          "title": "Group By",
          "type": "array"
        },
        "hierarchy_policy": {
          "default": "prefer_children",
          "enum": [
            "prefer_children",
            "allow_explicit_overlaps"
          ],
          "title": "Hierarchy Policy",
          "type": "string"
        },
        "catalog_bindings": {
          "additionalProperties": {
            "additionalProperties": {
              "minLength": 1,
              "type": "string"
            },
            "propertyNames": {
              "minLength": 1
            },
            "type": "object"
          },
          "propertyNames": {
            "minLength": 1
          },
          "title": "Catalog Bindings",
          "type": "object"
        },
        "source_property_bindings": {
          "additionalProperties": {
            "additionalProperties": {
              "$ref": "#/$defs/PropertyBinding"
            },
            "propertyNames": {
              "minLength": 1
            },
            "type": "object"
          },
          "propertyNames": {
            "minLength": 1
          },
          "title": "Source Property Bindings",
          "type": "object"
        }
      },
      "required": [
        "name",
        "quantities"
      ],
      "title": "QuantityProfile",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "anyOf": [
        {
          "$ref": "#/$defs/ProfileRequest"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "pattern": "^[0-9a-f]{32}$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "offset": {
      "default": 0,
      "minimum": 0,
      "title": "Offset",
      "type": "integer"
    }
  },
  "title": "navis_quantity_manage_profileArguments",
  "type": "object"
}
```

## `navis_quantity_query`

Page grouped and individual contributions, missing values and excluded elements.

```json
{
  "$defs": {
    "QuantityFilters": {
      "additionalProperties": false,
      "properties": {
        "row_kind": {
          "anyOf": [
            {
              "enum": [
                "group",
                "contribution",
                "missing",
                "excluded"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Row Kind"
        },
        "quantity": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Quantity"
        },
        "groups": {
          "additionalProperties": {
            "minLength": 1,
            "type": "string"
          },
          "propertyNames": {
            "minLength": 1
          },
          "title": "Groups",
          "type": "object"
        },
        "path_id": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Id"
        }
      },
      "title": "QuantityFilters",
      "type": "object"
    }
  },
  "properties": {
    "result_id": {
      "pattern": "^[0-9a-f]{32}$",
      "title": "Result Id",
      "type": "string"
    },
    "filters": {
      "anyOf": [
        {
          "$ref": "#/$defs/QuantityFilters"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "publish_result_ref": {
      "default": false,
      "title": "Publish Result Ref",
      "type": "boolean"
    }
  },
  "required": [
    "result_id"
  ],
  "title": "navis_quantity_queryArguments",
  "type": "object"
}
```

## `navis_quantity_takeoff`

Apply a quantity profile to a live model scope and retain grouped totals and element-level contributions.

```json
{
  "$defs": {
    "LiveScope": {
      "additionalProperties": false,
      "properties": {
        "scope": {
          "$ref": "#/$defs/Scope"
        },
        "granularity": {
          "default": "engineering_object",
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "title": "Granularity",
          "type": "string"
        },
        "expected_document_fingerprint": {
          "default": "",
          "title": "Expected Document Fingerprint",
          "type": "string"
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        },
        "target_id": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Target Id"
        }
      },
      "required": [
        "scope"
      ],
      "title": "LiveScope",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "current_selection",
          "enum": [
            "current_selection",
            "paths",
            "result",
            "saved_sets",
            "sources",
            "federation"
          ],
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "result_ref": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Result Ref"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "location": {
          "anyOf": [
            {
              "enum": [
                "self",
                "children",
                "descendants",
                "self_and_descendants"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Location"
        },
        "visible_only": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Visible Only"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "profile_id": {
      "pattern": "^[0-9a-f]{32}$",
      "title": "Profile Id",
      "type": "string"
    },
    "profile_revision": {
      "anyOf": [
        {
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Profile Revision"
    },
    "target": {
      "anyOf": [
        {
          "$ref": "#/$defs/LiveScope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "profile_id"
  ],
  "title": "navis_quantity_takeoffArguments",
  "type": "object"
}
```

## `navis_quantity_validate`

Validate a takeoff or page the findings from an existing validation ID.

```json
{
  "properties": {
    "result_id": {
      "pattern": "^[0-9a-f]{32}$",
      "title": "Result Id",
      "type": "string"
    },
    "validation_id": {
      "anyOf": [
        {
          "pattern": "^[0-9a-f]{32}$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Validation Id"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    }
  },
  "required": [
    "result_id"
  ],
  "title": "navis_quantity_validateArguments",
  "type": "object"
}
```

## `navis_quick_search`

Find keyword matches in model item names, source names, and property names or values. Results include match evidence and a continuation cursor.

```json
{
  "$defs": {
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "keyword": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Keyword"
    },
    "match": {
      "default": "partial",
      "enum": [
        "exact",
        "partial"
      ],
      "title": "Match",
      "type": "string"
    },
    "fields": {
      "anyOf": [
        {
          "items": {
            "enum": [
              "display_name",
              "property_name",
              "property_value",
              "source_name"
            ],
            "type": "string"
          },
          "maxItems": 4,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Fields"
    },
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "case_sensitive": {
      "default": false,
      "title": "Case Sensitive",
      "type": "boolean"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_quick_searchArguments",
  "type": "object"
}
```

## `navis_reset_appearance`

The legacy empty reset is disabled. Select a scope with navis_appearance_reset.

```json
{
  "properties": {
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_reset_appearanceArguments",
  "type": "object"
}
```

## `navis_reset_profile`

Devuelve el complemento a su perfil por defecto (el del disco).

Deshace lo que hizo `navis_load_profile` en el complemento: a partir de
aquí los pasos que corren dentro de Navisworks vuelven a usar el archivo
que encuentre en disco, reportado como `plugin_default`. Útil para volver
al perfil corporativo de la máquina tras probar uno alternativo.

El servidor sigue con el perfil que tenga cargado; `navis_profile_info`
muestra los dos lados.

```json
{
  "properties": {},
  "title": "navis_reset_profileArguments",
  "type": "object"
}
```

## `navis_restore_selection`

Preview restoring a captured selection or undoing the latest successful selection change. Apply using the returned preview identifiers.

```json
{
  "properties": {
    "state_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "State Id"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_selection_state": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Selection State"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_restore_selectionArguments",
  "type": "object"
}
```

## `navis_root_causes`

Patrones sistémicos detectados: cota errada, pasos faltantes, detalle repetido, zonas saturadas.

Esto es lo que comprime un ciclo de coordinación. Una causa raíz con
cuarenta problemas debajo se cierra con una decisión, no con cuarenta.

Devuelve las `limit` más grandes más un conteo por tipo. Un modelo real
genera decenas de causas del mismo tipo —48 sistemas mal trazados, 19
zonas saturadas— y volcarlas todas son 61 KB de texto casi repetido.

```json
{
  "properties": {
    "limit": {
      "default": 10,
      "title": "Limit",
      "type": "integer"
    }
  },
  "title": "navis_root_causesArguments",
  "type": "object"
}
```

## `navis_run`

Paso 2 — corre todos los clash tests (equivale a Run All).

Por defecto asíncrono: en un federado real esto retiene el hilo de UI de
Navisworks durante minutos, y esperar en la conexión HTTP solo consigue
que expire. Consulta el avance con navis_job_status.

El progreso se reporta por FASE, no por porcentaje: TestsRunAllTests es
una sola llamada atómica del API y cualquier barra sería inventada.

```json
{
  "properties": {
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    }
  },
  "title": "navis_runArguments",
  "type": "object"
}
```

## `navis_run_rules_workflow`

Paso 4 — aplica las reglas residuales que declara el PERFIL.

Compone dos cosas y nada más: corre todos los tests **solo si** el bloque
de reglas del perfil lo pide con `run_tests`, y luego aplica esos pares
con `clash/apply_rules`. No agrupa, no colorea y no vuelve a construir
sets; si ya corriste los tests, deja `run_tests` en falso en el perfil
para no repetirlos.

La diferencia con `navis_apply_clash_rules` es de dónde salen los pares:
aquí del perfil, allí del llamador. Con un perfil sin bloque de reglas el
paso no es un error — devuelve «nada que aprobar», que con el estándar
actual es el estado normal, porque las exclusiones ya viven en las
selecciones de cada test.

**El perfil que usa este paso es el que tengas cargado.** Si lo enviaste
con `navis_load_profile`, ese es; si no, el complemento usa el suyo de
disco y lo declara como `plugin_default`. La respuesta trae
`profile_checksum` y `profile_source`, tanto en la vía síncrona como en el
resultado del job, así que se puede comprobar en vez de suponerlo.

Antes este paso leía SIEMPRE el archivo del complemento e ignoraba
en silencio el perfil cargado por MCP. `navis_profile_info` responde de un
vistazo si los dos lados coinciden.

```json
{
  "properties": {
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    }
  },
  "title": "navis_run_rules_workflowArguments",
  "type": "object"
}
```

## `navis_run_tests`

Corre los tests indicados, o todos si no se especifica ninguno.

Reporta el conteo de resultados antes y después de cada test, para que un
test que no encontró nada se distinga de uno que no llegó a correr.

Correr un test escribe sus resultados dentro del documento, así que pasa
por el mismo guardia que el resto de las mutaciones aunque no tenga
dry_run: no hay ensayo posible de una corrida de clash.

```json
{
  "properties": {
    "tests": {
      "anyOf": [
        {
          "items": {
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Tests"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    },
    "test_guids": {
      "anyOf": [
        {
          "items": {
            "pattern": "^[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}$",
            "type": "string"
          },
          "maxItems": 128,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Test Guids"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_run_testsArguments",
  "type": "object"
}
```

## `navis_save`

Guarda el documento abierto en su propia ruta.

Todo lo que produce el flujo —sets, matriz, resultados, grupos, nombres—
vive solo en memoria hasta que alguien guarda: cerrar Navisworks sin
hacerlo descarta una corrida entera.

Exige `expected_document_fingerprint` (léelo de navis_health): guardar es
irreversible y no voy a escribir sobre un documento distinto del que
creías. Si el archivo viene de ACC (.nwfacc) esto se rechaza con la razón
— guardar encima NO publica nada en la nube y el siguiente sync de Desktop
Connector puede reemplazarlo: usa navis_save_as a un .nwf local.

```json
{
  "properties": {
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    },
    "dry_run": {
      "default": false,
      "title": "Dry Run",
      "type": "boolean"
    }
  },
  "title": "navis_saveArguments",
  "type": "object"
}
```

## `navis_save_as`

Guarda una copia del documento en otra ruta (.nwf o .nwd).

Es la salida correcta para un archivo de ACC: un .nwfacc es la cara local
de un documento cuyo maestro vive en la nube, no un .nwf con otro nombre.
Guardar como .nwfacc se rechaza; guarda a un .nwf local y publica desde
Desktop Connector.

La ruta pasa por la política de salida del complemento (raíces
autorizadas, sin UNC ni rutas de dispositivo) y `overwrite` es false por
defecto. Después de escribir se verifica releyendo: que el archivo exista,
que tenga bytes, que la marca de tiempo se haya movido, que el documento
apunte al destino y que Navisworks ya no lo marque como modificado.

```json
{
  "properties": {
    "path": {
      "title": "Path",
      "type": "string"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "overwrite": {
      "default": false,
      "title": "Overwrite",
      "type": "boolean"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    },
    "dry_run": {
      "default": false,
      "title": "Dry Run",
      "type": "boolean"
    }
  },
  "required": [
    "path"
  ],
  "title": "navis_save_asArguments",
  "type": "object"
}
```

## `navis_save_export`

Guarda el export crudo en disco, para reanalizar sin abrir Navisworks.

Útil para afinar el perfil: cambias un peso, corres `python -m naviscoord
analyze` sobre el archivo y ves moverse el ranking.

La ruta se resuelve contra la política de salida: solo se escribe bajo
las raíces autorizadas (`navis_output_policy` las lista) y nunca se
reemplaza un archivo existente sin overwrite=true.

```json
{
  "properties": {
    "path": {
      "title": "Path",
      "type": "string"
    },
    "overwrite": {
      "default": false,
      "title": "Overwrite",
      "type": "boolean"
    }
  },
  "required": [
    "path"
  ],
  "title": "navis_save_exportArguments",
  "type": "object"
}
```

## `navis_save_viewpoints`

Guarda un viewpoint por problema, para recorrerlos dentro de Navisworks.

```json
{
  "properties": {
    "limit": {
      "default": 20,
      "title": "Limit",
      "type": "integer"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    }
  },
  "title": "navis_save_viewpointsArguments",
  "type": "object"
}
```

## `navis_search_items`

Search using typed conditions in where or the existing visibility filter.

Property names default to exact internal names with a fallback to unique display labels in the selected sources.

Read a job with navis_job_status and pass next_cursor to page. Search
includes hidden items by default. Supply a threshold unit for measurements
and a verified source_unit for native measurement properties. Pass result_ref
to selection tools when you want every item in a complete result.

```json
{
  "$defs": {
    "AllOf": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SourceCriterion"
              },
              {
                "$ref": "#/$defs/PropertyCriterion"
              }
            ]
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "AllOf",
      "type": "object"
    },
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "Filter": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/AllOf"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Filter",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "PropertyCriterion": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "enum": [
            "discipline",
            "category",
            "system",
            "level",
            "property"
          ],
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "op": {
          "enum": [
            "equals",
            "contains",
            "exists"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "value_type": {
          "anyOf": [
            {
              "enum": [
                "DisplayString",
                "IdentifierString",
                "Int32",
                "Nat32",
                "Double",
                "Boolean",
                "DateTime",
                "DoubleLength",
                "DoubleArea",
                "DoubleVolume",
                "DoubleAngle"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value Type"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "field",
        "category_name",
        "property_name",
        "op"
      ],
      "title": "PropertyCriterion",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SourceCriterion": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "source_model",
          "title": "Field",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        }
      },
      "required": [
        "field"
      ],
      "title": "SourceCriterion",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    }
  },
  "properties": {
    "filter": {
      "anyOf": [
        {
          "$ref": "#/$defs/Filter"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "count_only": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Count Only"
    },
    "where": {
      "anyOf": [
        {
          "$ref": "#/$defs/Where"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "default": "node",
      "enum": [
        "node",
        "geometry",
        "engineering_object",
        "composite",
        "source_root"
      ],
      "title": "Granularity",
      "type": "string"
    },
    "project": {
      "anyOf": [
        {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/PropertyBinding"
              },
              {
                "$ref": "#/$defs/DisplayName"
              }
            ]
          },
          "maxItems": 8,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Project"
    },
    "case_sensitive": {
      "default": false,
      "title": "Case Sensitive",
      "type": "boolean"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "run_async": {
      "default": true,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_search_itemsArguments",
  "type": "object"
}
```

## `navis_section_around_clash`

Clip around an existing clash or clash group by GUID. Location scope uses actual clash centers and defaults to one metre of padding.

```json
{
  "properties": {
    "clash_guid": {
      "minLength": 1,
      "title": "Clash Guid",
      "type": "string"
    },
    "test_guid": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Test Guid"
    },
    "scope": {
      "default": "location",
      "enum": [
        "location",
        "elements"
      ],
      "title": "Scope",
      "type": "string"
    },
    "padding_m": {
      "anyOf": [
        {
          "minimum": 0,
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Padding M"
    },
    "dimensions": {
      "anyOf": [
        {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "exclusiveMinimum": 0,
              "type": "number"
            },
            {
              "exclusiveMinimum": 0,
              "type": "number"
            },
            {
              "exclusiveMinimum": 0,
              "type": "number"
            }
          ],
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Dimensions"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "required": [
    "clash_guid"
  ],
  "title": "navis_section_around_clashArguments",
  "type": "object"
}
```

## `navis_section_around_items`

Fit a context box around the current selection, occurrence paths, a saved set, or a complete query result. Padding is in metres.

```json
{
  "$defs": {
    "Orientation": {
      "additionalProperties": false,
      "properties": {
        "axis": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Axis",
          "type": "array"
        },
        "angle_deg": {
          "title": "Angle Deg",
          "type": "number"
        }
      },
      "required": [
        "axis",
        "angle_deg"
      ],
      "title": "Orientation",
      "type": "object"
    }
  },
  "properties": {
    "current_selection": {
      "anyOf": [
        {
          "const": true,
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Current Selection"
    },
    "path_ids": {
      "anyOf": [
        {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Path Ids"
    },
    "set_guid": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Set Guid"
    },
    "padding_m": {
      "default": 0,
      "minimum": 0,
      "title": "Padding M",
      "type": "number"
    },
    "axis_padding_m": {
      "anyOf": [
        {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "minimum": 0,
              "type": "number"
            },
            {
              "minimum": 0,
              "type": "number"
            },
            {
              "minimum": 0,
              "type": "number"
            }
          ],
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Axis Padding M"
    },
    "orientation": {
      "anyOf": [
        {
          "$ref": "#/$defs/Orientation"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "result_ref": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Result Ref"
    }
  },
  "title": "navis_section_around_itemsArguments",
  "type": "object"
}
```

## `navis_section_at_grid`

Cut along a verified straight grid line, or use a thickness to retain a band along it. Requires reliable source geometry.

```json
{
  "properties": {
    "line": {
      "minLength": 1,
      "title": "Line",
      "type": "string"
    },
    "grid_system": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Grid System"
    },
    "source_model_index": {
      "anyOf": [
        {
          "minimum": 0,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Source Model Index"
    },
    "retained_side": {
      "anyOf": [
        {
          "enum": [
            "positive",
            "negative"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Retained Side"
    },
    "offset_m": {
      "default": 0,
      "title": "Offset M",
      "type": "number"
    },
    "thickness_m": {
      "anyOf": [
        {
          "exclusiveMinimum": 0,
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Thickness M"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "required": [
    "line"
  ],
  "title": "navis_section_at_gridArguments",
  "type": "object"
}
```

## `navis_section_at_level`

Cut at a verified level or isolate a floor using measured level boundaries. Offsets are measured in metres along system up.

```json
{
  "properties": {
    "level": {
      "minLength": 1,
      "title": "Level",
      "type": "string"
    },
    "grid_system": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Grid System"
    },
    "source_model_index": {
      "anyOf": [
        {
          "minimum": 0,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Source Model Index"
    },
    "type": {
      "default": "cut",
      "enum": [
        "cut",
        "floor_slice"
      ],
      "title": "Type",
      "type": "string"
    },
    "offset_m": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Offset M"
    },
    "retained_side": {
      "anyOf": [
        {
          "enum": [
            "positive",
            "negative"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Retained Side"
    },
    "lower_offset_m": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Lower Offset M"
    },
    "upper_offset_m": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Upper Offset M"
    },
    "upper_level": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Upper Level"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "required": [
    "level"
  ],
  "title": "navis_section_at_levelArguments",
  "type": "object"
}
```

## `navis_section_capture_image`

Render the active section into a PNG in the approved exports directory and return its local path.

```json
{
  "properties": {
    "image_width": {
      "default": 900,
      "maximum": 2400,
      "minimum": 160,
      "title": "Image Width",
      "type": "integer"
    },
    "image_height": {
      "default": 600,
      "maximum": 1800,
      "minimum": 120,
      "title": "Image Height",
      "type": "integer"
    },
    "file_name": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "File Name"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    }
  },
  "title": "navis_section_capture_imageArguments",
  "type": "object"
}
```

## `navis_section_clear`

Reset the active view to an unclipped state. Use set_enabled to temporarily disable clipping and keep the configuration.

```json
{
  "properties": {
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "title": "navis_section_clearArguments",
  "type": "object"
}
```

## `navis_section_get_state`

Return the active Navisworks view’s live clipping state and a session-scoped restore ID.

```json
{
  "properties": {},
  "title": "navis_section_get_stateArguments",
  "type": "object"
}
```

## `navis_section_list_references`

List current grid systems, actual building levels, line labels, and source models. Use the returned IDs to disambiguate names.

```json
{
  "properties": {},
  "title": "navis_section_list_referencesArguments",
  "type": "object"
}
```

## `navis_section_query_items`

Find bounding-box candidates relative to the active section. Read the first page with navis_job_status, then use its cursor for subsequent pages.

```json
{
  "$defs": {
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "PropertyFilter": {
      "additionalProperties": false,
      "properties": {
        "category": {
          "minLength": 1,
          "title": "Category",
          "type": "string"
        },
        "property": {
          "minLength": 1,
          "title": "Property",
          "type": "string"
        },
        "equals": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "number"
            },
            {
              "type": "boolean"
            }
          ],
          "title": "Equals"
        }
      },
      "required": [
        "category",
        "property",
        "equals"
      ],
      "title": "PropertyFilter",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    }
  },
  "properties": {
    "relation": {
      "anyOf": [
        {
          "enum": [
            "contained",
            "intersecting",
            "crossing"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Relation"
    },
    "model_indices": {
      "anyOf": [
        {
          "items": {
            "minimum": 0,
            "type": "integer"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Model Indices"
    },
    "properties": {
      "anyOf": [
        {
          "items": {
            "$ref": "#/$defs/PropertyFilter"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Properties"
    },
    "exclude_hidden": {
      "default": true,
      "title": "Exclude Hidden",
      "type": "boolean"
    },
    "cursor": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "where": {
      "anyOf": [
        {
          "$ref": "#/$defs/Where"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "case_sensitive": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Case Sensitive"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    }
  },
  "title": "navis_section_query_itemsArguments",
  "type": "object"
}
```

## `navis_section_restore`

Apply a previously captured clipping state from the same document, view and bridge session.

```json
{
  "properties": {
    "state_id": {
      "minLength": 1,
      "title": "State Id",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "required": [
    "state_id"
  ],
  "title": "navis_section_restoreArguments",
  "type": "object"
}
```

## `navis_section_save_viewpoint`

Create a new in-document viewpoint from the active section and camera. Supply an existing folder path or save at the root.

```json
{
  "properties": {
    "name": {
      "minLength": 1,
      "title": "Name",
      "type": "string"
    },
    "folder_path": {
      "anyOf": [
        {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Folder Path"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "required": [
    "name"
  ],
  "title": "navis_section_save_viewpointArguments",
  "type": "object"
}
```

## `navis_section_set_box`

Clip to a box defined by min and max coordinates or by center and full dimensions in metres. Supply an axis and angle in degrees for a rotated box.

```json
{
  "$defs": {
    "Bounds": {
      "additionalProperties": false,
      "properties": {
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        }
      },
      "required": [
        "min",
        "max"
      ],
      "title": "Bounds",
      "type": "object"
    },
    "Orientation": {
      "additionalProperties": false,
      "properties": {
        "axis": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Axis",
          "type": "array"
        },
        "angle_deg": {
          "title": "Angle Deg",
          "type": "number"
        }
      },
      "required": [
        "axis",
        "angle_deg"
      ],
      "title": "Orientation",
      "type": "object"
    }
  },
  "properties": {
    "bounds": {
      "anyOf": [
        {
          "$ref": "#/$defs/Bounds"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "center": {
      "anyOf": [
        {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Center"
    },
    "dimensions": {
      "anyOf": [
        {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "exclusiveMinimum": 0,
              "type": "number"
            },
            {
              "exclusiveMinimum": 0,
              "type": "number"
            },
            {
              "exclusiveMinimum": 0,
              "type": "number"
            }
          ],
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Dimensions"
    },
    "orientation": {
      "anyOf": [
        {
          "$ref": "#/$defs/Orientation"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "title": "navis_section_set_boxArguments",
  "type": "object"
}
```

## `navis_section_set_enabled`

Temporarily disable sectioning or enable its stored plane or box configuration.

```json
{
  "properties": {
    "enabled": {
      "title": "Enabled",
      "type": "boolean"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "required": [
    "enabled"
  ],
  "title": "navis_section_set_enabledArguments",
  "type": "object"
}
```

## `navis_section_set_planes`

Replace clipping planes or patch individual slots. Define each plane with a world point in metres, direction and retained side.

```json
{
  "$defs": {
    "Plane": {
      "additionalProperties": false,
      "properties": {
        "slot": {
          "maximum": 6,
          "minimum": 1,
          "title": "Slot",
          "type": "integer"
        },
        "point": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Point",
          "type": "array"
        },
        "direction": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "enum": [
                "+x",
                "-x",
                "+y",
                "-y",
                "+z",
                "-z",
                "up",
                "down",
                "camera_forward"
              ],
              "type": "string"
            }
          ],
          "title": "Direction"
        },
        "retained_side": {
          "default": "positive",
          "enum": [
            "positive",
            "negative"
          ],
          "title": "Retained Side",
          "type": "string"
        },
        "enabled": {
          "default": true,
          "title": "Enabled",
          "type": "boolean"
        }
      },
      "required": [
        "slot",
        "point",
        "direction"
      ],
      "title": "Plane",
      "type": "object"
    },
    "PlanePatch": {
      "additionalProperties": false,
      "properties": {
        "slot": {
          "maximum": 6,
          "minimum": 1,
          "title": "Slot",
          "type": "integer"
        },
        "point": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Point"
        },
        "direction": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "enum": [
                "+x",
                "-x",
                "+y",
                "-y",
                "+z",
                "-z",
                "up",
                "down",
                "camera_forward"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Direction"
        },
        "retained_side": {
          "anyOf": [
            {
              "enum": [
                "positive",
                "negative"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Retained Side"
        },
        "enabled": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Enabled"
        }
      },
      "required": [
        "slot"
      ],
      "title": "PlanePatch",
      "type": "object"
    }
  },
  "properties": {
    "planes": {
      "items": {
        "anyOf": [
          {
            "$ref": "#/$defs/Plane"
          },
          {
            "$ref": "#/$defs/PlanePatch"
          }
        ]
      },
      "maxItems": 6,
      "minItems": 1,
      "title": "Planes",
      "type": "array"
    },
    "mode": {
      "default": "replace",
      "enum": [
        "replace",
        "patch"
      ],
      "title": "Mode",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "required": [
    "planes"
  ],
  "title": "navis_section_set_planesArguments",
  "type": "object"
}
```

## `navis_section_slice`

Keep a band of the specified thickness centered at a world point or elevation. Opt in to keeping compatible clipping planes.

```json
{
  "properties": {
    "thickness_m": {
      "exclusiveMinimum": 0,
      "title": "Thickness M",
      "type": "number"
    },
    "center": {
      "anyOf": [
        {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Center"
    },
    "elevation_m": {
      "anyOf": [
        {
          "type": "number"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Elevation M"
    },
    "direction": {
      "anyOf": [
        {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "type": "array"
        },
        {
          "enum": [
            "+x",
            "-x",
            "+y",
            "-y",
            "+z",
            "-z",
            "up",
            "down",
            "camera_forward"
          ],
          "type": "string"
        }
      ],
      "default": "up",
      "title": "Direction"
    },
    "keep_existing": {
      "default": false,
      "title": "Keep Existing",
      "type": "boolean"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "required": [
    "thickness_m"
  ],
  "title": "navis_section_sliceArguments",
  "type": "object"
}
```

## `navis_section_transform`

Move, rotate, resize or flip existing sectioning. Pass two opposing slots to move a slice without changing its thickness.

```json
{
  "$defs": {
    "Transform": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "translate",
            "move_normal",
            "rotate",
            "resize",
            "offset_bounds",
            "flip"
          ],
          "title": "Kind",
          "type": "string"
        },
        "delta": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Delta"
        },
        "frame": {
          "anyOf": [
            {
              "enum": [
                "world",
                "box_local"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Frame"
        },
        "distance_m": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Distance M"
        },
        "axis": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Axis"
        },
        "angle_deg": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Angle Deg"
        },
        "pivot": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Pivot"
        },
        "dimensions": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "exclusiveMinimum": 0,
                  "type": "number"
                },
                {
                  "exclusiveMinimum": 0,
                  "type": "number"
                },
                {
                  "exclusiveMinimum": 0,
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Dimensions"
        },
        "delta_m": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Delta M"
        }
      },
      "required": [
        "kind"
      ],
      "title": "Transform",
      "type": "object"
    }
  },
  "properties": {
    "target": {
      "anyOf": [
        {
          "const": "box",
          "type": "string"
        },
        {
          "items": {
            "maximum": 6,
            "minimum": 1,
            "type": "integer"
          },
          "maxItems": 6,
          "minItems": 1,
          "type": "array"
        }
      ],
      "title": "Target"
    },
    "operation": {
      "$ref": "#/$defs/Transform"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected State Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "required": [
    "target",
    "operation"
  ],
  "title": "navis_section_transformArguments",
  "type": "object"
}
```

## `navis_select_issue`

Selecciona en Navisworks los elementos de un problema.

Cambiar la selección es una mutación del documento, aunque no se guarde: se
exige la huella y se valida el target, como cualquier otra. Antes no lo
hacía, así que después de cerrar Torre A y abrir Torre B esta herramienta
mandaba los path id del análisis anterior y el complemento seleccionaba lo
que esos identificadores nombraran en el modelo nuevo.

```json
{
  "properties": {
    "issue_id": {
      "title": "Issue Id",
      "type": "string"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "required": [
    "issue_id"
  ],
  "title": "navis_select_issueArguments",
  "type": "object"
}
```

## `navis_select_items`

Preview changes to live selection using paths, complete results or a scoped query. Select all and invert require explicit scope and granularity. Apply with the preview identifiers and an idempotency key.

```json
{
  "$defs": {
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    }
  },
  "properties": {
    "mode": {
      "anyOf": [
        {
          "enum": [
            "replace",
            "add",
            "remove",
            "intersect",
            "clear",
            "select_all",
            "invert"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Mode"
    },
    "path_ids": {
      "anyOf": [
        {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Path Ids"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "result_ref": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Result Ref"
    },
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "where": {
      "anyOf": [
        {
          "$ref": "#/$defs/Where"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "expected_selection_state": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Selection State"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_select_itemsArguments",
  "type": "object"
}
```

## `navis_sessions`

Instancias de Navisworks activas, con su documento y su target_id.

Un coordinador tiene a menudo dos abiertas —2024 con el modelo archivado
y 2026 con el vivo, o dos proyectos a la vez—. Cada una publica su propia
sesión: aquí se ven todas, con cuál está seleccionada.

```json
{
  "properties": {},
  "title": "navis_sessionsArguments",
  "type": "object"
}
```

## `navis_set_disciplines`

Fija el mapeo archivo → disciplina, sobrescribiendo la heurística.

mapping: {"PROY-HVAC-T1.rvt": "HVAC", ...}

```json
{
  "properties": {
    "mapping": {
      "additionalProperties": {
        "type": "string"
      },
      "title": "Mapping",
      "type": "object"
    }
  },
  "required": [
    "mapping"
  ],
  "title": "navis_set_disciplinesArguments",
  "type": "object"
}
```

## `navis_set_status`

Marca los cruces de esos problemas con un estado (New/Active/Reviewed/Approved/Resolved).

```json
{
  "properties": {
    "issue_ids": {
      "items": {
        "type": "string"
      },
      "title": "Issue Ids",
      "type": "array"
    },
    "status": {
      "default": "Reviewed",
      "title": "Status",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "idempotency_key": {
      "default": "",
      "title": "Idempotency Key",
      "type": "string"
    }
  },
  "required": [
    "issue_ids"
  ],
  "title": "navis_set_statusArguments",
  "type": "object"
}
```

## `navis_snapshot`

Guarda todas las incidencias con IDs persistentes, perfil y revisión del modelo.

```json
{
  "properties": {
    "path": {
      "title": "Path",
      "type": "string"
    },
    "overwrite": {
      "default": false,
      "title": "Overwrite",
      "type": "boolean"
    },
    "mode": {
      "default": "issues",
      "enum": [
        "issues",
        "native"
      ],
      "title": "Mode",
      "type": "string"
    }
  },
  "required": [
    "path"
  ],
  "title": "navis_snapshotArguments",
  "type": "object"
}
```

## `navis_spatial_compare_items`

Compare pairs of explicit occurrence paths from the same document revision.

Reports bounding-box centers, offsets, distances, intersection and containment.
A comparison page contains pairs and does not represent a selectable result.

```json
{
  "$defs": {
    "Length": {
      "additionalProperties": false,
      "properties": {
        "value": {
          "minimum": 0,
          "title": "Value",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "value",
        "unit"
      ],
      "title": "Length",
      "type": "object"
    }
  },
  "properties": {
    "path_ids": {
      "anyOf": [
        {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 32,
          "minItems": 2,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Path Ids"
    },
    "up_vector": {
      "anyOf": [
        {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Up Vector"
    },
    "tolerance": {
      "anyOf": [
        {
          "$ref": "#/$defs/Length"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    }
  },
  "title": "navis_spatial_compare_itemsArguments",
  "type": "object"
}
```

## `navis_spatial_find_by_relation`

Find candidates above, below, beside, overlapping, or separated from references.

Directly above or below requires positive horizontal projection overlap. Results
contain occurrence paths and reference evidence for AABB screening.

```json
{
  "$defs": {
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "Length": {
      "additionalProperties": false,
      "properties": {
        "value": {
          "minimum": 0,
          "title": "Value",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "value",
        "unit"
      ],
      "title": "Length",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    }
  },
  "properties": {
    "references": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "References"
    },
    "relation": {
      "anyOf": [
        {
          "enum": [
            "above",
            "below",
            "directly_above",
            "directly_below",
            "horizontally_adjacent",
            "vertical_overlap",
            "horizontal_overlap",
            "intersects",
            "contained_by",
            "contains",
            "separated_by"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Relation"
    },
    "max_gap": {
      "anyOf": [
        {
          "$ref": "#/$defs/Length"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "min_distance": {
      "anyOf": [
        {
          "$ref": "#/$defs/Length"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "max_distance": {
      "anyOf": [
        {
          "$ref": "#/$defs/Length"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "metric": {
      "anyOf": [
        {
          "enum": [
            "aabb_min",
            "center_to_center",
            "horizontal",
            "vertical"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Metric"
    },
    "contact": {
      "anyOf": [
        {
          "enum": [
            "include",
            "exclude"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Contact"
    },
    "exclude_reference": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Exclude Reference"
    },
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "where": {
      "anyOf": [
        {
          "$ref": "#/$defs/Where"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "case_sensitive": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Case Sensitive"
    },
    "include_bounds": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Include Bounds"
    },
    "tolerance": {
      "anyOf": [
        {
          "$ref": "#/$defs/Length"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "up_vector": {
      "anyOf": [
        {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Up Vector"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_spatial_find_by_relationArguments",
  "type": "object"
}
```

## `navis_spatial_find_nearby`

Return elements within a distance, the nearest N, or both.

Each reference is measured independently. The default metric is minimum AABB
distance in federation metres. Use Clash Detective to verify physical clearance.

```json
{
  "$defs": {
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "Length": {
      "additionalProperties": false,
      "properties": {
        "value": {
          "minimum": 0,
          "title": "Value",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "value",
        "unit"
      ],
      "title": "Length",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "Point": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "point",
          "title": "Kind",
          "type": "string"
        },
        "xyz": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyz",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "xyz",
        "unit"
      ],
      "title": "Point",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    }
  },
  "properties": {
    "reference": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "point": "#/$defs/Point",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            },
            {
              "$ref": "#/$defs/Point"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Reference"
    },
    "max_distance": {
      "anyOf": [
        {
          "$ref": "#/$defs/Length"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "top_n": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Top N"
    },
    "metric": {
      "anyOf": [
        {
          "enum": [
            "aabb_min",
            "center_to_center",
            "horizontal",
            "vertical"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Metric"
    },
    "group_by": {
      "anyOf": [
        {
          "enum": [
            "combined",
            "reference"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Group By"
    },
    "exclude_reference": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Exclude Reference"
    },
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "where": {
      "anyOf": [
        {
          "$ref": "#/$defs/Where"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "case_sensitive": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Case Sensitive"
    },
    "include_bounds": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Include Bounds"
    },
    "tolerance": {
      "anyOf": [
        {
          "$ref": "#/$defs/Length"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "up_vector": {
      "anyOf": [
        {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Up Vector"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_spatial_find_nearbyArguments",
  "type": "object"
}
```

## `navis_spatial_search_region`

Screen world-space bounds against XYZ, item-union bounds, or an elevation slab.

Accepts typed property filters and model scopes. Defaults to inclusive overlap.
Room and shaft results use approximate bounds. Use a cursor to page or a complete
result_ref to pass the entire result to another tool.

```json
{
  "$defs": {
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "ElevationRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "elevation",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "ElevationRegion",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "ItemRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "item_bounds",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ItemRegion",
      "type": "object"
    },
    "Length": {
      "additionalProperties": false,
      "properties": {
        "value": {
          "minimum": 0,
          "title": "Value",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "value",
        "unit"
      ],
      "title": "Length",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    },
    "XYZRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "xyz",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "XYZRegion",
      "type": "object"
    }
  },
  "properties": {
    "region": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "elevation": "#/$defs/ElevationRegion",
              "item_bounds": "#/$defs/ItemRegion",
              "xyz": "#/$defs/XYZRegion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/XYZRegion"
            },
            {
              "$ref": "#/$defs/ItemRegion"
            },
            {
              "$ref": "#/$defs/ElevationRegion"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Region"
    },
    "relation": {
      "anyOf": [
        {
          "enum": [
            "intersects",
            "contained",
            "center"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Relation"
    },
    "padding": {
      "anyOf": [
        {
          "$ref": "#/$defs/Length"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "contact": {
      "anyOf": [
        {
          "enum": [
            "include",
            "exclude"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Contact"
    },
    "scope": {
      "anyOf": [
        {
          "$ref": "#/$defs/Scope"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "where": {
      "anyOf": [
        {
          "$ref": "#/$defs/Where"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "granularity": {
      "anyOf": [
        {
          "enum": [
            "node",
            "geometry",
            "engineering_object",
            "composite",
            "source_root"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Granularity"
    },
    "case_sensitive": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Case Sensitive"
    },
    "include_bounds": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Include Bounds"
    },
    "tolerance": {
      "anyOf": [
        {
          "$ref": "#/$defs/Length"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "up_vector": {
      "anyOf": [
        {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Up Vector"
    },
    "limit": {
      "anyOf": [
        {
          "maximum": 200,
          "minimum": 1,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "cursor": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_spatial_search_regionArguments",
  "type": "object"
}
```

## `navis_target`

Fija a qué instancia de Navisworks van las llamadas siguientes.

Obligatorio para mutar cuando hay más de una abierta: elegir en silencio
la última es cómo un plan calculado sobre Torre A termina escrito en
Torre B. Los ids salen de navis_sessions.

```json
{
  "properties": {
    "target_id": {
      "title": "Target Id",
      "type": "string"
    }
  },
  "required": [
    "target_id"
  ],
  "title": "navis_targetArguments",
  "type": "object"
}
```

## `navis_update_set`

Preview a membership edit or replacement search definition.

Applying requires a host with verified identity-preserving replacement support.

```json
{
  "$defs": {
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "GuidRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "GuidRef",
      "type": "object"
    },
    "MembershipChange": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "replace_members",
            "add_members",
            "remove_members"
          ],
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "MembershipChange",
      "type": "object"
    },
    "NativeCondition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/PropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        },
        "value_type": {
          "anyOf": [
            {
              "enum": [
                "display_string",
                "identifier_string",
                "boolean",
                "int32",
                "double"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value Type"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "NativeCondition",
      "type": "object"
    },
    "NativeDefinition": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "search",
          "default": "search",
          "title": "Kind",
          "type": "string"
        },
        "where": {
          "$ref": "#/$defs/NativeWhere"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/NativeScope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "case_sensitive": {
          "default": true,
          "title": "Case Sensitive",
          "type": "boolean"
        },
        "prune_below_match": {
          "default": false,
          "title": "Prune Below Match",
          "type": "boolean"
        }
      },
      "required": [
        "where"
      ],
      "title": "NativeDefinition",
      "type": "object"
    },
    "NativeGroup": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/NativeCondition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "NativeGroup",
      "type": "object"
    },
    "NativeScope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        }
      },
      "title": "NativeScope",
      "type": "object"
    },
    "NativeWhere": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/NativeGroup"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "NativeWhere",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "default": "internal",
          "enum": [
            "internal",
            "display"
          ],
          "title": "Name Mode",
          "type": "string"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "PropertyBinding",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "SearchChange": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "replace_search",
          "title": "Kind",
          "type": "string"
        },
        "definition": {
          "$ref": "#/$defs/NativeDefinition"
        }
      },
      "required": [
        "kind",
        "definition"
      ],
      "title": "SearchChange",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "set_ref": {
      "anyOf": [
        {
          "$ref": "#/$defs/GuidRef"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "change": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "add_members": "#/$defs/MembershipChange",
              "remove_members": "#/$defs/MembershipChange",
              "replace_members": "#/$defs/MembershipChange",
              "replace_search": "#/$defs/SearchChange"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/MembershipChange"
            },
            {
              "$ref": "#/$defs/SearchChange"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Change"
    },
    "allow_empty": {
      "anyOf": [
        {
          "type": "boolean"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Allow Empty"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_update_setArguments",
  "type": "object"
}
```

## `navis_viewpoint_activate`

Apply the saved camera immediately, or preview selective activation of supported native viewpoint attributes.

```json
{
  "$defs": {
    "ViewpointRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Guid"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "index_path": {
          "anyOf": [
            {
              "items": {
                "type": "integer"
              },
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Index Path"
        },
        "tree_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Tree Revision"
        }
      },
      "title": "ViewpointRef",
      "type": "object"
    }
  },
  "properties": {
    "ref": {
      "anyOf": [
        {
          "$ref": "#/$defs/ViewpointRef"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "mode": {
      "default": "camera",
      "enum": [
        "camera",
        "selective",
        "full"
      ],
      "title": "Mode",
      "type": "string"
    },
    "preserve_working": {
      "default": true,
      "title": "Preserve Working",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "components": {
      "anyOf": [
        {
          "items": {
            "enum": [
              "camera",
              "projection",
              "sectioning",
              "display",
              "visibility",
              "appearance"
            ],
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Components"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    }
  },
  "title": "navis_viewpoint_activateArguments",
  "type": "object"
}
```

## `navis_viewpoint_create`

Preview camera viewpoint creation from the current camera, a detached pose, a fit target or a native clash camera. Apply the preview by plan ID.

```json
{
  "$defs": {
    "Angles": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "euler",
          "title": "Kind",
          "type": "string"
        },
        "yaw_deg": {
          "default": 0,
          "title": "Yaw Deg",
          "type": "number"
        },
        "pitch_deg": {
          "default": 0,
          "title": "Pitch Deg",
          "type": "number"
        },
        "roll_deg": {
          "default": 0,
          "title": "Roll Deg",
          "type": "number"
        }
      },
      "required": [
        "kind"
      ],
      "title": "Angles",
      "type": "object"
    },
    "BoxTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "box",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "default": "m",
          "minLength": 1,
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max"
      ],
      "title": "BoxTarget",
      "type": "object"
    },
    "ClashTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clash",
          "title": "Kind",
          "type": "string"
        },
        "clash_guid": {
          "minLength": 1,
          "title": "Clash Guid",
          "type": "string"
        },
        "test_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "scope": {
          "default": "elements",
          "enum": [
            "location",
            "elements"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "clash_guid"
      ],
      "title": "ClashTarget",
      "type": "object"
    },
    "ClashView": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clash_view",
          "title": "Kind",
          "type": "string"
        },
        "target": {
          "$ref": "#/$defs/ClashTarget"
        }
      },
      "required": [
        "kind",
        "target"
      ],
      "title": "ClashView",
      "type": "object"
    },
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "CurrentView": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentView",
      "type": "object"
    },
    "Direction": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "direction",
          "title": "Kind",
          "type": "string"
        },
        "direction": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Direction",
          "type": "array"
        },
        "up": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Up"
        }
      },
      "required": [
        "kind",
        "direction"
      ],
      "title": "Direction",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "ElevationRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "elevation",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "ElevationRegion",
      "type": "object"
    },
    "Fit": {
      "additionalProperties": false,
      "properties": {
        "target": {
          "discriminator": {
            "mapping": {
              "box": "#/$defs/BoxTarget",
              "clash": "#/$defs/ClashTarget",
              "model": "#/$defs/ScopeTarget",
              "paths": "#/$defs/PathsTarget",
              "point": "#/$defs/PointTarget",
              "query": "#/$defs/QueryTarget",
              "region": "#/$defs/RegionTarget",
              "result": "#/$defs/ResultTarget",
              "selection": "#/$defs/ScopeTarget",
              "set": "#/$defs/SetTarget",
              "visible": "#/$defs/ScopeTarget"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ScopeTarget"
            },
            {
              "$ref": "#/$defs/PathsTarget"
            },
            {
              "$ref": "#/$defs/SetTarget"
            },
            {
              "$ref": "#/$defs/ResultTarget"
            },
            {
              "$ref": "#/$defs/QueryTarget"
            },
            {
              "$ref": "#/$defs/ClashTarget"
            },
            {
              "$ref": "#/$defs/RegionTarget"
            },
            {
              "$ref": "#/$defs/PointTarget"
            },
            {
              "$ref": "#/$defs/BoxTarget"
            }
          ],
          "title": "Target"
        },
        "orientation": {
          "anyOf": [
            {
              "discriminator": {
                "mapping": {
                  "direction": "#/$defs/Direction",
                  "euler": "#/$defs/Angles",
                  "look_at": "#/$defs/LookAt",
                  "preset": "#/$defs/Preset",
                  "quaternion": "#/$defs/Quaternion"
                },
                "propertyName": "kind"
              },
              "oneOf": [
                {
                  "$ref": "#/$defs/Preset"
                },
                {
                  "$ref": "#/$defs/Direction"
                },
                {
                  "$ref": "#/$defs/LookAt"
                },
                {
                  "$ref": "#/$defs/Angles"
                },
                {
                  "$ref": "#/$defs/Quaternion"
                }
              ]
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Orientation"
        },
        "margin": {
          "default": 0.1,
          "exclusiveMaximum": 0.5,
          "minimum": 0,
          "title": "Margin",
          "type": "number"
        },
        "include_hidden": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include Hidden"
        },
        "bounds_mode": {
          "default": "unclipped",
          "enum": [
            "unclipped",
            "section_intersection"
          ],
          "title": "Bounds Mode",
          "type": "string"
        }
      },
      "required": [
        "target"
      ],
      "title": "Fit",
      "type": "object"
    },
    "FitView": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "fit",
          "title": "Kind",
          "type": "string"
        },
        "fit": {
          "$ref": "#/$defs/Fit"
        }
      },
      "required": [
        "kind",
        "fit"
      ],
      "title": "FitView",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "ItemRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "item_bounds",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ItemRegion",
      "type": "object"
    },
    "LookAt": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "look_at",
          "title": "Kind",
          "type": "string"
        },
        "target": {
          "discriminator": {
            "mapping": {
              "box": "#/$defs/BoxTarget",
              "clash": "#/$defs/ClashTarget",
              "model": "#/$defs/ScopeTarget",
              "paths": "#/$defs/PathsTarget",
              "point": "#/$defs/PointTarget",
              "query": "#/$defs/QueryTarget",
              "region": "#/$defs/RegionTarget",
              "result": "#/$defs/ResultTarget",
              "selection": "#/$defs/ScopeTarget",
              "set": "#/$defs/SetTarget",
              "visible": "#/$defs/ScopeTarget"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ScopeTarget"
            },
            {
              "$ref": "#/$defs/PathsTarget"
            },
            {
              "$ref": "#/$defs/SetTarget"
            },
            {
              "$ref": "#/$defs/ResultTarget"
            },
            {
              "$ref": "#/$defs/QueryTarget"
            },
            {
              "$ref": "#/$defs/ClashTarget"
            },
            {
              "$ref": "#/$defs/RegionTarget"
            },
            {
              "$ref": "#/$defs/PointTarget"
            },
            {
              "$ref": "#/$defs/BoxTarget"
            }
          ],
          "title": "Target"
        },
        "up": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Up"
        }
      },
      "required": [
        "kind",
        "target"
      ],
      "title": "LookAt",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PathsTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        },
        "expected_model_revision": {
          "minLength": 1,
          "title": "Expected Model Revision",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "path_ids",
        "expected_model_revision"
      ],
      "title": "PathsTarget",
      "type": "object"
    },
    "Point": {
      "additionalProperties": false,
      "properties": {
        "xyz": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyz",
          "type": "array"
        },
        "frame": {
          "default": "world",
          "enum": [
            "world",
            "document"
          ],
          "title": "Frame",
          "type": "string"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "xyz"
      ],
      "title": "Point",
      "type": "object"
    },
    "PointTarget": {
      "additionalProperties": false,
      "properties": {
        "xyz": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyz",
          "type": "array"
        },
        "frame": {
          "default": "world",
          "enum": [
            "world",
            "document"
          ],
          "title": "Frame",
          "type": "string"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        },
        "kind": {
          "const": "point",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "xyz",
        "kind"
      ],
      "title": "PointTarget",
      "type": "object"
    },
    "Pose": {
      "additionalProperties": false,
      "properties": {
        "position": {
          "anyOf": [
            {
              "$ref": "#/$defs/Point"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "orientation": {
          "anyOf": [
            {
              "discriminator": {
                "mapping": {
                  "direction": "#/$defs/Direction",
                  "euler": "#/$defs/Angles",
                  "look_at": "#/$defs/LookAt",
                  "preset": "#/$defs/Preset",
                  "quaternion": "#/$defs/Quaternion"
                },
                "propertyName": "kind"
              },
              "oneOf": [
                {
                  "$ref": "#/$defs/Preset"
                },
                {
                  "$ref": "#/$defs/Direction"
                },
                {
                  "$ref": "#/$defs/LookAt"
                },
                {
                  "$ref": "#/$defs/Angles"
                },
                {
                  "$ref": "#/$defs/Quaternion"
                }
              ]
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Orientation"
        },
        "projection": {
          "anyOf": [
            {
              "enum": [
                "perspective",
                "orthographic"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Projection"
        },
        "vertical_fov_deg": {
          "anyOf": [
            {
              "exclusiveMinimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Vertical Fov Deg"
        },
        "ortho_height_m": {
          "anyOf": [
            {
              "exclusiveMinimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Ortho Height M"
        },
        "focal_point": {
          "anyOf": [
            {
              "$ref": "#/$defs/Point"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "preserve_framing": {
          "default": true,
          "title": "Preserve Framing",
          "type": "boolean"
        }
      },
      "title": "Pose",
      "type": "object"
    },
    "PoseView": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "pose",
          "title": "Kind",
          "type": "string"
        },
        "pose": {
          "$ref": "#/$defs/Pose"
        }
      },
      "required": [
        "kind",
        "pose"
      ],
      "title": "PoseView",
      "type": "object"
    },
    "Preset": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "preset",
          "title": "Kind",
          "type": "string"
        },
        "name": {
          "enum": [
            "top",
            "bottom",
            "front",
            "back",
            "left",
            "right",
            "iso"
          ],
          "title": "Name",
          "type": "string"
        },
        "octant": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                },
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                },
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Octant"
        }
      },
      "required": [
        "kind",
        "name"
      ],
      "title": "Preset",
      "type": "object"
    },
    "Quaternion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "quaternion",
          "title": "Kind",
          "type": "string"
        },
        "xyzw": {
          "maxItems": 4,
          "minItems": 4,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyzw",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "xyzw"
      ],
      "title": "Quaternion",
      "type": "object"
    },
    "QueryTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "query",
          "title": "Kind",
          "type": "string"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind"
      ],
      "title": "QueryTarget",
      "type": "object"
    },
    "RegionTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "region",
          "title": "Kind",
          "type": "string"
        },
        "region": {
          "discriminator": {
            "mapping": {
              "elevation": "#/$defs/ElevationRegion",
              "item_bounds": "#/$defs/ItemRegion",
              "xyz": "#/$defs/XYZRegion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/XYZRegion"
            },
            {
              "$ref": "#/$defs/ItemRegion"
            },
            {
              "$ref": "#/$defs/ElevationRegion"
            }
          ],
          "title": "Region"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        }
      },
      "required": [
        "kind",
        "region"
      ],
      "title": "RegionTarget",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "ResultTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "ResultTarget",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "ScopeTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "model",
            "visible",
            "selection"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "ScopeTarget",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SetTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "set",
          "title": "Kind",
          "type": "string"
        },
        "reference": {
          "anyOf": [
            {
              "$ref": "#/$defs/SetGuid"
            },
            {
              "$ref": "#/$defs/SetName"
            }
          ],
          "title": "Reference"
        }
      },
      "required": [
        "kind",
        "reference"
      ],
      "title": "SetTarget",
      "type": "object"
    },
    "ViewpointRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Guid"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "index_path": {
          "anyOf": [
            {
              "items": {
                "type": "integer"
              },
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Index Path"
        },
        "tree_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Tree Revision"
        }
      },
      "title": "ViewpointRef",
      "type": "object"
    },
    "ViewpointSpec": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder": {
          "anyOf": [
            {
              "$ref": "#/$defs/ViewpointRef"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "create_folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Create Folder Path"
        },
        "source": {
          "discriminator": {
            "mapping": {
              "clash_view": "#/$defs/ClashView",
              "current": "#/$defs/CurrentView",
              "fit": "#/$defs/FitView",
              "pose": "#/$defs/PoseView"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/CurrentView"
            },
            {
              "$ref": "#/$defs/PoseView"
            },
            {
              "$ref": "#/$defs/FitView"
            },
            {
              "$ref": "#/$defs/ClashView"
            }
          ],
          "title": "Source"
        },
        "include": {
          "anyOf": [
            {
              "items": {
                "enum": [
                  "section",
                  "visibility",
                  "appearance",
                  "display"
                ],
                "type": "string"
              },
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Include"
        }
      },
      "required": [
        "name",
        "source"
      ],
      "title": "ViewpointSpec",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    },
    "XYZRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "xyz",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "XYZRegion",
      "type": "object"
    }
  },
  "properties": {
    "specs": {
      "anyOf": [
        {
          "items": {
            "$ref": "#/$defs/ViewpointSpec"
          },
          "maxItems": 32,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Specs"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_viewpoint_createArguments",
  "type": "object"
}
```

## `navis_viewpoint_get`

Read the saved viewpoint camera, metadata and native visibility and appearance flags. Resolve by GUID or qualified reference.

```json
{
  "$defs": {
    "ViewpointRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Guid"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "index_path": {
          "anyOf": [
            {
              "items": {
                "type": "integer"
              },
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Index Path"
        },
        "tree_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Tree Revision"
        }
      },
      "title": "ViewpointRef",
      "type": "object"
    }
  },
  "properties": {
    "ref": {
      "$ref": "#/$defs/ViewpointRef"
    },
    "include_comments": {
      "default": false,
      "title": "Include Comments",
      "type": "boolean"
    }
  },
  "required": [
    "ref"
  ],
  "title": "navis_viewpoint_getArguments",
  "type": "object"
}
```

## `navis_viewpoint_list`

List native saved items under a folder, including item types, references and the current saved association.

```json
{
  "$defs": {
    "ViewpointRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Guid"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "index_path": {
          "anyOf": [
            {
              "items": {
                "type": "integer"
              },
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Index Path"
        },
        "tree_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Tree Revision"
        }
      },
      "title": "ViewpointRef",
      "type": "object"
    }
  },
  "properties": {
    "folder": {
      "anyOf": [
        {
          "$ref": "#/$defs/ViewpointRef"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "recursive": {
      "default": false,
      "title": "Recursive",
      "type": "boolean"
    },
    "name_contains": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Name Contains"
    },
    "types": {
      "anyOf": [
        {
          "items": {
            "enum": [
              "folder",
              "viewpoint",
              "animation",
              "other"
            ],
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Types"
    },
    "limit": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "cursor": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Cursor"
    }
  },
  "title": "navis_viewpoint_listArguments",
  "type": "object"
}
```

## `navis_viewpoint_organize`

Preview one native folder creation, rename, move, reorder or delete. Recursive deletion requires explicit scope in the preview.

```json
{
  "$defs": {
    "CreateViewpointFolder": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "create_folder",
          "title": "Kind",
          "type": "string"
        },
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "parent": {
          "anyOf": [
            {
              "$ref": "#/$defs/ViewpointRef"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind",
        "name"
      ],
      "title": "CreateViewpointFolder",
      "type": "object"
    },
    "DeleteViewpoint": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "delete",
          "title": "Kind",
          "type": "string"
        },
        "ref": {
          "$ref": "#/$defs/ViewpointRef"
        },
        "recursive": {
          "default": false,
          "title": "Recursive",
          "type": "boolean"
        }
      },
      "required": [
        "kind",
        "ref"
      ],
      "title": "DeleteViewpoint",
      "type": "object"
    },
    "MoveViewpoint": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "move",
          "title": "Kind",
          "type": "string"
        },
        "ref": {
          "$ref": "#/$defs/ViewpointRef"
        },
        "parent": {
          "anyOf": [
            {
              "$ref": "#/$defs/ViewpointRef"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "before": {
          "anyOf": [
            {
              "$ref": "#/$defs/ViewpointRef"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind",
        "ref"
      ],
      "title": "MoveViewpoint",
      "type": "object"
    },
    "RenameViewpoint": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "rename",
          "title": "Kind",
          "type": "string"
        },
        "ref": {
          "$ref": "#/$defs/ViewpointRef"
        },
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "ref",
        "name"
      ],
      "title": "RenameViewpoint",
      "type": "object"
    },
    "ViewpointRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Guid"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "index_path": {
          "anyOf": [
            {
              "items": {
                "type": "integer"
              },
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Index Path"
        },
        "tree_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Tree Revision"
        }
      },
      "title": "ViewpointRef",
      "type": "object"
    }
  },
  "properties": {
    "operations": {
      "anyOf": [
        {
          "items": {
            "discriminator": {
              "mapping": {
                "create_folder": "#/$defs/CreateViewpointFolder",
                "delete": "#/$defs/DeleteViewpoint",
                "move": "#/$defs/MoveViewpoint",
                "rename": "#/$defs/RenameViewpoint"
              },
              "propertyName": "kind"
            },
            "oneOf": [
              {
                "$ref": "#/$defs/CreateViewpointFolder"
              },
              {
                "$ref": "#/$defs/RenameViewpoint"
              },
              {
                "$ref": "#/$defs/MoveViewpoint"
              },
              {
                "$ref": "#/$defs/DeleteViewpoint"
              }
            ]
          },
          "maxItems": 1,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Operations"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_viewpoint_organizeArguments",
  "type": "object"
}
```

## `navis_viewpoint_transfer`

Export a camera and metadata manifest or preview importing its cameras into an aligned federation. Apply an import with the returned plan ID.

```json
{
  "$defs": {
    "ExportViewpoints": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "export",
          "title": "Kind",
          "type": "string"
        },
        "refs": {
          "items": {
            "$ref": "#/$defs/ViewpointRef"
          },
          "maxItems": 32,
          "minItems": 1,
          "title": "Refs",
          "type": "array"
        },
        "path": {
          "minLength": 1,
          "title": "Path",
          "type": "string"
        },
        "overwrite": {
          "default": false,
          "title": "Overwrite",
          "type": "boolean"
        }
      },
      "required": [
        "kind",
        "refs",
        "path"
      ],
      "title": "ExportViewpoints",
      "type": "object"
    },
    "ImportViewpoints": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "import",
          "title": "Kind",
          "type": "string"
        },
        "path": {
          "minLength": 1,
          "title": "Path",
          "type": "string"
        },
        "destination": {
          "anyOf": [
            {
              "$ref": "#/$defs/ViewpointRef"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "confirm_same_world_frame": {
          "const": true,
          "title": "Confirm Same World Frame",
          "type": "boolean"
        }
      },
      "required": [
        "kind",
        "path",
        "confirm_same_world_frame"
      ],
      "title": "ImportViewpoints",
      "type": "object"
    },
    "ViewpointRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Guid"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "index_path": {
          "anyOf": [
            {
              "items": {
                "type": "integer"
              },
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Index Path"
        },
        "tree_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Tree Revision"
        }
      },
      "title": "ViewpointRef",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "export": "#/$defs/ExportViewpoints",
              "import": "#/$defs/ImportViewpoints"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ExportViewpoints"
            },
            {
              "$ref": "#/$defs/ImportViewpoints"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Request"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_viewpoint_transferArguments",
  "type": "object"
}
```

## `navis_viewpoint_update`

Preview a selective update from the current view or a supplied camera. Verify saved viewpoint identity and review data.

```json
{
  "$defs": {
    "Angles": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "euler",
          "title": "Kind",
          "type": "string"
        },
        "yaw_deg": {
          "default": 0,
          "title": "Yaw Deg",
          "type": "number"
        },
        "pitch_deg": {
          "default": 0,
          "title": "Pitch Deg",
          "type": "number"
        },
        "roll_deg": {
          "default": 0,
          "title": "Roll Deg",
          "type": "number"
        }
      },
      "required": [
        "kind"
      ],
      "title": "Angles",
      "type": "object"
    },
    "BoxTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "box",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "default": "m",
          "minLength": 1,
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max"
      ],
      "title": "BoxTarget",
      "type": "object"
    },
    "ClashTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clash",
          "title": "Kind",
          "type": "string"
        },
        "clash_guid": {
          "minLength": 1,
          "title": "Clash Guid",
          "type": "string"
        },
        "test_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "scope": {
          "default": "elements",
          "enum": [
            "location",
            "elements"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "clash_guid"
      ],
      "title": "ClashTarget",
      "type": "object"
    },
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "CurrentView": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentView",
      "type": "object"
    },
    "Direction": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "direction",
          "title": "Kind",
          "type": "string"
        },
        "direction": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Direction",
          "type": "array"
        },
        "up": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Up"
        }
      },
      "required": [
        "kind",
        "direction"
      ],
      "title": "Direction",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "ElevationRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "elevation",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "ElevationRegion",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "ItemRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "item_bounds",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ItemRegion",
      "type": "object"
    },
    "LookAt": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "look_at",
          "title": "Kind",
          "type": "string"
        },
        "target": {
          "discriminator": {
            "mapping": {
              "box": "#/$defs/BoxTarget",
              "clash": "#/$defs/ClashTarget",
              "model": "#/$defs/ScopeTarget",
              "paths": "#/$defs/PathsTarget",
              "point": "#/$defs/PointTarget",
              "query": "#/$defs/QueryTarget",
              "region": "#/$defs/RegionTarget",
              "result": "#/$defs/ResultTarget",
              "selection": "#/$defs/ScopeTarget",
              "set": "#/$defs/SetTarget",
              "visible": "#/$defs/ScopeTarget"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ScopeTarget"
            },
            {
              "$ref": "#/$defs/PathsTarget"
            },
            {
              "$ref": "#/$defs/SetTarget"
            },
            {
              "$ref": "#/$defs/ResultTarget"
            },
            {
              "$ref": "#/$defs/QueryTarget"
            },
            {
              "$ref": "#/$defs/ClashTarget"
            },
            {
              "$ref": "#/$defs/RegionTarget"
            },
            {
              "$ref": "#/$defs/PointTarget"
            },
            {
              "$ref": "#/$defs/BoxTarget"
            }
          ],
          "title": "Target"
        },
        "up": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "type": "number"
                },
                {
                  "type": "number"
                },
                {
                  "type": "number"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Up"
        }
      },
      "required": [
        "kind",
        "target"
      ],
      "title": "LookAt",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PathsTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        },
        "expected_model_revision": {
          "minLength": 1,
          "title": "Expected Model Revision",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "path_ids",
        "expected_model_revision"
      ],
      "title": "PathsTarget",
      "type": "object"
    },
    "Point": {
      "additionalProperties": false,
      "properties": {
        "xyz": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyz",
          "type": "array"
        },
        "frame": {
          "default": "world",
          "enum": [
            "world",
            "document"
          ],
          "title": "Frame",
          "type": "string"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "xyz"
      ],
      "title": "Point",
      "type": "object"
    },
    "PointTarget": {
      "additionalProperties": false,
      "properties": {
        "xyz": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyz",
          "type": "array"
        },
        "frame": {
          "default": "world",
          "enum": [
            "world",
            "document"
          ],
          "title": "Frame",
          "type": "string"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        },
        "kind": {
          "const": "point",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "xyz",
        "kind"
      ],
      "title": "PointTarget",
      "type": "object"
    },
    "Pose": {
      "additionalProperties": false,
      "properties": {
        "position": {
          "anyOf": [
            {
              "$ref": "#/$defs/Point"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "orientation": {
          "anyOf": [
            {
              "discriminator": {
                "mapping": {
                  "direction": "#/$defs/Direction",
                  "euler": "#/$defs/Angles",
                  "look_at": "#/$defs/LookAt",
                  "preset": "#/$defs/Preset",
                  "quaternion": "#/$defs/Quaternion"
                },
                "propertyName": "kind"
              },
              "oneOf": [
                {
                  "$ref": "#/$defs/Preset"
                },
                {
                  "$ref": "#/$defs/Direction"
                },
                {
                  "$ref": "#/$defs/LookAt"
                },
                {
                  "$ref": "#/$defs/Angles"
                },
                {
                  "$ref": "#/$defs/Quaternion"
                }
              ]
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Orientation"
        },
        "projection": {
          "anyOf": [
            {
              "enum": [
                "perspective",
                "orthographic"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Projection"
        },
        "vertical_fov_deg": {
          "anyOf": [
            {
              "exclusiveMinimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Vertical Fov Deg"
        },
        "ortho_height_m": {
          "anyOf": [
            {
              "exclusiveMinimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Ortho Height M"
        },
        "focal_point": {
          "anyOf": [
            {
              "$ref": "#/$defs/Point"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "preserve_framing": {
          "default": true,
          "title": "Preserve Framing",
          "type": "boolean"
        }
      },
      "title": "Pose",
      "type": "object"
    },
    "PoseView": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "pose",
          "title": "Kind",
          "type": "string"
        },
        "pose": {
          "$ref": "#/$defs/Pose"
        }
      },
      "required": [
        "kind",
        "pose"
      ],
      "title": "PoseView",
      "type": "object"
    },
    "Preset": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "preset",
          "title": "Kind",
          "type": "string"
        },
        "name": {
          "enum": [
            "top",
            "bottom",
            "front",
            "back",
            "left",
            "right",
            "iso"
          ],
          "title": "Name",
          "type": "string"
        },
        "octant": {
          "anyOf": [
            {
              "maxItems": 3,
              "minItems": 3,
              "prefixItems": [
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                },
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                },
                {
                  "enum": [
                    1,
                    -1
                  ],
                  "type": "integer"
                }
              ],
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Octant"
        }
      },
      "required": [
        "kind",
        "name"
      ],
      "title": "Preset",
      "type": "object"
    },
    "Quaternion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "quaternion",
          "title": "Kind",
          "type": "string"
        },
        "xyzw": {
          "maxItems": 4,
          "minItems": 4,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Xyzw",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "xyzw"
      ],
      "title": "Quaternion",
      "type": "object"
    },
    "QueryTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "query",
          "title": "Kind",
          "type": "string"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind"
      ],
      "title": "QueryTarget",
      "type": "object"
    },
    "RegionTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "region",
          "title": "Kind",
          "type": "string"
        },
        "region": {
          "discriminator": {
            "mapping": {
              "elevation": "#/$defs/ElevationRegion",
              "item_bounds": "#/$defs/ItemRegion",
              "xyz": "#/$defs/XYZRegion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/XYZRegion"
            },
            {
              "$ref": "#/$defs/ItemRegion"
            },
            {
              "$ref": "#/$defs/ElevationRegion"
            }
          ],
          "title": "Region"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        }
      },
      "required": [
        "kind",
        "region"
      ],
      "title": "RegionTarget",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "ResultTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "ResultTarget",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "ScopeTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "model",
            "visible",
            "selection"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "ScopeTarget",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SetTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "set",
          "title": "Kind",
          "type": "string"
        },
        "reference": {
          "anyOf": [
            {
              "$ref": "#/$defs/SetGuid"
            },
            {
              "$ref": "#/$defs/SetName"
            }
          ],
          "title": "Reference"
        }
      },
      "required": [
        "kind",
        "reference"
      ],
      "title": "SetTarget",
      "type": "object"
    },
    "ViewpointRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Guid"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "index_path": {
          "anyOf": [
            {
              "items": {
                "type": "integer"
              },
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Index Path"
        },
        "tree_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Tree Revision"
        }
      },
      "title": "ViewpointRef",
      "type": "object"
    },
    "ViewpointUpdate": {
      "additionalProperties": false,
      "properties": {
        "ref": {
          "$ref": "#/$defs/ViewpointRef"
        },
        "source": {
          "discriminator": {
            "mapping": {
              "current": "#/$defs/CurrentView",
              "pose": "#/$defs/PoseView"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/CurrentView"
            },
            {
              "$ref": "#/$defs/PoseView"
            }
          ],
          "title": "Source"
        },
        "components": {
          "items": {
            "enum": [
              "camera",
              "projection",
              "sectioning",
              "display",
              "visibility",
              "appearance"
            ],
            "type": "string"
          },
          "maxItems": 6,
          "minItems": 1,
          "title": "Components",
          "type": "array"
        }
      },
      "required": [
        "ref",
        "source",
        "components"
      ],
      "title": "ViewpointUpdate",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    },
    "XYZRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "xyz",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "XYZRegion",
      "type": "object"
    }
  },
  "properties": {
    "request": {
      "anyOf": [
        {
          "$ref": "#/$defs/ViewpointUpdate"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    }
  },
  "title": "navis_viewpoint_updateArguments",
  "type": "object"
}
```

## `navis_visual_capture`

Capture the working view. Supply an explicit appearance target to capture scoped effective permanent materials.

```json
{
  "$defs": {
    "ClashTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "clash",
          "title": "Kind",
          "type": "string"
        },
        "clash_guid": {
          "minLength": 1,
          "title": "Clash Guid",
          "type": "string"
        },
        "test_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        },
        "scope": {
          "default": "elements",
          "enum": [
            "location",
            "elements"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "clash_guid"
      ],
      "title": "ClashTarget",
      "type": "object"
    },
    "Condition": {
      "additionalProperties": false,
      "properties": {
        "binding": {
          "anyOf": [
            {
              "$ref": "#/$defs/SearchPropertyBinding"
            },
            {
              "$ref": "#/$defs/DisplayName"
            }
          ],
          "title": "Binding"
        },
        "op": {
          "enum": [
            "equals",
            "not_equals",
            "contains",
            "not_contains",
            "starts_with",
            "ends_with",
            "wildcard",
            "greater_than",
            "greater_than_or_equal",
            "less_than",
            "less_than_or_equal",
            "between",
            "in",
            "not_in",
            "exists",
            "not_exists",
            "is_defined",
            "is_undefined"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "maxLength": 512,
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "values": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "maxLength": 512,
                    "type": "string"
                  },
                  {
                    "type": "boolean"
                  },
                  {
                    "type": "integer"
                  },
                  {
                    "type": "number"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Values"
        },
        "unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "binding",
        "op"
      ],
      "title": "Condition",
      "type": "object"
    },
    "CurrentSelection": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelection",
      "type": "object"
    },
    "DisplayName": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "display_name",
          "title": "Field",
          "type": "string"
        }
      },
      "required": [
        "field"
      ],
      "title": "DisplayName",
      "type": "object"
    },
    "ElevationRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "elevation",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "title": "Min",
          "type": "number"
        },
        "max": {
          "title": "Max",
          "type": "number"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "ElevationRegion",
      "type": "object"
    },
    "Group": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "$ref": "#/$defs/Condition"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "Group",
      "type": "object"
    },
    "ItemRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "item_bounds",
          "title": "Kind",
          "type": "string"
        },
        "items": {
          "discriminator": {
            "mapping": {
              "current_selection": "#/$defs/CurrentSelection",
              "paths": "#/$defs/Paths",
              "result": "#/$defs/Result",
              "saved_sets": "#/$defs/SavedSets"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/Paths"
            },
            {
              "$ref": "#/$defs/CurrentSelection"
            },
            {
              "$ref": "#/$defs/Result"
            },
            {
              "$ref": "#/$defs/SavedSets"
            }
          ],
          "title": "Items"
        }
      },
      "required": [
        "kind",
        "items"
      ],
      "title": "ItemRegion",
      "type": "object"
    },
    "Paths": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "Paths",
      "type": "object"
    },
    "PathsTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        },
        "expected_model_revision": {
          "minLength": 1,
          "title": "Expected Model Revision",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "path_ids",
        "expected_model_revision"
      ],
      "title": "PathsTarget",
      "type": "object"
    },
    "QueryTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "query",
          "title": "Kind",
          "type": "string"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "required": [
        "kind"
      ],
      "title": "QueryTarget",
      "type": "object"
    },
    "RegionTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "region",
          "title": "Kind",
          "type": "string"
        },
        "region": {
          "discriminator": {
            "mapping": {
              "elevation": "#/$defs/ElevationRegion",
              "item_bounds": "#/$defs/ItemRegion",
              "xyz": "#/$defs/XYZRegion"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/XYZRegion"
            },
            {
              "$ref": "#/$defs/ItemRegion"
            },
            {
              "$ref": "#/$defs/ElevationRegion"
            }
          ],
          "title": "Region"
        },
        "scope": {
          "anyOf": [
            {
              "$ref": "#/$defs/Scope"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "where": {
          "anyOf": [
            {
              "$ref": "#/$defs/Where"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "expected_model_revision": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Expected Model Revision"
        }
      },
      "required": [
        "kind",
        "region"
      ],
      "title": "RegionTarget",
      "type": "object"
    },
    "Result": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "Result",
      "type": "object"
    },
    "ResultTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "ResultTarget",
      "type": "object"
    },
    "SavedSets": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "saved_sets",
          "title": "Kind",
          "type": "string"
        },
        "sets": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SetGuid"
              },
              {
                "$ref": "#/$defs/SetName"
              }
            ]
          },
          "maxItems": 64,
          "minItems": 1,
          "title": "Sets",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "sets"
      ],
      "title": "SavedSets",
      "type": "object"
    },
    "Scope": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "default": "all_models",
          "enum": [
            "all_models",
            "sources",
            "current_selection",
            "paths",
            "saved_sets"
          ],
          "title": "Kind",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        },
        "path_ids": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 10000,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Path Ids"
        },
        "sets": {
          "anyOf": [
            {
              "items": {
                "anyOf": [
                  {
                    "$ref": "#/$defs/SetGuid"
                  },
                  {
                    "$ref": "#/$defs/SetName"
                  }
                ]
              },
              "maxItems": 64,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Sets"
        },
        "location": {
          "default": "self_and_descendants",
          "enum": [
            "self",
            "descendants",
            "self_and_descendants"
          ],
          "title": "Location",
          "type": "string"
        },
        "visible_only": {
          "default": false,
          "title": "Visible Only",
          "type": "boolean"
        }
      },
      "title": "Scope",
      "type": "object"
    },
    "ScopeTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "enum": [
            "model",
            "visible",
            "selection"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "ScopeTarget",
      "type": "object"
    },
    "SearchPropertyBinding": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "property",
          "default": "property",
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        },
        "source_unit": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "For native measurements, the verified unit of the raw property value.",
          "title": "Source Unit"
        }
      },
      "required": [
        "category_name",
        "property_name"
      ],
      "title": "SearchPropertyBinding",
      "type": "object"
    },
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    },
    "SetTarget": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "set",
          "title": "Kind",
          "type": "string"
        },
        "reference": {
          "anyOf": [
            {
              "$ref": "#/$defs/SetGuid"
            },
            {
              "$ref": "#/$defs/SetName"
            }
          ],
          "title": "Reference"
        }
      },
      "required": [
        "kind",
        "reference"
      ],
      "title": "SetTarget",
      "type": "object"
    },
    "Where": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/Group"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Where",
      "type": "object"
    },
    "XYZRegion": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "xyz",
          "title": "Kind",
          "type": "string"
        },
        "min": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Min",
          "type": "array"
        },
        "max": {
          "maxItems": 3,
          "minItems": 3,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Max",
          "type": "array"
        },
        "unit": {
          "enum": [
            "mm",
            "cm",
            "m",
            "in",
            "ft"
          ],
          "title": "Unit",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "min",
        "max",
        "unit"
      ],
      "title": "XYZRegion",
      "type": "object"
    }
  },
  "properties": {
    "components": {
      "anyOf": [
        {
          "items": {
            "enum": [
              "camera",
              "clipping",
              "selection",
              "active_viewpoint",
              "visibility",
              "appearance"
            ],
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Components"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    },
    "appearance_target": {
      "anyOf": [
        {
          "discriminator": {
            "mapping": {
              "clash": "#/$defs/ClashTarget",
              "model": "#/$defs/ScopeTarget",
              "paths": "#/$defs/PathsTarget",
              "query": "#/$defs/QueryTarget",
              "region": "#/$defs/RegionTarget",
              "result": "#/$defs/ResultTarget",
              "selection": "#/$defs/ScopeTarget",
              "set": "#/$defs/SetTarget",
              "visible": "#/$defs/ScopeTarget"
            },
            "propertyName": "kind"
          },
          "oneOf": [
            {
              "$ref": "#/$defs/ScopeTarget"
            },
            {
              "$ref": "#/$defs/PathsTarget"
            },
            {
              "$ref": "#/$defs/SetTarget"
            },
            {
              "$ref": "#/$defs/ResultTarget"
            },
            {
              "$ref": "#/$defs/QueryTarget"
            },
            {
              "$ref": "#/$defs/ClashTarget"
            },
            {
              "$ref": "#/$defs/RegionTarget"
            }
          ]
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Appearance Target"
    }
  },
  "title": "navis_visual_captureArguments",
  "type": "object"
}
```

## `navis_visual_restore`

Preview restoration of a working view checkpoint. Apply by plan ID. Conflicting manual changes require a new inspection.

```json
{
  "properties": {
    "snapshot_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Snapshot Id"
    },
    "components": {
      "anyOf": [
        {
          "items": {
            "enum": [
              "camera",
              "clipping",
              "selection",
              "visibility",
              "appearance",
              "active_viewpoint"
            ],
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Components"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "navis_visual_restoreArguments",
  "type": "object"
}
```

## `navis_work_plan`

El plan de trabajo: las decisiones agrupadas en paquetes ejecutables.

Mil decisiones ordenadas no son un plan. Nadie trabaja una lista de 1.375
ítems, y entregarla es como termina un informe de coordinación sin leer:
correcto, completo e inútil.

Esto devuelve paquetes. Primero los SISTÉMICOS —una decisión que cierra
cientos, como aprobar el listado de pasos— porque al aterrizar encogen
todo lo demás. Después SESIONES: una pareja de especialidades, una zona,
dimensionada para que quepa en una reunión, con un responsable. El resto
queda contado como cola, no listado, porque fingir que es accionable
infla el plan de vuelta a mil filas.

```json
{
  "properties": {
    "limit": {
      "default": 15,
      "title": "Limit",
      "type": "integer"
    },
    "session_max": {
      "default": 25,
      "title": "Session Max",
      "type": "integer"
    }
  },
  "title": "navis_work_planArguments",
  "type": "object"
}
```

## `visibility_get_state`

Read explicit hidden flags and visibility through ancestors. Capture an optional restore ID scoped to this document and session.

```json
{
  "properties": {
    "path_ids": {
      "anyOf": [
        {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 256,
          "minItems": 1,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Path Ids"
    },
    "capture": {
      "default": false,
      "title": "Capture",
      "type": "boolean"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "visibility_get_stateArguments",
  "type": "object"
}
```

## `visibility_hide_items`

Hide live model items by path, current selection, or a discovered property filter.

Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
Set run_async=True for larger models and retrieve the result with navis_job_status.

```json
{
  "$defs": {
    "AllOf": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SourceCriterion"
              },
              {
                "$ref": "#/$defs/PropertyCriterion"
              }
            ]
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "AllOf",
      "type": "object"
    },
    "CurrentSelectionSelector": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelectionSelector",
      "type": "object"
    },
    "Filter": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/AllOf"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Filter",
      "type": "object"
    },
    "FilterSelector": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "filter",
          "title": "Kind",
          "type": "string"
        },
        "filter": {
          "$ref": "#/$defs/Filter"
        }
      },
      "required": [
        "kind",
        "filter"
      ],
      "title": "FilterSelector",
      "type": "object"
    },
    "PathSelector": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "PathSelector",
      "type": "object"
    },
    "PropertyCriterion": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "enum": [
            "discipline",
            "category",
            "system",
            "level",
            "property"
          ],
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "op": {
          "enum": [
            "equals",
            "contains",
            "exists"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "value_type": {
          "anyOf": [
            {
              "enum": [
                "DisplayString",
                "IdentifierString",
                "Int32",
                "Nat32",
                "Double",
                "Boolean",
                "DateTime",
                "DoubleLength",
                "DoubleArea",
                "DoubleVolume",
                "DoubleAngle"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value Type"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "field",
        "category_name",
        "property_name",
        "op"
      ],
      "title": "PropertyCriterion",
      "type": "object"
    },
    "SourceCriterion": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "source_model",
          "title": "Field",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        }
      },
      "required": [
        "field"
      ],
      "title": "SourceCriterion",
      "type": "object"
    }
  },
  "properties": {
    "targets": {
      "discriminator": {
        "mapping": {
          "current_selection": "#/$defs/CurrentSelectionSelector",
          "filter": "#/$defs/FilterSelector",
          "paths": "#/$defs/PathSelector"
        },
        "propertyName": "kind"
      },
      "oneOf": [
        {
          "$ref": "#/$defs/PathSelector"
        },
        {
          "$ref": "#/$defs/CurrentSelectionSelector"
        },
        {
          "$ref": "#/$defs/FilterSelector"
        }
      ],
      "title": "Targets"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "targets"
  ],
  "title": "visibility_hide_itemsArguments",
  "type": "object"
}
```

## `visibility_isolate_by_filter`

Preview or isolate items with OR groups of AND criteria. Use internal names or unique display labels from navis_discover's property_catalog. Preview reports resolved internal bindings and match counts by model.

Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
Set run_async=True for larger models and retrieve the result with navis_job_status.

```json
{
  "$defs": {
    "AllOf": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SourceCriterion"
              },
              {
                "$ref": "#/$defs/PropertyCriterion"
              }
            ]
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "AllOf",
      "type": "object"
    },
    "Filter": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/AllOf"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Filter",
      "type": "object"
    },
    "PropertyCriterion": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "enum": [
            "discipline",
            "category",
            "system",
            "level",
            "property"
          ],
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "op": {
          "enum": [
            "equals",
            "contains",
            "exists"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "value_type": {
          "anyOf": [
            {
              "enum": [
                "DisplayString",
                "IdentifierString",
                "Int32",
                "Nat32",
                "Double",
                "Boolean",
                "DateTime",
                "DoubleLength",
                "DoubleArea",
                "DoubleVolume",
                "DoubleAngle"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value Type"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "field",
        "category_name",
        "property_name",
        "op"
      ],
      "title": "PropertyCriterion",
      "type": "object"
    },
    "SourceCriterion": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "source_model",
          "title": "Field",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        }
      },
      "required": [
        "field"
      ],
      "title": "SourceCriterion",
      "type": "object"
    }
  },
  "properties": {
    "filter": {
      "$ref": "#/$defs/Filter"
    },
    "mode": {
      "default": "replace",
      "enum": [
        "replace",
        "refine"
      ],
      "title": "Mode",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "filter"
  ],
  "title": "visibility_isolate_by_filterArguments",
  "type": "object"
}
```

## `visibility_isolate_by_set`

Isolate the union of existing explicit or dynamic search sets. Resolve names using exact folder paths or use GUIDs from navis_list_search_sets.

Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
Set run_async=True for larger models and retrieve the result with navis_job_status.

```json
{
  "$defs": {
    "SetGuid": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "minLength": 1,
          "title": "Guid",
          "type": "string"
        }
      },
      "required": [
        "guid"
      ],
      "title": "SetGuid",
      "type": "object"
    },
    "SetName": {
      "additionalProperties": false,
      "properties": {
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "folder_path": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 32,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Folder Path"
        }
      },
      "required": [
        "name"
      ],
      "title": "SetName",
      "type": "object"
    }
  },
  "properties": {
    "sets": {
      "items": {
        "anyOf": [
          {
            "$ref": "#/$defs/SetGuid"
          },
          {
            "$ref": "#/$defs/SetName"
          }
        ]
      },
      "maxItems": 64,
      "minItems": 1,
      "title": "Sets",
      "type": "array"
    },
    "mode": {
      "default": "replace",
      "enum": [
        "replace",
        "refine"
      ],
      "title": "Mode",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "sets"
  ],
  "title": "visibility_isolate_by_setArguments",
  "type": "object"
}
```

## `visibility_isolate_clash`

Isolate both sides of a clash or all clashes in a group. An exact display name such as Clash 124 must resolve uniquely in the specified test scope.

Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
Set run_async=True for larger models and retrieve the result with navis_job_status.

```json
{
  "$defs": {
    "ClashRef": {
      "additionalProperties": false,
      "properties": {
        "guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Guid"
        },
        "name": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Name"
        },
        "test_guid": {
          "anyOf": [
            {
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Test Guid"
        }
      },
      "title": "ClashRef",
      "type": "object"
    }
  },
  "properties": {
    "clash": {
      "$ref": "#/$defs/ClashRef"
    },
    "mode": {
      "default": "replace",
      "enum": [
        "replace",
        "refine"
      ],
      "title": "Mode",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "clash"
  ],
  "title": "visibility_isolate_clashArguments",
  "type": "object"
}
```

## `visibility_isolate_items`

Keep paths, a complete query result, or current selection visible across all loaded models. Replace can reveal previously hidden targets. Refine retains only visible target geometry.

Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
Set run_async=True for larger models and retrieve the result with navis_job_status.

```json
{
  "$defs": {
    "CurrentSelectionSelector": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelectionSelector",
      "type": "object"
    },
    "PathSelector": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "PathSelector",
      "type": "object"
    },
    "ResultSelector": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "result",
          "title": "Kind",
          "type": "string"
        },
        "result_ref": {
          "minLength": 1,
          "title": "Result Ref",
          "type": "string"
        }
      },
      "required": [
        "kind",
        "result_ref"
      ],
      "title": "ResultSelector",
      "type": "object"
    }
  },
  "properties": {
    "targets": {
      "discriminator": {
        "mapping": {
          "current_selection": "#/$defs/CurrentSelectionSelector",
          "paths": "#/$defs/PathSelector",
          "result": "#/$defs/ResultSelector"
        },
        "propertyName": "kind"
      },
      "oneOf": [
        {
          "$ref": "#/$defs/PathSelector"
        },
        {
          "$ref": "#/$defs/CurrentSelectionSelector"
        },
        {
          "$ref": "#/$defs/ResultSelector"
        }
      ],
      "title": "Targets"
    },
    "mode": {
      "default": "replace",
      "enum": [
        "replace",
        "refine"
      ],
      "title": "Mode",
      "type": "string"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    },
    "expected_model_revision": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Expected Model Revision"
    }
  },
  "required": [
    "targets"
  ],
  "title": "visibility_isolate_itemsArguments",
  "type": "object"
}
```

## `visibility_restore`

Restore a captured visibility state. Omit state_id to undo the most recent visibility change in this document and session.

Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
Set run_async=True for larger models and retrieve the result with navis_job_status.

```json
{
  "properties": {
    "state_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "State Id"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "visibility_restoreArguments",
  "type": "object"
}
```

## `visibility_save_viewpoint`

Save the current view with Hide/Required attributes. Reopen the new viewpoint to verify both attributes and restore the working view. The result is an in-document saved item.

Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
Set run_async=True for larger models and retrieve the result with navis_job_status.

```json
{
  "properties": {
    "name": {
      "minLength": 1,
      "title": "Name",
      "type": "string"
    },
    "folder_path": {
      "anyOf": [
        {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 32,
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Folder Path"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "name"
  ],
  "title": "visibility_save_viewpointArguments",
  "type": "object"
}
```

## `visibility_show_items`

Reveal target items and open hidden ancestors while preserving the effective visibility of unrelated branches.

Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
Set run_async=True for larger models and retrieve the result with navis_job_status.

```json
{
  "$defs": {
    "AllOf": {
      "additionalProperties": false,
      "properties": {
        "all_of": {
          "items": {
            "anyOf": [
              {
                "$ref": "#/$defs/SourceCriterion"
              },
              {
                "$ref": "#/$defs/PropertyCriterion"
              }
            ]
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "All Of",
          "type": "array"
        }
      },
      "required": [
        "all_of"
      ],
      "title": "AllOf",
      "type": "object"
    },
    "CurrentSelectionSelector": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "current_selection",
          "title": "Kind",
          "type": "string"
        }
      },
      "required": [
        "kind"
      ],
      "title": "CurrentSelectionSelector",
      "type": "object"
    },
    "Filter": {
      "additionalProperties": false,
      "properties": {
        "any_of": {
          "items": {
            "$ref": "#/$defs/AllOf"
          },
          "maxItems": 12,
          "minItems": 1,
          "title": "Any Of",
          "type": "array"
        }
      },
      "required": [
        "any_of"
      ],
      "title": "Filter",
      "type": "object"
    },
    "FilterSelector": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "filter",
          "title": "Kind",
          "type": "string"
        },
        "filter": {
          "$ref": "#/$defs/Filter"
        }
      },
      "required": [
        "kind",
        "filter"
      ],
      "title": "FilterSelector",
      "type": "object"
    },
    "PathSelector": {
      "additionalProperties": false,
      "properties": {
        "kind": {
          "const": "paths",
          "title": "Kind",
          "type": "string"
        },
        "path_ids": {
          "items": {
            "minLength": 1,
            "type": "string"
          },
          "maxItems": 10000,
          "minItems": 1,
          "title": "Path Ids",
          "type": "array"
        }
      },
      "required": [
        "kind",
        "path_ids"
      ],
      "title": "PathSelector",
      "type": "object"
    },
    "PropertyCriterion": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "enum": [
            "discipline",
            "category",
            "system",
            "level",
            "property"
          ],
          "title": "Field",
          "type": "string"
        },
        "category_name": {
          "minLength": 1,
          "title": "Category Name",
          "type": "string"
        },
        "property_name": {
          "minLength": 1,
          "title": "Property Name",
          "type": "string"
        },
        "name_mode": {
          "anyOf": [
            {
              "enum": [
                "auto",
                "internal",
                "display"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Defaults to an exact internal name match, then a unique display label match in the selected sources.",
          "title": "Name Mode"
        },
        "op": {
          "enum": [
            "equals",
            "contains",
            "exists"
          ],
          "title": "Op",
          "type": "string"
        },
        "value": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "boolean"
            },
            {
              "type": "integer"
            },
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value"
        },
        "value_type": {
          "anyOf": [
            {
              "enum": [
                "DisplayString",
                "IdentifierString",
                "Int32",
                "Nat32",
                "Double",
                "Boolean",
                "DateTime",
                "DoubleLength",
                "DoubleArea",
                "DoubleVolume",
                "DoubleAngle"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Value Type"
        },
        "scope": {
          "default": "item",
          "enum": [
            "item",
            "item_or_ancestor"
          ],
          "title": "Scope",
          "type": "string"
        }
      },
      "required": [
        "field",
        "category_name",
        "property_name",
        "op"
      ],
      "title": "PropertyCriterion",
      "type": "object"
    },
    "SourceCriterion": {
      "additionalProperties": false,
      "properties": {
        "field": {
          "const": "source_model",
          "title": "Field",
          "type": "string"
        },
        "model_indices": {
          "anyOf": [
            {
              "items": {
                "minimum": 0,
                "type": "integer"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Model Indices"
        },
        "source_names": {
          "anyOf": [
            {
              "items": {
                "minLength": 1,
                "type": "string"
              },
              "maxItems": 1024,
              "minItems": 1,
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Source Names"
        }
      },
      "required": [
        "field"
      ],
      "title": "SourceCriterion",
      "type": "object"
    }
  },
  "properties": {
    "targets": {
      "discriminator": {
        "mapping": {
          "current_selection": "#/$defs/CurrentSelectionSelector",
          "filter": "#/$defs/FilterSelector",
          "paths": "#/$defs/PathSelector"
        },
        "propertyName": "kind"
      },
      "oneOf": [
        {
          "$ref": "#/$defs/PathSelector"
        },
        {
          "$ref": "#/$defs/CurrentSelectionSelector"
        },
        {
          "$ref": "#/$defs/FilterSelector"
        }
      ],
      "title": "Targets"
    },
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "required": [
    "targets"
  ],
  "title": "visibility_show_itemsArguments",
  "type": "object"
}
```

## `visibility_unhide_all`

Clear all model hidden flags. Use visibility_restore to recover the prior flags.

Apply with dry_run=False and the plan_id and document_fingerprint returned by the preview.
Set run_async=True for larger models and retrieve the result with navis_job_status.

```json
{
  "properties": {
    "dry_run": {
      "default": true,
      "title": "Dry Run",
      "type": "boolean"
    },
    "expected_document_fingerprint": {
      "default": "",
      "title": "Expected Document Fingerprint",
      "type": "string"
    },
    "plan_id": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Plan Id"
    },
    "idempotency_key": {
      "anyOf": [
        {
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Idempotency Key"
    },
    "run_async": {
      "default": false,
      "title": "Run Async",
      "type": "boolean"
    }
  },
  "title": "visibility_unhide_allArguments",
  "type": "object"
}
```
