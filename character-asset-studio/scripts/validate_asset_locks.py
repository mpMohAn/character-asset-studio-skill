#!/usr/bin/env python3
"""Check that a character, equipment, or fusion manifest is ready for production."""

import argparse
import json
import re
from pathlib import Path

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def required(data, paths):
    issues = []
    for path in paths:
        value = data
        for key in path.split("."):
            value = value.get(key) if isinstance(value, dict) else None
        if value is None or value == "" or value == []:
            issues.append(f"missing {path}")
    return issues


def palette_issues(data):
    colors = data.get("palette", [])
    if not colors:
        return ["missing palette"]
    return [f"palette[{index}] needs a role, hex color, tolerance, and source"
            for index, color in enumerate(colors)
            if not color.get("role") or not HEX.fullmatch(str(color.get("hex", "")))
            or not color.get("tolerance") or not color.get("sourceReference")]


def positive_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def normalized_point(value):
    return isinstance(value, (list, tuple)) and len(value) == 2 and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in value)


def validate(data, base_dir=None, final=False):
    kind = data.get("kind", "fusion" if data.get("mode") == "selected-fusion" else "")
    issues = required(data, ["assetId", "version", "source.reference", "source.sourceId"])
    if kind == "character":
        issues += required(data, ["identity.description", "identity.face.shape", "identity.expression",
            "identity.hair.shape", "identity.body.silhouette", "identity.clothing.top",
            "identity.clothing.bottom", "size.canvasPx.width", "size.canvasPx.height",
            "size.characterBoundsNormalized.width", "size.characterBoundsNormalized.height",
            "size.groundLineNormalized", "style.medium", "style.edges", "style.shading",
            "anchors.leftHand", "anchors.rightHand", "anchors.leftHip", "anchors.rightHip",
            "anchors.backUpper", "movement.dominantHand"])
        issues += palette_issues(data)
        size = data.get("size", {})
        for key in ("width", "height"):
            if not positive_number(size.get("canvasPx", {}).get(key)):
                issues.append(f"size.canvasPx.{key} must be positive")
            value = size.get("characterBoundsNormalized", {}).get(key)
            if not positive_number(value) or value > 1:
                issues.append(f"size.characterBoundsNormalized.{key} must be within (0, 1]")
        ground = size.get("groundLineNormalized")
        if not isinstance(ground, (int, float)) or not 0 <= ground <= 1:
            issues.append("size.groundLineNormalized must be within [0, 1]")
        for name in ("leftHand", "rightHand", "leftHip", "rightHip", "backUpper"):
            if not normalized_point(data.get("anchors", {}).get(name)):
                issues.append(f"anchors.{name} must be a normalized [x, y] point")
        if data.get("schemaVersion") in ("1.1", "1.2", "1.3"):
            body = data.get("identity", {}).get("body", {})
            for name in ("heightToHeadRatio", "shoulderToHipRatio"):
                if not positive_number(body.get(name)):
                    issues.append(f"identity.body.{name} needs a positive source-derived ratio")
            measurements = body.get("physicalMeasurements", {})
            measurement_names = ["height", "weight", "chestCircumference", "waistCircumference", "hipCircumference"]
            if data.get("schemaVersion") == "1.3":
                measurement_names += ["highChestCircumference", "underChestCircumference",
                                      "highHipCircumference", "shoulderWidth"]
            for name in measurement_names:
                measurement = measurements.get(name, {})
                status = measurement.get("status")
                if status not in ("measured", "user-provided", "estimated", "unknown"):
                    issues.append(f"physicalMeasurements.{name} has invalid status")
                elif status == "unknown":
                    if measurement.get("value") is not None or not measurement.get("sourceEvidence"):
                        issues.append(f"physicalMeasurements.{name} needs null value and uncertainty reason")
                elif not positive_number(measurement.get("value")) or not measurement.get("unit") \
                        or not measurement.get("sourceEvidence"):
                    issues.append(f"physicalMeasurements.{name} needs value, unit, and evidence")
            anatomy = body.get("anatomy", {})
            for name in ("neck", "shoulders", "chest", "torso", "abdomen", "waist", "hips", "arms", "legs"):
                part = anatomy.get(name, {})
                if part.get("visibility") not in ("visible", "occluded", "not-applicable") \
                        or not part.get("sourceEvidence"):
                    issues.append(f"anatomy.{name} needs visibility and source evidence")
                elif part["visibility"] == "visible" and not (part.get("description") or part.get("definition")):
                    issues.append(f"anatomy.{name} needs a visible-shape description")
            abs_part = anatomy.get("abdomen", {})
            if abs_part.get("visibility") == "visible" and abs_part.get("visibleMuscleSegments") in (None, "", "unknown"):
                issues.append("visible abdomen needs an observed muscle-segment description")
            strength = body.get("functionalStrength", {})
            if not strength.get("basis") or not strength.get("sourceEvidence"):
                issues.append("functionalStrength needs basis and evidence or an uncertainty reason")
            clothing = data.get("identity", {}).get("clothing", {})
            if not clothing.get("layerOrder") or not clothing.get("materialBehavior"):
                issues.append("clothing needs layer order and material behavior")
            for index, layer in enumerate(clothing.get("underlayers", [])):
                if layer.get("visibility") not in ("visible", "occluded", "unknown", "not-applicable") \
                        or not layer.get("sourceEvidence"):
                    issues.append(f"underlayers[{index}] needs visibility and evidence")
                elif layer["visibility"] == "visible" and (not layer.get("name") or not layer.get("description")):
                    issues.append(f"underlayers[{index}] needs name and description")
        if data.get("schemaVersion") in ("1.2", "1.3"):
            clothing = data.get("identity", {}).get("clothing", {})
            innerwear = clothing.get("innerwear", {})
            if innerwear.get("state") not in ("present", "none", "occluded", "unknown") or not innerwear.get("sourceEvidence"):
                issues.append("clothing.innerwear needs explicit state and source evidence")
            if innerwear.get("state") == "present" and not innerwear.get("items"):
                issues.append("clothing.innerwear present requires item details")
            garments = clothing.get("garments", [])
            if not garments:
                issues.append("clothing.garments needs at least one construction lock")
            for index, garment in enumerate(garments):
                prefix = f"clothing.garments[{index}]"
                for path in ("name", "sourceReference", "material", "opacity", "silhouette",
                             "length.hemLandmark", "length.sourceEvidence",
                             "closure.type", "closure.openingStartLandmark", "closure.openingEndLandmark",
                             "closure.sourceEvidence", "overlapAndCoverage.panelOverlap",
                             "overlapAndCoverage.sourceEvidence"):
                    if required(garment, [path]):
                        issues.append(f"{prefix}.{path} needs evidence/detail")
                closure = garment.get("closure", {})
                total = closure.get("totalCount")
                open_positions = closure.get("openPositions", [])
                fastened = closure.get("fastenedPositions", [])
                if not isinstance(open_positions, list) or not isinstance(fastened, list):
                    issues.append(f"{prefix}.closure positions must be lists")
                elif set(map(str, open_positions)) & set(map(str, fastened)):
                    issues.append(f"{prefix}.closure open/fastened positions overlap")
                if total is not None and (not isinstance(total, int) or isinstance(total, bool) or total < 0
                        or len(open_positions) + len(fastened) > total):
                    issues.append(f"{prefix}.closure totalCount conflicts with positions")
                if closure.get("type") == "buttons" and not fastened and not open_positions:
                    issues.append(f"{prefix}.closure button positions need explicit state")
                coverage = garment.get("overlapAndCoverage", {})
                if not coverage.get("bodyRegionsCovered") or not isinstance(coverage.get("bodyRegionsVisible"), list):
                    issues.append(f"{prefix} needs covered and visible body-region lists")
            review = clothing.get("coverageReview", {})
            if any(review.get(name) is not True for name in
                   ("innerwearPass", "closurePass", "hemPass", "visibleRegionsPass")):
                issues.append("clothing.coverageReview needs all four passes before design lock")
            if data.get("schemaVersion") == "1.3":
                for index, garment in enumerate(garments):
                    prefix = f"clothing.garments[{index}]"
                    for section, fields in {
                        "neckline": ("shape", "frontDepthLandmark", "backDepthLandmark", "edgePath", "sourceEvidence"),
                        "chestExposure": ("visibleRegion", "cleavageVisibility", "coverageAtCenterFront", "supportConstruction", "sourceEvidence"),
                        "backDesign": ("exposure", "openingUpperLandmark", "openingLowerLandmark", "strapAndAttachmentLayout", "sourceEvidence"),
                        "collar": ("type", "lapelOrNotch", "position", "sourceEvidence"),
                        "waistAndHip": ("waistbandLandmark", "frontRiseLandmark", "backRiseLandmark", "seatAndHipFit", "sideCoverage", "sourceEvidence"),
                        "movementCoverage": ("front", "back", "leftSide", "rightSide", "top", "bottom", "raisedArms", "seatedOrCrouched", "sourceEvidence"),
                    }.items():
                        for field in fields:
                            if not garment.get(section, {}).get(field):
                                issues.append(f"{prefix}.{section}.{field} needs evidence/detail or explicit unknown/not-applicable")
                    if garment.get("chestExposure", {}).get("cleavageVisibility") not in ("visible", "not-visible", "occluded", "unknown", "not-applicable"):
                        issues.append(f"{prefix}.chestExposure.cleavageVisibility has invalid state")
                    for section, fields in {"neckline": ("frontWidthInHeadUnits", "backWidthInHeadUnits"),
                                            "collar": ("standHeightInHeadUnits", "fallWidthInHeadUnits")}.items():
                        for field in fields:
                            value = garment.get(section, {}).get(field)
                            if value is not None and not positive_number(value):
                                issues.append(f"{prefix}.{section}.{field} must be positive or null")
                if any(review.get(name) is not True for name in
                       ("necklinePass", "chestExposurePass", "backPass", "collarPass", "waistHipPass", "movementPass")):
                    issues.append("clothing.coverageReview needs all six construction and movement passes before design lock")
    elif kind == "equipment":
        issues += required(data, ["description", "dimensions.masterPx.width",
            "dimensions.masterPx.height", "dimensions.silhouetteBoundsNormalized.width",
            "dimensions.silhouetteBoundsNormalized.height",
            "dimensions.relativeToCharacter.lengthInHeadUnits",
            "dimensions.relativeToCharacter.widthInHeadUnits", "dimensions.aspectRatio",
            "dimensions.allowedScaleRange", "geometry.silhouette", "style.medium",
            "style.edges", "style.shading", "behavior.function",
            "behavior.massClass", "behavior.balancePointNormalized", "behavior.requiredHands",
            "attachment.zOrder"])
        issues += palette_issues(data)
        dims = data.get("dimensions", {})
        for group, keys in (("masterPx", ("width", "height")),
                            ("silhouetteBoundsNormalized", ("width", "height")),
                            ("relativeToCharacter", ("lengthInHeadUnits", "widthInHeadUnits"))):
            for key in keys:
                value = dims.get(group, {}).get(key)
                if not positive_number(value) or (group == "silhouetteBoundsNormalized" and value > 1):
                    issues.append(f"dimensions.{group}.{key} is out of range")
        if not positive_number(dims.get("aspectRatio")):
            issues.append("dimensions.aspectRatio must be positive")
        scale = dims.get("allowedScaleRange")
        if not isinstance(scale, list) or len(scale) != 2 or not all(map(positive_number, scale)) or scale[0] > scale[1]:
            issues.append("dimensions.allowedScaleRange must be a positive [min, max]")
        if not normalized_point(data.get("behavior", {}).get("balancePointNormalized")):
            issues.append("behavior.balancePointNormalized must be a normalized [x, y] point")
        for point in data.get("behavior", {}).get("gripPointsNormalized", []):
            if not normalized_point(point):
                issues.append("behavior.gripPointsNormalized has an invalid point")
        if not data.get("behavior", {}).get("permittedActions"):
            issues.append("missing behavior.permittedActions")
        if not data.get("behavior", {}).get("gripPointsNormalized"):
            issues.append("missing behavior.gripPointsNormalized")
    elif kind == "fusion":
        issues = required(data, ["newMasterId", "traitMap.face.sourceId", "traitMap.body.sourceId",
            "traitMap.hair.sourceId", "traitMap.expression.sourceId", "traitMap.style.sourceId",
            "actionPlan.pose", "actionPlan.motionPhase", "actionPlan.gazeTarget",
            "actionPlan.centerOfMass", "actionPlan.supportFeet"])
        if data.get("schemaVersion") in ("1.3", "1.4"):
            for name in ("neck", "shoulders", "chest", "torso", "abdomen", "waist", "hips", "arms", "legs"):
                if not data.get("traitMap", {}).get("anatomy", {}).get(name, {}).get("sourceId"):
                    issues.append(f"traitMap.anatomy.{name} lacks a source")
            issues += required(data, ["actionPlan.shadow.contact", "actionPlan.shadow.castDirection",
                "actionPlan.shadow.softness", "actionPlan.shadow.lightSource"])
        if data.get("schemaVersion") == "1.4":
            issues += required(data, ["fidelityTargets.bodyProportions.sourceId",
                "fidelityTargets.bodyProportions.heightInHeads",
                "fidelityTargets.bodyProportions.shoulderToHipRatio",
                "fidelityTargets.palette.sourceId", "fidelityTargets.palette.baseSwatchesRef",
                "fidelityTargets.style.sourceId", "fidelityTargets.style.fingerprintRef"])
            proportions = data.get("fidelityTargets", {}).get("bodyProportions", {})
            for field in ("heightInHeads", "shoulderToHipRatio"):
                if not positive_number(proportions.get(field)):
                    issues.append(f"fidelityTargets.bodyProportions.{field} must be positive")
            shapes = data.get("fidelityTargets", {}).get("shape", {})
            if not shapes.get("garmentSourceRefs") or not shapes.get("equipmentSourceRefs"):
                issues.append("fidelityTargets.shape needs garment and equipment source refs")
            if shapes.get("noNewMotifs") is not True:
                issues.append("fidelityTargets.shape.noNewMotifs must be true")
            if final:
                review = data.get("review", {})
                if review.get("status") != "passed" or not review.get("reviewer") or not review.get("approvedVersion"):
                    issues.append("fusion final review lacks passed status, reviewer, or approved version")
                for field in ("proportions", "paletteAndSaturation", "sourceShapeAndCostume",
                              "styleAndDetailDensity", "equipmentAndPose", "unrequestedElements"):
                    check = review.get(field, {})
                    if check.get("pass") is not True or not check.get("notes"):
                        issues.append(f"fusion final review {field} needs pass and evidence notes")
        sources = data.get("sources", [])
        if not 2 <= len(sources) <= 3 or len({s.get("sourceId") for s in sources}) != len(sources):
            issues.append("fusion needs two or three distinct source IDs")
        for index, source in enumerate(sources):
            if not source.get("characterSpec", {}).get("designLock"):
                issues.append(f"sources[{index}] character spec is not design locked")
            spec = source.get("characterSpec", {})
            if not spec.get("ref") or not spec.get("assetId") or not spec.get("version"):
                issues.append(f"sources[{index}] lacks character spec ref/id/version")
            elif base_dir is not None:
                issues += verify_reference(base_dir, spec["ref"], "character",
                                           spec["assetId"], spec["version"], f"sources[{index}]")
        for index, item in enumerate(data.get("equipmentLedger", [])):
            if not item.get("specRef") or not item.get("version"):
                issues.append(f"equipmentLedger[{index}] lacks locked spec/version")
            if not item.get("assetId") or item.get("specDesignLock") is not True:
                issues.append(f"equipmentLedger[{index}] lacks approved spec/id")
            elif base_dir is not None and item.get("specRef") and item.get("version"):
                issues += verify_reference(base_dir, item["specRef"], "equipment",
                                           item["assetId"], item["version"], f"equipmentLedger[{index}]")
            if item.get("role") not in ("active", "stowed-waist", "stowed-back", "excluded-by-user"):
                issues.append(f"equipmentLedger[{index}] has invalid role")
            if item.get("role") != "excluded-by-user" and (not item.get("attachmentAnchor")
                    or not item.get("relativeScaleInHeadUnits") or not item.get("state")):
                issues.append(f"equipmentLedger[{index}] lacks scale/attachment/state")
        checks = data.get("lockChecks", {})
        for name in ("characterSpecsApproved", "equipmentSpecsApproved",
                     "sizeShapeColorStyleVerified", "gripAndCarryVerified"):
            if checks.get(name) is not True:
                issues.append(f"lockChecks.{name} is not true")
        if not data.get("actionPlan", {}).get("equipmentInteractions"):
            issues.append("missing actionPlan.equipmentInteractions")
        interaction_ids = [entry.get("assetId") for entry in data.get("actionPlan", {}).get("equipmentInteractions", [])]
        for item in data.get("equipmentLedger", []):
            if item.get("role") != "excluded-by-user" and interaction_ids.count(item.get("assetId")) != 1:
                issues.append(f"equipment {item.get('assetId')} needs exactly one action interaction")
                continue
            if item.get("role") == "excluded-by-user":
                continue
            interaction = next(entry for entry in data["actionPlan"]["equipmentInteractions"]
                               if entry.get("assetId") == item.get("assetId"))
            if interaction.get("state") != item.get("state"):
                issues.append(f"equipment {item.get('assetId')} state differs from action plan")
            fields = ("hand", "gripPoint", "bodyContact", "lineOfAction", "clearance") \
                if item.get("role") == "active" else ("attachmentAnchor", "bodyContact", "clearance")
            for field in fields:
                if interaction.get(field) is None or interaction.get(field) == "":
                    issues.append(f"equipment {item.get('assetId')} interaction lacks {field}")
        return issues
    else:
        return ["unknown manifest kind"]
    if data.get("status") not in ("design-locked", "production-test", "production-approved"):
        issues.append("asset status is not design locked")
    if not data.get("approval", {}).get("designLock"):
        issues.append("approval.designLock is not true")
    for name, state in data.get("locks", {}).items():
        if state != "locked":
            issues.append(f"locks.{name} is not locked")
    return issues


def verify_reference(base_dir, ref, kind, asset_id, version, label):
    path = (base_dir / ref).resolve()
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{label} cannot read spec {ref}: {exc}"]
    if spec.get("kind") != kind or spec.get("assetId") != asset_id or spec.get("version") != version:
        return [f"{label} spec identity/version does not match {ref}"]
    return [f"{label} spec {ref}: {issue}" for issue in validate(spec)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--final", action="store_true", help="require a passed source-fidelity review")
    args = parser.parse_args()
    data = json.loads(args.manifest.read_text(encoding="utf-8"))
    issues = validate(data, args.manifest.parent, final=args.final)
    print(json.dumps({"ready": not issues, "issues": issues}, indent=2))
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
