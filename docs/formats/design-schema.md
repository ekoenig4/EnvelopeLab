# Design schema

_This document is auto-generated from `DesignDocument.model_json_schema()`._

```json
{
  "$defs": {
    "CrestLoftSpec": {
      "additionalProperties": false,
      "description": "Lengthwise loft of a flat-chord gore (``envelopelab.geometry.gore.CrestLoft``).\n\nAttributes\n----------\nfraction : float\n    Crest offset over tape radius where the taper is 1, dimensionless (0.02 = 2 %).\ntaper : list of TaperPoint\n    Taper along the tape, interpolated linearly, held beyond the ends.",
      "properties": {
        "fraction": {
          "minimum": 0,
          "title": "Fraction",
          "type": "number"
        },
        "taper": {
          "items": {
            "$ref": "#/$defs/TaperPoint"
          },
          "minItems": 1,
          "title": "Taper",
          "type": "array"
        }
      },
      "required": [
        "fraction",
        "taper"
      ],
      "title": "CrestLoftSpec",
      "type": "object"
    },
    "DesignMeta": {
      "additionalProperties": false,
      "properties": {
        "content_hash": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Content Hash"
        },
        "created": {
          "format": "date-time",
          "title": "Created",
          "type": "string"
        },
        "modified": {
          "format": "date-time",
          "title": "Modified",
          "type": "string"
        },
        "name": {
          "title": "Name",
          "type": "string"
        },
        "parent_id": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Parent Id"
        },
        "version_id": {
          "title": "Version Id",
          "type": "string"
        }
      },
      "required": [
        "name",
        "version_id",
        "created",
        "modified"
      ],
      "title": "DesignMeta",
      "type": "object"
    },
    "Feature": {
      "additionalProperties": false,
      "properties": {
        "feed_holes": {
          "items": {
            "type": "string"
          },
          "title": "Feed Holes",
          "type": "array"
        },
        "host_panels": {
          "items": {
            "type": "string"
          },
          "title": "Host Panels",
          "type": "array"
        },
        "notes": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Notes"
        },
        "tapes": {
          "items": {
            "type": "string"
          },
          "title": "Tapes",
          "type": "array"
        },
        "type": {
          "enum": [
            "ram_air_pod",
            "tubular_appendage",
            "applique",
            "vent",
            "hole"
          ],
          "title": "Type",
          "type": "string"
        }
      },
      "required": [
        "type",
        "host_panels"
      ],
      "title": "Feature",
      "type": "object"
    },
    "FlyingWireSpec": {
      "additionalProperties": false,
      "description": "Flying wires from the mouth load tapes to the basket's burner frame.\n\nThe load tapes are gathered in equal groups; each group meets at a carabiner (crow's\nfoot) ``crows_foot_drop`` below the mouth, and one flying wire runs from each\ncarabiner to the nearest frame attachment point.\n\nAttributes\n----------\ncount : int\n    Flying wires, >= 3; the gore count must be a multiple.\nframe_points : int\n    Attachment points on the burner frame (4 for a square frame).\nframe_radius : float\n    Horizontal distance of the frame attachment points from the envelope axis, m.\nframe_drop : float\n    Height of the mouth above the frame attachment points, m.\nframe_azimuth_deg : float\n    Azimuth of the first frame point from seam N (degrees, boundary format).\ncrows_foot_drop : float\n    Height of the mouth above the carabiners, m (0: tapes end at the mouth).\nwire : LineSpec\n    Cable class.",
      "properties": {
        "count": {
          "minimum": 3,
          "title": "Count",
          "type": "integer"
        },
        "crows_foot_drop": {
          "minimum": 0.0,
          "title": "Crows Foot Drop",
          "type": "number"
        },
        "frame_azimuth_deg": {
          "default": 45.0,
          "title": "Frame Azimuth Deg",
          "type": "number"
        },
        "frame_drop": {
          "exclusiveMinimum": 0.0,
          "title": "Frame Drop",
          "type": "number"
        },
        "frame_points": {
          "default": 4,
          "minimum": 1,
          "title": "Frame Points",
          "type": "integer"
        },
        "frame_radius": {
          "minimum": 0.0,
          "title": "Frame Radius",
          "type": "number"
        },
        "wire": {
          "$ref": "#/$defs/LineSpec"
        }
      },
      "required": [
        "count",
        "frame_radius",
        "frame_drop",
        "crows_foot_drop",
        "wire"
      ],
      "title": "FlyingWireSpec",
      "type": "object"
    },
    "GoreSpec": {
      "additionalProperties": false,
      "description": "Standard-gore envelope: meridian, gores, panel rows and openings (m).\n\n``construction`` says how a gore is cut:\n\n* ``\"lobe\"`` (default): the flat gore follows the width model, with a circular lobe\n  between tapes set by ``loft`` (:class:`LoftPoint`), interpolated linearly between\n  stations and constant beyond the first and last; ``None`` is the small-bulge gore\n  (ratio 1 everywhere). Horizontal seams are straight.\n* ``\"flat_chord\"``: every row is a flat tape-to-tape trapezoid with straight sides of\n  the row's tape length; the gore is lofted lengthwise by bowed horizontal seams, given\n  per row (``PanelRow.bow_bottom``/``bow_top``) or from ``crest_loft``\n  (``docs/theory/gore-geometry.md``). Panel-row heights are tape lengths.\n\n``profile_interpolation`` is ``\"segments\"`` when ``profile_segments`` gives, for every\nspan between consecutive control points, a line, an arc or a smooth curve and whether\nthe joint at its start is smooth (:mod:`envelopelab.geometry.profile_segments`), or\n``\"anchors\"`` when ``profile_handles`` gives every control point its tangent handles\n(cubic B\u00e9zier spans, :mod:`envelopelab.curves`), or ``profile_interpolation`` is\n``\"spline\"`` (parametric cubic spline through the control\npoints) or ``\"linear\"`` (straight tape segments). ``panel_zones`` gives single panels\n(row and gores) their own material zone, e.g. an applique or a doubled panel.",
      "properties": {
        "construction": {
          "default": "lobe",
          "enum": [
            "lobe",
            "flat_chord"
          ],
          "title": "Construction",
          "type": "string"
        },
        "count": {
          "minimum": 3,
          "title": "Count",
          "type": "integer"
        },
        "crest_loft": {
          "anyOf": [
            {
              "$ref": "#/$defs/CrestLoftSpec"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "crown_ring": {
          "exclusiveMinimum": 0,
          "title": "Crown Ring",
          "type": "number"
        },
        "loft": {
          "anyOf": [
            {
              "items": {
                "$ref": "#/$defs/LoftPoint"
              },
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Loft"
        },
        "meridian_profile_control_points": {
          "items": {
            "$ref": "#/$defs/MeridianControlPoint"
          },
          "title": "Meridian Profile Control Points",
          "type": "array"
        },
        "mouth_diameter": {
          "exclusiveMinimum": 0,
          "title": "Mouth Diameter",
          "type": "number"
        },
        "panel_rows": {
          "items": {
            "$ref": "#/$defs/PanelRow"
          },
          "title": "Panel Rows",
          "type": "array"
        },
        "panel_zones": {
          "items": {
            "$ref": "#/$defs/PanelZone"
          },
          "title": "Panel Zones",
          "type": "array"
        },
        "parachute_hole_diameter": {
          "exclusiveMinimum": 0,
          "title": "Parachute Hole Diameter",
          "type": "number"
        },
        "profile_handles": {
          "anyOf": [
            {
              "items": {
                "$ref": "#/$defs/ProfileHandles"
              },
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Profile Handles"
        },
        "profile_interpolation": {
          "default": "spline",
          "enum": [
            "spline",
            "linear",
            "segments",
            "anchors"
          ],
          "title": "Profile Interpolation",
          "type": "string"
        },
        "profile_segments": {
          "anyOf": [
            {
              "items": {
                "$ref": "#/$defs/ProfileSegment"
              },
              "type": "array"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Profile Segments"
        },
        "seal_overlap": {
          "minimum": 0,
          "title": "Seal Overlap",
          "type": "number"
        }
      },
      "required": [
        "count",
        "meridian_profile_control_points",
        "panel_rows",
        "mouth_diameter",
        "crown_ring",
        "parachute_hole_diameter",
        "seal_overlap"
      ],
      "title": "GoreSpec",
      "type": "object"
    },
    "LineSpec": {
      "additionalProperties": false,
      "description": "A line or cable class (shroud, centralising, red line, flying wire, control line).\n\nAttributes\n----------\nline_class : str\n    Name of the line class (alias ``class``).\nstrength : TaggedValue\n    Minimum breaking strength, N.\nlinear_mass : TaggedValue\n    Mass per length, kg/m.",
      "properties": {
        "class": {
          "title": "Class",
          "type": "string"
        },
        "linear_mass": {
          "$ref": "#/$defs/TaggedValue"
        },
        "strength": {
          "$ref": "#/$defs/TaggedValue"
        }
      },
      "required": [
        "class",
        "strength",
        "linear_mass"
      ],
      "title": "LineSpec",
      "type": "object"
    },
    "LoftPoint": {
      "additionalProperties": false,
      "description": "One station of a gore loft (lobe bulge between load tapes).\n\nAttributes\n----------\nstation : float\n    Position along the load tape as a fraction of the tape length from the mouth\n    (0) to the top opening (1), dimensionless.\nratio : float\n    Lobe-radius ratio :math:`k = \\rho / r`: radius of the fabric lobe between two\n    adjacent tapes over the tape radius, dimensionless. 1 is the small-bulge gore\n    (lobe on the circle through the tapes); larger is flatter, smaller is fuller.",
      "properties": {
        "ratio": {
          "exclusiveMinimum": 0,
          "title": "Ratio",
          "type": "number"
        },
        "station": {
          "maximum": 1,
          "minimum": 0,
          "title": "Station",
          "type": "number"
        }
      },
      "required": [
        "station",
        "ratio"
      ],
      "title": "LoftPoint",
      "type": "object"
    },
    "MeridianControlPoint": {
      "additionalProperties": false,
      "properties": {
        "x": {
          "title": "X",
          "type": "number"
        },
        "y": {
          "title": "Y",
          "type": "number"
        }
      },
      "required": [
        "x",
        "y"
      ],
      "title": "MeridianControlPoint",
      "type": "object"
    },
    "OperatingConditions": {
      "additionalProperties": false,
      "properties": {
        "altitude": {
          "title": "Altitude",
          "type": "number"
        },
        "ambient_pressure": {
          "exclusiveMinimum": 0,
          "title": "Ambient Pressure",
          "type": "number"
        },
        "ambient_temperature": {
          "title": "Ambient Temperature",
          "type": "number"
        },
        "internal_temperature": {
          "title": "Internal Temperature",
          "type": "number"
        },
        "payload_mass": {
          "minimum": 0,
          "title": "Payload Mass",
          "type": "number"
        }
      },
      "required": [
        "ambient_temperature",
        "ambient_pressure",
        "altitude",
        "internal_temperature",
        "payload_mass"
      ],
      "title": "OperatingConditions",
      "type": "object"
    },
    "PanelRow": {
      "additionalProperties": false,
      "description": "One horizontal panel row of every gore.\n\nAttributes\n----------\nletter : str\n    Row letter (mouth first).\nfinished_height : float\n    Finished height along the tape, m.\nzone : str, optional\n    Material zone (key of ``zones``), e.g. ``mouth`` for a Nomex row; a pattern\n    annotation of the row overrides it; default the first zone.\nbow_bottom, bow_top : float, optional\n    Flat-chord gores only: measured outward bow of the bottom and top seam lines at\n    the centreline, m (a parabola through the corners). Given for every row or for\n    none; none means the crest loft (or straight seams) sets them.\nhalf_gore : bool\n    Cut each panel of the row as two halves, left and right of the gore centreline,\n    sewn together along a centre seam (half gores, e.g. so the pieces fit a narrower\n    print roll or fabric). The sewn panel is the same; default False (one piece).",
      "properties": {
        "bow_bottom": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Bow Bottom"
        },
        "bow_top": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Bow Top"
        },
        "finished_height": {
          "exclusiveMinimum": 0,
          "title": "Finished Height",
          "type": "number"
        },
        "half_gore": {
          "default": false,
          "title": "Half Gore",
          "type": "boolean"
        },
        "letter": {
          "maxLength": 8,
          "minLength": 1,
          "title": "Letter",
          "type": "string"
        },
        "zone": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Zone"
        }
      },
      "required": [
        "letter",
        "finished_height"
      ],
      "title": "PanelRow",
      "type": "object"
    },
    "PanelZone": {
      "additionalProperties": false,
      "description": "A material zone for single panels (one row, some gores): appliques, doublers.\n\nAttributes\n----------\nname : str\n    Name of the assignment (unique in the design).\nrow : str\n    Row letter.\ngores : list of int\n    Gore numbers, from 1.\nzone : str\n    Material zone (key of ``zones``) of those panels; it overrides the row's zone.",
      "properties": {
        "gores": {
          "items": {
            "type": "integer"
          },
          "minItems": 1,
          "title": "Gores",
          "type": "array"
        },
        "name": {
          "minLength": 1,
          "title": "Name",
          "type": "string"
        },
        "row": {
          "minLength": 1,
          "title": "Row",
          "type": "string"
        },
        "zone": {
          "minLength": 1,
          "title": "Zone",
          "type": "string"
        }
      },
      "required": [
        "name",
        "row",
        "gores",
        "zone"
      ],
      "title": "PanelZone",
      "type": "object"
    },
    "ParachuteSpec": {
      "additionalProperties": false,
      "description": "The parachute (deflation port) that closes the crown opening from inside.\n\nThe parachute's diameter follows from the envelope: it covers the parachute hole\n(``gores.parachute_hole_diameter``) and overlaps the envelope by ``gores.seal_overlap``\nmeasured along the fabric. One shroud line and one centralising line leave each\nradial seam of the parachute.\n\nAttributes\n----------\npanel_count : int\n    Radial parachute panels (and shroud lines), >= 3.\nbillow : float\n    Rise of the inflated cap over the hole, as a fraction of the hole diameter\n    (0 = flat), dimensionless.\nzone : str, optional\n    Material zone of the parachute fabric; default the design's first zone.\nshroud_attachment : float\n    Distance along the envelope load tape from the parachute edge down to where each\n    shroud line is attached, m.\ncentralizing_depth : float\n    Depth of the centralising-line confluence (red-line attachment) below the crown\n    opening, m.\nshroud_line, centralizing_line : LineSpec\n    Line classes.\ncrown_ring : RingSpec, optional\n    Ring sewn into the rim of the crown opening (its diameter is the opening's).\ncentre_ring : RingSpec, optional\n    Ring at the parachute apex where the radial tapes meet and the crown line is\n    attached; the parachute panels end at it.\ncentre_ring_diameter : float, optional\n    m; required with ``centre_ring``.\ncentre_panel_diameter : float, optional\n    Diameter of a flat circular centre panel, m: the radial panels end at this circle\n    on the parachute (trapezoids) and the centre panel closes it. Larger than the\n    centre ring, smaller than the parachute hole. None: the radial panels run to the\n    centre ring or the apex (triangular wedges).",
      "properties": {
        "billow": {
          "maximum": 0.5,
          "minimum": 0.0,
          "title": "Billow",
          "type": "number"
        },
        "centralizing_depth": {
          "exclusiveMinimum": 0.0,
          "title": "Centralizing Depth",
          "type": "number"
        },
        "centralizing_line": {
          "$ref": "#/$defs/LineSpec"
        },
        "centre_panel_diameter": {
          "anyOf": [
            {
              "exclusiveMinimum": 0.0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Centre Panel Diameter"
        },
        "centre_ring": {
          "anyOf": [
            {
              "$ref": "#/$defs/RingSpec"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "centre_ring_diameter": {
          "anyOf": [
            {
              "exclusiveMinimum": 0.0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Centre Ring Diameter"
        },
        "crown_ring": {
          "anyOf": [
            {
              "$ref": "#/$defs/RingSpec"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "panel_count": {
          "minimum": 3,
          "title": "Panel Count",
          "type": "integer"
        },
        "shroud_attachment": {
          "exclusiveMinimum": 0.0,
          "title": "Shroud Attachment",
          "type": "number"
        },
        "shroud_line": {
          "$ref": "#/$defs/LineSpec"
        },
        "zone": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Zone"
        }
      },
      "required": [
        "panel_count",
        "billow",
        "shroud_attachment",
        "centralizing_depth",
        "shroud_line",
        "centralizing_line"
      ],
      "title": "ParachuteSpec",
      "type": "object"
    },
    "ProfileHandles": {
      "additionalProperties": false,
      "description": "The tangent handles at one control point of an anchor profile\n(``profile_interpolation: anchors``; :mod:`envelopelab.curves`, ADR-0079).\n\nAttributes\n----------\nhandle_in, handle_out : (float, float)\n    The handles towards the previous and the next control point, relative to the\n    point, (radius, height) m; (0, 0) is no handle. The first point's ``handle_in``\n    and the last point's ``handle_out`` are not used.\nkind : {\"smooth\", \"symmetric\", \"corner\"}\n    How the two handles are tied: in line (the profile has no kink there), in line\n    and of equal length, or free (a corner).",
      "properties": {
        "handle_in": {
          "default": [
            0.0,
            0.0
          ],
          "maxItems": 2,
          "minItems": 2,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Handle In",
          "type": "array"
        },
        "handle_out": {
          "default": [
            0.0,
            0.0
          ],
          "maxItems": 2,
          "minItems": 2,
          "prefixItems": [
            {
              "type": "number"
            },
            {
              "type": "number"
            }
          ],
          "title": "Handle Out",
          "type": "array"
        },
        "kind": {
          "default": "smooth",
          "enum": [
            "smooth",
            "symmetric",
            "corner"
          ],
          "title": "Kind",
          "type": "string"
        }
      },
      "title": "ProfileHandles",
      "type": "object"
    },
    "ProfileSegment": {
      "additionalProperties": false,
      "description": "How one span between consecutive profile control points is drawn\n(``profile_interpolation: segments``; :mod:`envelopelab.geometry.profile_segments`).\n\nAttributes\n----------\nkind : {\"line\", \"arc\", \"curve\"}\n    Straight line, circular arc, or part of a smooth spline run.\nbulge : float\n    Arc: tan of a quarter of the included angle, positive counter-clockwise in\n    (r, z) (outward going up the profile), dimensionless; 0 is straight, 1 a half\n    circle. Ignored when the arc is made tangent to a neighbour.\nsmooth : bool\n    The joint at the span's start point is tangent-continuous (G1).",
      "properties": {
        "bulge": {
          "default": 0.0,
          "maximum": 5.0,
          "minimum": -5.0,
          "title": "Bulge",
          "type": "number"
        },
        "kind": {
          "default": "curve",
          "enum": [
            "line",
            "arc",
            "curve"
          ],
          "title": "Kind",
          "type": "string"
        },
        "smooth": {
          "default": true,
          "title": "Smooth",
          "type": "boolean"
        }
      },
      "title": "ProfileSegment",
      "type": "object"
    },
    "RedLineSpec": {
      "additionalProperties": false,
      "description": "The red line (deflation line) from the parachute confluence to the basket.\n\nAttributes\n----------\nname : str\n    Line name printed on the rigging sheet.\nguide_seam : int\n    Vertical load tape (seam number, 1..N) the line is led down; its guide ring sits at\n    the mouth on that tape.\nspare_length : float\n    Extra length below the basket attachment for handling and tie-off, m.\nline : LineSpec\n    Line class.",
      "properties": {
        "guide_seam": {
          "minimum": 1,
          "title": "Guide Seam",
          "type": "integer"
        },
        "line": {
          "$ref": "#/$defs/LineSpec"
        },
        "name": {
          "default": "red line",
          "title": "Name",
          "type": "string"
        },
        "spare_length": {
          "minimum": 0.0,
          "title": "Spare Length",
          "type": "number"
        }
      },
      "required": [
        "guide_seam",
        "spare_length",
        "line"
      ],
      "title": "RedLineSpec",
      "type": "object"
    },
    "RiggingSpec": {
      "additionalProperties": false,
      "description": "Rigging: crown line, red line, flying wires and the rigging load case.\n\nAttributes\n----------\ncrown_line : str\n    Crown line name.\nload_factor : TaggedValue\n    Limit flight load factor applied to rigging loads, dimensionless.\nrequired_safety_factor : TaggedValue\n    Minimum breaking-strength-to-limit-load ratio of lines, wires and load tapes,\n    dimensionless.\nred_line : RedLineSpec, optional\nflying_wires : FlyingWireSpec, optional",
      "properties": {
        "crown_line": {
          "title": "Crown Line",
          "type": "string"
        },
        "flying_wires": {
          "anyOf": [
            {
              "$ref": "#/$defs/FlyingWireSpec"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "load_factor": {
          "$ref": "#/$defs/TaggedValue"
        },
        "red_line": {
          "anyOf": [
            {
              "$ref": "#/$defs/RedLineSpec"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "required_safety_factor": {
          "$ref": "#/$defs/TaggedValue"
        }
      },
      "required": [
        "crown_line",
        "load_factor",
        "required_safety_factor"
      ],
      "title": "RiggingSpec",
      "type": "object"
    },
    "RingSpec": {
      "additionalProperties": false,
      "description": "A load ring (crown ring at the opening rim, centre ring of the parachute).\n\nAttributes\n----------\nring_class : str\n    Ring description (alias ``class``), e.g. \"aluminium rod ring 8 mm\".\nlinear_mass : TaggedValue\n    Mass per length of the ring, kg/m.\nstrength : TaggedValue\n    Allowable axial (hoop) force of the ring section, N.\nrequired_safety_factor : TaggedValue\n    Minimum strength-to-limit-load ratio, dimensionless.",
      "properties": {
        "class": {
          "title": "Class",
          "type": "string"
        },
        "linear_mass": {
          "$ref": "#/$defs/TaggedValue"
        },
        "required_safety_factor": {
          "$ref": "#/$defs/TaggedValue"
        },
        "strength": {
          "$ref": "#/$defs/TaggedValue"
        }
      },
      "required": [
        "class",
        "linear_mass",
        "strength",
        "required_safety_factor"
      ],
      "title": "RingSpec",
      "type": "object"
    },
    "ScaleVariant": {
      "additionalProperties": false,
      "properties": {
        "factor_k": {
          "exclusiveMinimum": 0,
          "title": "Factor K",
          "type": "number"
        },
        "fixed_size_overrides": {
          "additionalProperties": {
            "type": "number"
          },
          "title": "Fixed Size Overrides",
          "type": "object"
        },
        "model_fabric_override": {
          "additionalProperties": {
            "type": "string"
          },
          "title": "Model Fabric Override",
          "type": "object"
        }
      },
      "required": [
        "factor_k"
      ],
      "title": "ScaleVariant",
      "type": "object"
    },
    "ScoopSpec": {
      "additionalProperties": false,
      "description": "A scoop: fabric hanging below the mouth over consecutive gores.\n\nAttributes\n----------\nfirst_gore : int\n    First gore (1..N) the scoop hangs from.\ngore_count : int\n    Consecutive gores it spans (N: a full skirt).\nheight : float\n    Vertical depth below the mouth, m.\nflare_deg : float\n    Outward angle of the scoop from the vertical, degrees (boundary format).\nzone : str, optional\n    Material zone; default the mouth row's zone.",
      "properties": {
        "first_gore": {
          "minimum": 1,
          "title": "First Gore",
          "type": "integer"
        },
        "flare_deg": {
          "default": 10.0,
          "exclusiveMaximum": 60.0,
          "minimum": 0.0,
          "title": "Flare Deg",
          "type": "number"
        },
        "gore_count": {
          "minimum": 1,
          "title": "Gore Count",
          "type": "integer"
        },
        "height": {
          "exclusiveMinimum": 0.0,
          "title": "Height",
          "type": "number"
        },
        "zone": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Zone"
        }
      },
      "required": [
        "first_gore",
        "gore_count",
        "height"
      ],
      "title": "ScoopSpec",
      "type": "object"
    },
    "SeamCurve": {
      "additionalProperties": false,
      "properties": {
        "panel_a": {
          "title": "Panel A",
          "type": "string"
        },
        "panel_b": {
          "title": "Panel B",
          "type": "string"
        },
        "points": {
          "items": {
            "$ref": "#/$defs/MeridianControlPoint"
          },
          "title": "Points",
          "type": "array"
        }
      },
      "required": [
        "panel_a",
        "panel_b",
        "points"
      ],
      "title": "SeamCurve",
      "type": "object"
    },
    "SeamType": {
      "additionalProperties": false,
      "properties": {
        "allowance": {
          "minimum": 0,
          "title": "Allowance",
          "type": "number"
        },
        "efficiency": {
          "exclusiveMinimum": 0,
          "maximum": 1,
          "title": "Efficiency",
          "type": "number"
        },
        "name": {
          "title": "Name",
          "type": "string"
        },
        "rows_of_stitching": {
          "minimum": 1,
          "title": "Rows Of Stitching",
          "type": "integer"
        }
      },
      "required": [
        "name",
        "allowance",
        "rows_of_stitching",
        "efficiency"
      ],
      "title": "SeamType",
      "type": "object"
    },
    "SpecialSpec": {
      "additionalProperties": false,
      "properties": {
        "mesh_reference": {
          "title": "Mesh Reference",
          "type": "string"
        },
        "panel_list": {
          "items": {
            "type": "string"
          },
          "title": "Panel List",
          "type": "array"
        },
        "seam_curves": {
          "items": {
            "$ref": "#/$defs/SeamCurve"
          },
          "title": "Seam Curves",
          "type": "array"
        }
      },
      "required": [
        "mesh_reference",
        "seam_curves",
        "panel_list"
      ],
      "title": "SpecialSpec",
      "type": "object"
    },
    "TaggedValue": {
      "additionalProperties": false,
      "description": "A value with its provenance.\n\nAttributes\n----------\nvalue : float\n    Value in the SI unit stated by the field that holds it.\nsource : {\"datasheet\", \"measured\", \"assumed\"}\n    Provenance tag.\nnote : str\n    Reference or remark (datasheet name, regulation, \"generic value\").",
      "properties": {
        "note": {
          "default": "",
          "title": "Note",
          "type": "string"
        },
        "source": {
          "enum": [
            "datasheet",
            "measured",
            "assumed"
          ],
          "title": "Source",
          "type": "string"
        },
        "value": {
          "title": "Value",
          "type": "number"
        }
      },
      "required": [
        "value",
        "source"
      ],
      "title": "TaggedValue",
      "type": "object"
    },
    "TapeSet": {
      "additionalProperties": false,
      "description": "Tape classes of the envelope, and how long the vertical load tapes are cut.\n\n``vertical_length`` is how a vertical load tape's length is set when it is sewn:\n\n* ``\"fabric_edge\"`` (default): the tape is cut as long as the gore edge it is sewn to.\n  A flat gore's side edge is longer than the tape line wherever the gore narrows or\n  widens (``docs/theory/gore-geometry.md``), so such a tape is longer than the\n  design's meridian and the fabric carries much of the vertical load.\n* ``\"tape_line\"``: the tape is cut to the design's tape line (the meridian length of\n  each row) and the longer gore edge is eased onto it, so the tapes carry the vertical\n  load.",
      "properties": {
        "hole": {
          "$ref": "#/$defs/TapeSpec"
        },
        "horizontal": {
          "$ref": "#/$defs/TapeSpec"
        },
        "rim": {
          "$ref": "#/$defs/TapeSpec"
        },
        "vertical": {
          "$ref": "#/$defs/TapeSpec"
        },
        "vertical_length": {
          "default": "fabric_edge",
          "enum": [
            "fabric_edge",
            "tape_line"
          ],
          "title": "Vertical Length",
          "type": "string"
        }
      },
      "required": [
        "vertical",
        "horizontal",
        "rim",
        "hole"
      ],
      "title": "TapeSet",
      "type": "object"
    },
    "TapeSpec": {
      "additionalProperties": false,
      "properties": {
        "class": {
          "title": "Class",
          "type": "string"
        },
        "strength": {
          "exclusiveMinimum": 0,
          "title": "Strength",
          "type": "number"
        },
        "width": {
          "exclusiveMinimum": 0,
          "title": "Width",
          "type": "number"
        }
      },
      "required": [
        "class",
        "width",
        "strength"
      ],
      "title": "TapeSpec",
      "type": "object"
    },
    "TaperPoint": {
      "additionalProperties": false,
      "description": "One station of a crest-loft taper.\n\nAttributes\n----------\nstation : float\n    Fraction of the tape length from the mouth (0) to the top opening (1).\ntaper : float\n    Taper of the crest offset at the station, dimensionless (1: the full loft fraction).\nat_row : str, optional\n    The station is the bottom seam of this panel row, and follows it when rows are\n    resized; ``station`` then holds that seam's fraction (kept in step by every edit,\n    :func:`sync_taper_anchors`). None: a free station.",
      "properties": {
        "at_row": {
          "anyOf": [
            {
              "maxLength": 8,
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "At Row"
        },
        "station": {
          "maximum": 1,
          "minimum": 0,
          "title": "Station",
          "type": "number"
        },
        "taper": {
          "minimum": 0,
          "title": "Taper",
          "type": "number"
        }
      },
      "required": [
        "station",
        "taper"
      ],
      "title": "TaperPoint",
      "type": "object"
    },
    "TurningVentSpec": {
      "additionalProperties": false,
      "description": "A turning (rotation) vent: a vertical seam left open over some rows.\n\nAttributes\n----------\nname : str\n    Vent name.\nseam : int\n    Vertical seam number (1..N); seam k joins gore k and gore k+1.\nrows : list of str\n    Consecutive panel rows over which the seam is open.\ndirection : {\"clockwise\", \"counterclockwise\"}\n    Rotation the vent's jet gives the balloon, seen from above.\nopening_width : float\n    Gap width when the vent is pulled fully open, m.\ndischarge_coefficient : TaggedValue\n    Orifice discharge coefficient, dimensionless.\ncontrol_line : LineSpec\n    Line from the vent to the basket.\nsimulate_open : bool\n    Leave the seam open in the structural model (vent open); default closed.",
      "properties": {
        "control_line": {
          "$ref": "#/$defs/LineSpec"
        },
        "direction": {
          "enum": [
            "clockwise",
            "counterclockwise"
          ],
          "title": "Direction",
          "type": "string"
        },
        "discharge_coefficient": {
          "$ref": "#/$defs/TaggedValue"
        },
        "name": {
          "title": "Name",
          "type": "string"
        },
        "opening_width": {
          "exclusiveMinimum": 0.0,
          "title": "Opening Width",
          "type": "number"
        },
        "rows": {
          "items": {
            "type": "string"
          },
          "minItems": 1,
          "title": "Rows",
          "type": "array"
        },
        "seam": {
          "minimum": 1,
          "title": "Seam",
          "type": "integer"
        },
        "simulate_open": {
          "default": false,
          "title": "Simulate Open",
          "type": "boolean"
        }
      },
      "required": [
        "name",
        "seam",
        "rows",
        "direction",
        "opening_width",
        "discharge_coefficient",
        "control_line"
      ],
      "title": "TurningVentSpec",
      "type": "object"
    }
  },
  "additionalProperties": false,
  "properties": {
    "envelope_type": {
      "enum": [
        "gore",
        "special"
      ],
      "title": "Envelope Type",
      "type": "string"
    },
    "features": {
      "items": {
        "$ref": "#/$defs/Feature"
      },
      "title": "Features",
      "type": "array"
    },
    "gores": {
      "anyOf": [
        {
          "$ref": "#/$defs/GoreSpec"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "meta": {
      "$ref": "#/$defs/DesignMeta"
    },
    "operating": {
      "$ref": "#/$defs/OperatingConditions"
    },
    "parachute": {
      "anyOf": [
        {
          "$ref": "#/$defs/ParachuteSpec"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "rigging": {
      "$ref": "#/$defs/RiggingSpec"
    },
    "scale_variants": {
      "items": {
        "$ref": "#/$defs/ScaleVariant"
      },
      "title": "Scale Variants",
      "type": "array"
    },
    "schema_version": {
      "default": 10,
      "title": "Schema Version",
      "type": "integer"
    },
    "scoop": {
      "anyOf": [
        {
          "$ref": "#/$defs/ScoopSpec"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "seam_types": {
      "items": {
        "$ref": "#/$defs/SeamType"
      },
      "title": "Seam Types",
      "type": "array"
    },
    "special": {
      "anyOf": [
        {
          "$ref": "#/$defs/SpecialSpec"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "tapes": {
      "$ref": "#/$defs/TapeSet"
    },
    "turning_vents": {
      "items": {
        "$ref": "#/$defs/TurningVentSpec"
      },
      "title": "Turning Vents",
      "type": "array"
    },
    "zones": {
      "additionalProperties": {
        "type": "string"
      },
      "title": "Zones",
      "type": "object"
    }
  },
  "required": [
    "meta",
    "envelope_type",
    "zones",
    "tapes",
    "seam_types",
    "operating",
    "rigging"
  ],
  "title": "DesignDocument",
  "type": "object"
}
```
