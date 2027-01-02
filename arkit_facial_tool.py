"""ARkit For Animators facial animation tool for Maya.

Capture keys live on Detail controls. Animator-friendly controls contribute
additive corrections. The clamped result lives on FINAL_ARKIT_52 and may be
connected to an existing ARKit blendShape.
"""
from __future__ import annotations

import csv
import bisect
import math
import json
import os
import re
import subprocess
from functools import partial

import maya.cmds as cmds
import maya.mel as mel

try:
    from PySide6 import QtCore, QtWidgets
    from shiboken6 import wrapInstance
except ImportError:
    from PySide2 import QtCore, QtWidgets
    from shiboken2 import wrapInstance

import maya.OpenMayaUI as omui
from maya.app.general.mayaMixin import MayaQWidgetDockableMixin


__version__ = "1.2.1"


ARKIT_52 = (
    "eyeBlinkLeft", "eyeLookDownLeft", "eyeLookInLeft", "eyeLookOutLeft",
    "eyeLookUpLeft", "eyeSquintLeft", "eyeWideLeft", "eyeBlinkRight",
    "eyeLookDownRight", "eyeLookInRight", "eyeLookOutRight", "eyeLookUpRight",
    "eyeSquintRight", "eyeWideRight", "jawForward", "jawLeft", "jawRight",
    "jawOpen", "mouthClose", "mouthFunnel", "mouthPucker", "mouthLeft",
    "mouthRight", "mouthSmileLeft", "mouthSmileRight", "mouthFrownLeft",
    "mouthFrownRight", "mouthDimpleLeft", "mouthDimpleRight", "mouthStretchLeft",
    "mouthStretchRight", "mouthRollLower", "mouthRollUpper", "mouthShrugLower",
    "mouthShrugUpper", "mouthPressLeft", "mouthPressRight", "mouthLowerDownLeft",
    "mouthLowerDownRight", "mouthUpperUpLeft", "mouthUpperUpRight",
    "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft",
    "browOuterUpRight", "cheekPuff", "cheekSquintLeft", "cheekSquintRight",
    "noseSneerLeft", "noseSneerRight", "tongueOut",
)

BASE_DATA_NODE = "ARKit_DATA_52"
BASE_FINAL_NODE = "FINAL_ARKIT_52"
BASE_ANIM_NODE = "ARKit_ANIMATOR_CORRECTION"
BASE_VROID_NODE = "FINAL_VROID_EXPRESSIONS"
BASE_RIG_GROUP = "ARKit_FacialControls_GRP"
BASE_PLACEMENT_GROUP = "ARKit_FacialControls_PLACEMENT_GRP"
ACTIVE_NAMESPACE = ""
DATA_NODE = BASE_DATA_NODE
FINAL_NODE = BASE_FINAL_NODE
ANIM_NODE = BASE_ANIM_NODE
VROID_NODE = BASE_VROID_NODE
RIG_GROUP = BASE_RIG_GROUP
PLACEMENT_GROUP = BASE_PLACEMENT_GROUP
NETWORK_GROUP = "ARKit_AdditiveNetwork_GRP"
HEAD_LINK_ATTR = "arkitHeadController"
HEAD_CONSTRAINT = "ARKit_FacialControls_HEAD_parentConstraint"
FFMPEG_OPTIONVAR = "ARkitForAnimators_ffmpegFolder"
EYE_RIG_ATTR = "eyeJointRigJson"

DEFAULT_EYE_RIG = {
    "leftJoint": "", "rightJoint": "", "mode": "BlendShape",
    "horizontalAxis": "Y", "verticalAxis": "X",
    "horizontalMax": 30.0, "verticalMax": 25.0,
    "invertHorizontal": False, "invertVertical": False,
    "neutralLeft": [0.0, 0.0, 0.0], "neutralRight": [0.0, 0.0, 0.0],
}

# Human controls. Every entry has X and Y; one-axis controls simply leave X unused.
# Values are intentionally conservative starter weights and are meant to be tuned.
CONTROL_LAYOUT = {
    # Front-facing animator convention: character R is screen-left, L is screen-right.
    "BrowOuter_R": (-4.0, 6.15), "BrowDown_R": (-2.0, 6.60),
    "BrowInner": (0.0, 6.15), "BrowDown_L": (2.0, 6.60), "BrowOuter_L": (4.0, 6.15),
    "EyeWide_R": (-4.05, 4.25), "EyeAim_R": (-2.70, 3.58),
    "EyeAim_L": (2.70, 3.58), "EyeWide_L": (4.05, 4.25),
    "Blink_R": (-4.05, 3.05), "Blink_L": (4.05, 3.05),
    "Squint_R": (-2.85, 2.10), "Squint_L": (2.85, 2.10),
    "Cheek_R": (-3.35, 0.40), "NoseSneer_R": (-1.30, 0.58),
    "NoseSneer_L": (1.30, 0.58), "Cheek_L": (3.35, 0.40),
    "CheekPuff": (2.20, -3.15),
    "MouthShift": (0.0, -1.68),
    "MouthCorner_R": (-2.00, -1.50), "UpperLip": (0.0, -0.85),
    "MouthCorner_L": (2.00, -1.50), "Pucker_Funnel": (-2.20, -3.15),
    "LowerLip": (0.0, -2.62), "Jaw": (0.0, -3.82),
}

CONTROL_SCALE = {
    "BrowOuter_R": (.72, .32), "BrowDown_R": (.72, .32), "BrowInner": (.62, .32),
    "BrowDown_L": (.72, .32), "BrowOuter_L": (.72, .32),
    "EyeWide_R": (.62, .45), "EyeAim_R": (.48, .48),
    "EyeAim_L": (.48, .48), "EyeWide_L": (.62, .45),
    "Blink_R": (.62, .30), "Blink_L": (.62, .30),
    "Squint_R": (.78, .42), "Squint_L": (.78, .42),
    "Cheek_R": (.76, .45), "Cheek_L": (.76, .45),
    "NoseSneer_R": (.62, .40), "NoseSneer_L": (.62, .40),
    "MouthCorner_R": (.78, .42), "MouthCorner_L": (.78, .42),
    "UpperLip": (.72, .28), "LowerLip": (.72, .28),
    "Pucker_Funnel": (.68, .50), "Jaw": (.72, .50),
}

# Animator channels remain normalized at -1..1, while each ZERO group scales
# the visible world-space travel so neighboring picker curves do not overlap.
CONTROL_TRAVEL = 1.0
CONTROL_WORLD_TRAVEL = 0.4

PICKER_UI_LAYOUT = {
    "BrowOuter_R": (0, 0, 2), "BrowDown_R": (0, 2, 2), "BrowInner": (0, 4, 2),
    "BrowDown_L": (0, 6, 2), "BrowOuter_L": (0, 8, 2),
    "EyeWide_R": (2, 0, 2), "EyeAim_R": (2, 2, 2),
    "EyeAim_L": (2, 6, 2), "EyeWide_L": (2, 8, 2),
    "Blink_R": (3, 0, 2), "Squint_R": (3, 2, 2),
    "Squint_L": (3, 6, 2), "Blink_L": (3, 8, 2),
    "Cheek_R": (4, 0, 2), "NoseSneer_R": (4, 2, 2),
    "NoseSneer_L": (4, 6, 2), "Cheek_L": (4, 8, 2),
    "MouthCorner_R": (6, 2, 2), "UpperLip": (5, 4, 2), "MouthCorner_L": (6, 6, 2),
    "Pucker_Funnel": (7, 2, 2), "LowerLip": (7, 4, 2), "Jaw": (8, 4, 2),
    "CheekPuff": (7, 6, 2), "MouthShift": (6, 4, 2),
}

# Translation channels that have no animation purpose on one-axis controls.
# Keep these locked and hidden so the Channel Box only exposes useful axes.
UNUSED_CONTROL_AXES = {
    "Pucker_Funnel": ("Y",),
    "MouthShift": ("Y",),
    "EyeWide_L": ("X",),
    "EyeWide_R": ("X",),
}


def _unused_control_axes(name, vroid=False):
    """Return mode-specific channels that should be locked and hidden."""
    axes = list(UNUSED_CONTROL_AXES.get(name, ()))
    if vroid and name in ("Squint_L", "Squint_R", "Jaw"):
        axes.append("X")
    return tuple(axes)

# (control, axis): [(positive channel, weight), (negative channel, negative-side weight)]
# Negative-side weights are stored positive; network signs/conditions are generated.
MAPPING = {
    ("BrowInner", "Y"): [("browInnerUp", 1.0, "pos")],
    ("BrowOuter_L", "Y"): [("browOuterUpLeft", 1.0, "pos")],
    ("BrowOuter_R", "Y"): [("browOuterUpRight", 1.0, "pos")],
    ("BrowDown_L", "Y"): [("browDownLeft", 1.0, "neg")],
    ("BrowDown_R", "Y"): [("browDownRight", 1.0, "neg")],
    # EyeAim follows the screen direction. Front-facing character R is screen-left.
    ("EyeAim_L", "X"): [("eyeLookOutLeft", 1.0, "pos"), ("eyeLookInLeft", 1.0, "neg")],
    ("EyeAim_L", "Y"): [("eyeLookUpLeft", 1.0, "pos"), ("eyeLookDownLeft", 1.0, "neg")],
    ("EyeAim_R", "X"): [("eyeLookInRight", 1.0, "pos"), ("eyeLookOutRight", 1.0, "neg")],
    ("EyeAim_R", "Y"): [("eyeLookUpRight", 1.0, "pos"), ("eyeLookDownRight", 1.0, "neg")],
    ("EyeWide_L", "Y"): [("eyeWideLeft", 1.0, "pos")],
    ("EyeWide_R", "Y"): [("eyeWideRight", 1.0, "pos")],
    ("Blink_L", "Y"): [("eyeBlinkLeft", 1.0, "neg")],
    ("Blink_R", "Y"): [("eyeBlinkRight", 1.0, "neg")],
    ("Squint_L", "X"): [("cheekSquintLeft", 1.0, "pos")],
    ("Squint_L", "Y"): [("eyeSquintLeft", 1.0, "pos")],
    ("Squint_R", "X"): [("cheekSquintRight", 1.0, "pos")],
    ("Squint_R", "Y"): [("eyeSquintRight", 1.0, "pos")],
    ("NoseSneer_L", "Y"): [("noseSneerLeft", 1.0, "pos")],
    ("NoseSneer_R", "Y"): [("noseSneerRight", 1.0, "pos")],
    ("Cheek_L", "Y"): [("cheekSquintLeft", .8, "pos")],
    ("Cheek_R", "Y"): [("cheekSquintRight", .8, "pos")],
    ("CheekPuff", "Y"): [("cheekPuff", 1.0, "pos")],
    # Front view: character left is screen right. Pull outward to stretch.
    ("MouthShift", "X"): [("mouthLeft", 1.0, "pos"), ("mouthRight", 1.0, "neg")],
    ("MouthCorner_L", "X"): [("mouthStretchLeft", 1.0, "pos")],
    ("MouthCorner_L", "Y"): [("mouthSmileLeft", 1.0, "pos"), ("mouthFrownLeft", 1.0, "neg")],
    ("MouthCorner_R", "X"): [("mouthStretchRight", 1.0, "neg")],
    ("MouthCorner_R", "Y"): [("mouthSmileRight", 1.0, "pos"), ("mouthFrownRight", 1.0, "neg")],
    ("UpperLip", "X"): [("mouthRollUpper", 1.0, "pos")],
    ("UpperLip", "Y"): [("mouthShrugUpper", 1.0, "pos"), ("mouthUpperUpLeft", .5, "pos"), ("mouthUpperUpRight", .5, "pos")],
    ("LowerLip", "X"): [("mouthRollLower", 1.0, "pos")],
    ("LowerLip", "Y"): [("mouthShrugLower", 1.0, "pos"), ("mouthLowerDownLeft", .5, "neg"), ("mouthLowerDownRight", .5, "neg")],
    ("Pucker_Funnel", "X"): [("mouthPucker", 1.0, "pos"), ("mouthFunnel", 1.0, "neg")],
    ("Jaw", "X"): [("jawLeft", 1.0, "pos"), ("jawRight", 1.0, "neg")],
    ("Jaw", "Y"): [("jawOpen", 1.0, "neg")],
}

# Retarget the controller-driven ARKit result to standard VRoid morphs.
# Multiple ARKit inputs are deliberately averaged where the VRoid target is
# not side-specific, preventing left/right values from doubling the output.
VROID_MAPPING = {
    "Fcl_EYE_Close_L": [("eyeBlinkLeft", 1.0)],
    "Fcl_EYE_Close_R": [("eyeBlinkRight", 1.0)],
    "Fcl_EYE_Spread": [("eyeWideLeft", 0.5), ("eyeWideRight", 0.5)],
    "Fcl_EYE_Joy_L": [("eyeSquintLeft", 1.0)],
    "Fcl_EYE_Joy_R": [("eyeSquintRight", 1.0)],
    "Fcl_BRW_Surprised": [("browInnerUp", 0.5),
                            ("browOuterUpLeft", 0.25), ("browOuterUpRight", 0.25)],
    "Fcl_BRW_Angry": [("browDownLeft", 0.5), ("browDownRight", 0.5)],
    "Fcl_MTH_Close": [("mouthClose", 1.0)],
    "Fcl_MTH_A": [("jawOpen", 1.0)],
    "Fcl_MTH_I": [("mouthStretchLeft", 0.5), ("mouthStretchRight", 0.5)],
    "Fcl_MTH_U": [("mouthPucker", 0.5)],
    "Fcl_MTH_Small": [("mouthPucker", 1.0)],
    "Fcl_MTH_O": [("mouthFunnel", 1.0)],
    "Fcl_MTH_Up": [("mouthUpperUpLeft", 0.5), ("mouthUpperUpRight", 0.5)],
    "Fcl_MTH_Down": [("mouthLowerDownLeft", 0.5), ("mouthLowerDownRight", 0.5)],
    "Fcl_MTH_Joy": [("mouthSmileLeft", 0.5), ("mouthSmileRight", 0.5)],
    "Fcl_MTH_Sorrow": [("mouthFrownLeft", 0.5), ("mouthFrownRight", 0.5)],
    "Fcl_MTH_Angry": [("mouthPressLeft", 0.5), ("mouthPressRight", 0.5)],
}

# Animator-authored full-face VRoid expressions. These are intentionally kept
# separate from captured ARKit values so they can be keyed as animation layers.
VROID_EMOTION_CHANNELS = (
    ("Joy", "Fcl_ALL_Joy"),
    ("Angry", "Fcl_ALL_Angry"),
    ("Sorrow", "Fcl_ALL_Sorrow"),
    ("Surprised", "Fcl_ALL_Surprised"),
    ("Fun", "Fcl_ALL_Fun"),
    ("MouthE", "Fcl_MTH_E"), ("MouthFun", "Fcl_MTH_Fun"),
    ("MouthSurprised", "Fcl_MTH_Surprised"), ("MouthLarge", "Fcl_MTH_Large"),
    ("EyeAngry", "Fcl_EYE_Angry"), ("EyeSorrow", "Fcl_EYE_Sorrow"),
    ("EyeSurprised", "Fcl_EYE_Surprised"), ("BrowJoy", "Fcl_BRW_Joy"),
    ("BrowSorrow", "Fcl_BRW_Sorrow"),
)


def _safe(name):
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


def _with_namespace(name, namespace=None):
    namespace = ACTIVE_NAMESPACE if namespace is None else namespace.strip(":")
    return (namespace + ":" + name) if namespace else name


def _set_active_namespace(namespace=""):
    global ACTIVE_NAMESPACE, DATA_NODE, FINAL_NODE, ANIM_NODE, VROID_NODE, RIG_GROUP, PLACEMENT_GROUP, HEAD_CONSTRAINT
    ACTIVE_NAMESPACE = (namespace or "").strip(":")
    DATA_NODE = _with_namespace(BASE_DATA_NODE)
    FINAL_NODE = _with_namespace(BASE_FINAL_NODE)
    ANIM_NODE = _with_namespace(BASE_ANIM_NODE)
    VROID_NODE = _with_namespace(BASE_VROID_NODE)
    RIG_GROUP = _with_namespace(BASE_RIG_GROUP)
    PLACEMENT_GROUP = _with_namespace(BASE_PLACEMENT_GROUP)
    HEAD_CONSTRAINT = _with_namespace("ARKit_FacialControls_HEAD_parentConstraint")
    return ACTIVE_NAMESPACE


def _control_node(control):
    return _with_namespace("ARKit_CTRL_" + control)


def available_character_namespaces():
    rigs = cmds.ls("*:" + BASE_RIG_GROUP, BASE_RIG_GROUP, long=False) or []
    result = []
    for rig in rigs:
        leaf = rig.rsplit("|", 1)[-1]
        namespace = leaf.rsplit(":" + BASE_RIG_GROUP, 1)[0] if ":" in leaf else ""
        if namespace not in result:
            result.append(namespace)
    return sorted(result, key=lambda item: (bool(item), item.lower()))


def _hide_from_history(node):
    """Keep Maya's Channel Box from traversing the full ARKit output graph."""
    plug = node + ".isHistoricallyInteresting"
    if cmds.objExists(plug):
        try:
            cmds.setAttr(plug, 0)
        except RuntimeError:
            pass
    return node


def _control_driver_plug(control, axis):
    """Return the animator-facing plug used by a mapping axis."""
    if axis == "X" and control == "UpperLip":
        return _control_node("UpperLip") + ".mouthRollUpper"
    if axis == "X" and control == "LowerLip":
        return _control_node("LowerLip") + ".mouthRollLower"
    return "%s.translate%s" % (_control_node(control), axis)


def _control_travel(control, axis):
    if axis == "X" and control in ("UpperLip", "LowerLip"):
        return 1.0  # Custom mouthRoll channel; it does not move in world space.
    return CONTROL_TRAVEL


def _normalized_control_source(control, axis, destination):
    """Upgrade legacy compact-channel rigs while preserving their output."""
    raw = _control_driver_plug(control, axis)
    travel = _control_travel(control, axis)
    if not raw.endswith(("translateX", "translateY")):
        return raw
    node = _with_namespace("ARKit_CTRL_NORM_%s_%s" % (_safe(control), axis))
    if travel == 1.0:
        # Older builds stored physical 0.35 values and multiplied them back to
        # one. Convert those keys/values to normalized channels before removing
        # the obsolete normalizer.
        if cmds.objExists(node):
            multiplier = float(cmds.getAttr(node + ".input2"))
            key_count = cmds.keyframe(raw, query=True, keyframeCount=True) or 0
            if key_count:
                cmds.scaleKey(raw, valueScale=multiplier)
            elif cmds.getAttr(raw, settable=True):
                cmds.setAttr(raw, cmds.getAttr(raw) * multiplier)
            cmds.delete(node)
        return raw
    direct_connection = cmds.isConnected(raw, destination)
    if not cmds.objExists(node):
        node = cmds.createNode(_double_linear_node_type("mult"), name=node)
    if direct_connection:
        cmds.disconnectAttr(raw, destination)
        key_count = cmds.keyframe(raw, query=True, keyframeCount=True) or 0
        if key_count:
            cmds.scaleKey(raw, valueScale=travel)
        elif cmds.getAttr(raw, settable=True):
            cmds.setAttr(raw, cmds.getAttr(raw) * travel)
    if not cmds.isConnected(raw, node + ".input1"):
        cmds.connectAttr(raw, node + ".input1", force=True)
    cmds.setAttr(node + ".input2", 1.0 / travel)
    _hide_from_history(node)
    return node + ".output"


def _ensure_network(name):
    if cmds.objExists(name):
        return _hide_from_history(name)
    created = cmds.createNode("network", name=name)
    if not cmds.objExists(created):
        raise RuntimeError("Could not create required ARKit node: " + name)
    return _hide_from_history(created)


def _maya_major_version():
    """Return Maya's release year without depending on API-version encoding."""
    match = re.search(r"(20[0-9]{2})", str(cmds.about(version=True)))
    return int(match.group(1)) if match else 2025


def _double_linear_node_type(operation):
    """Use canonical scalar math node names for Maya 2025 and Maya 2026+."""
    if operation not in ("mult", "add"):
        raise ValueError("Unsupported double-linear operation: " + operation)
    if _maya_major_version() >= 2026:
        return "multDL" if operation == "mult" else "addDL"
    return "multDoubleLinear" if operation == "mult" else "addDoubleLinear"


def _ensure_attr(node, attr, hidden=False, minimum=None, maximum=None):
    plug = "%s.%s" % (node, attr)
    if not cmds.objExists(plug):
        kwargs = {"longName": attr, "attributeType": "double", "keyable": not hidden}
        if minimum is not None: kwargs["minValue"] = minimum
        if maximum is not None: kwargs["maxValue"] = maximum
        cmds.addAttr(node, **kwargs)
        if hidden:
            cmds.setAttr(plug, channelBox=False, keyable=False)
    return plug


def create_data_nodes():
    data = _ensure_network(DATA_NODE)
    final = _ensure_network(FINAL_NODE)
    anim = _ensure_network(ANIM_NODE)
    for channel in ARKIT_52:
        _ensure_attr(data, channel, hidden=True, minimum=0.0, maximum=1.0)
        _ensure_attr(final, channel, hidden=True, minimum=0.0, maximum=1.0)
    for control in CONTROL_LAYOUT:
        for axis in "XY":
            _ensure_attr(anim, control + "_" + axis, minimum=-1.0, maximum=1.0)
    if not cmds.objExists(anim + ".mappingJson"):
        cmds.addAttr(anim, longName="mappingJson", dataType="string")
    if not cmds.objExists(anim + ".outputMode"):
        cmds.addAttr(anim, longName="outputMode", dataType="string")
        cmds.setAttr(anim + ".outputMode", "ARKit", type="string")
    cmds.setAttr(anim + ".mappingJson", json.dumps(_mapping_json(), sort_keys=True), type="string")
    return data, final, anim


def vroid_mode_enabled():
    plug = ANIM_NODE + ".outputMode"
    return bool(cmds.objExists(plug) and (cmds.getAttr(plug) or "").upper() == "VROID")


def _set_output_mode(vroid=False):
    create_data_nodes()
    cmds.setAttr(ANIM_NODE + ".outputMode", "VRoid" if vroid else "ARKit", type="string")
    return "VRoid" if vroid else "ARKit"


def _validate_data_nodes():
    """Ensure every dynamic plug needed by the mapping really exists."""
    create_data_nodes()
    for node in (DATA_NODE, FINAL_NODE, ANIM_NODE):
        if not cmds.objExists(node):
            _ensure_network(node)
    missing = []
    for channel in ARKIT_52:
        for node in (DATA_NODE, FINAL_NODE):
            if not cmds.attributeQuery(channel, node=node, exists=True):
                _ensure_attr(node, channel, hidden=True, minimum=0.0, maximum=1.0)
            if not cmds.attributeQuery(channel, node=node, exists=True):
                missing.append(node + "." + channel)
    for control in CONTROL_LAYOUT:
        for axis in "XY":
            attr = control + "_" + axis
            if not cmds.attributeQuery(attr, node=ANIM_NODE, exists=True):
                _ensure_attr(ANIM_NODE, attr, minimum=-1.0, maximum=1.0)
            if not cmds.attributeQuery(attr, node=ANIM_NODE, exists=True):
                missing.append(ANIM_NODE + "." + attr)
    if missing:
        raise RuntimeError("ARKit data-node attributes could not be created: " + ", ".join(missing[:5]))


def _mapping_json():
    return {"%s_%s" % key: [{"channel": c, "weight": w, "side": s} for c, w, s in values]
            for key, values in MAPPING.items()}


def _stored_head_controller():
    if cmds.objExists(RIG_GROUP + "." + HEAD_LINK_ATTR):
        return cmds.getAttr(RIG_GROUP + "." + HEAD_LINK_ATTR) or ""
    return ""


def _store_head_controller(head_controller):
    if not cmds.objExists(RIG_GROUP + "." + HEAD_LINK_ATTR):
        cmds.addAttr(RIG_GROUP, longName=HEAD_LINK_ATTR, dataType="string")
    cmds.setAttr(RIG_GROUP + "." + HEAD_LINK_ATTR, head_controller or "", type="string")


def _head_constraints():
    nodes = []
    for target in (PLACEMENT_GROUP, RIG_GROUP):
        if cmds.objExists(target):
            nodes.extend(
                cmds.listConnections(
                    target, source=True, destination=False, type="parentConstraint"
                ) or []
            )
    return list(dict.fromkeys(nodes))


def _ensure_placement_group():
    """Wrap the user-movable rig in a group that receives head following."""
    if not cmds.objExists(PLACEMENT_GROUP):
        rig_matrix = cmds.xform(RIG_GROUP, query=True, worldSpace=True, matrix=True)
        old_constraints = _head_constraints()
        if old_constraints:
            cmds.delete(old_constraints)
            cmds.xform(RIG_GROUP, worldSpace=True, matrix=rig_matrix)
        cmds.group(empty=True, name=PLACEMENT_GROUP)
        cmds.parent(RIG_GROUP, PLACEMENT_GROUP, absolute=True)
    elif (cmds.listRelatives(RIG_GROUP, parent=True) or [None])[0] != PLACEMENT_GROUP:
        cmds.parent(RIG_GROUP, PLACEMENT_GROUP, absolute=True)
    return PLACEMENT_GROUP


def position_rig_next_to_head(head_controller):
    """Place the facial picker to the head control's local-right side."""
    if not head_controller or not cmds.objExists(head_controller):
        raise RuntimeError("Select or enter a valid head controller first.")
    _ensure_placement_group()
    constraints = _head_constraints()
    if constraints:
        cmds.delete(constraints)
    pivot = cmds.xform(head_controller, query=True, worldSpace=True, rotatePivot=True)
    matrix = cmds.xform(head_controller, query=True, worldSpace=True, matrix=True)

    def normalized_axis(values, fallback):
        length = sum(value * value for value in values) ** 0.5
        return tuple(value / length for value in values) if length > 1e-8 else fallback

    right = normalized_axis(matrix[0:3], (1.0, 0.0, 0.0))
    up = normalized_axis(matrix[4:7], (0.0, 1.0, 0.0))
    local_x = [value[0] for value in CONTROL_LAYOUT.values()]
    local_y = [value[1] for value in CONTROL_LAYOUT.values()]
    picker_half_width = (max(local_x) - min(local_x)) * 0.5
    picker_mid_y = (min(local_y) + max(local_y)) * 0.5
    right_offset = picker_half_width + 4.0
    target = tuple(
        pivot[i] + right[i] * right_offset - up[i] * picker_mid_y
        for i in range(3)
    )
    cmds.xform(PLACEMENT_GROUP, worldSpace=True, translation=target)
    cmds.xform(RIG_GROUP, objectSpace=True, translation=(0, 0, 0))
    _store_head_controller(head_controller)
    return target


def set_head_follow(head_controller=None, enabled=True):
    """Toggle head following while preserving the rig's current world transform."""
    head_controller = head_controller or _stored_head_controller()
    if not head_controller or not cmds.objExists(head_controller):
        raise RuntimeError("Select or enter a valid head controller first.")
    switch = _with_namespace("ARKit_CTRL_FollowHead")
    if not cmds.objExists(switch + ".followHead") or not _head_constraints():
        switch = create_head_follow_switch(head_controller, enabled)
    cmds.setAttr(switch + ".followHead", 1 if enabled else 0)
    _store_head_controller(head_controller)
    return enabled


def create_head_follow_switch(head_controller, enabled=False):
    """Build an in-rig World/Head space switch that survives referencing."""
    if not head_controller or not cmds.objExists(head_controller):
        raise RuntimeError("Select or enter a valid head controller first.")
    _ensure_placement_group()
    switch = _with_namespace("ARKit_CTRL_FollowHead")
    zero = switch + "_ZERO"
    if not cmds.objExists(switch):
        points = [(-.65, .32, 0), (.65, .32, 0), (.65, -.32, 0),
                  (-.65, -.32, 0), (-.65, .32, 0)]
        switch = cmds.curve(name=switch, degree=1, point=points)
        zero = cmds.group(switch, name=zero)
        cmds.parent(zero, RIG_GROUP)
        for attr in ("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz", "v"):
            cmds.setAttr(switch + "." + attr, lock=True, keyable=False, channelBox=False)
        for shape in cmds.listRelatives(switch, shapes=True, fullPath=True) or []:
            cmds.setAttr(shape + ".overrideEnabled", 1)
            cmds.setAttr(shape + ".overrideColor", 6)
    # Keep the space switch centered below the Jaw, near the bottom of the
    # face guide, matching the visual hierarchy of the facial picker.
    cmds.setAttr(zero + ".translateX", 0.0)
    cmds.setAttr(zero + ".translateY", -6.05)
    cmds.setAttr(zero + ".translateZ", 0.0)
    if not cmds.objExists(switch + ".followHead"):
        cmds.addAttr(switch, longName="followHead", attributeType="enum",
                     enumName="World:Head", defaultValue=1 if enabled else 0,
                     keyable=True)
    current = cmds.getAttr(switch + ".followHead")
    world_ref = _with_namespace("ARKit_FacialControls_WORLD_REF")
    placement_matrix = cmds.xform(PLACEMENT_GROUP, query=True, worldSpace=True, matrix=True)
    constraints = _head_constraints()
    if constraints:
        cmds.delete(constraints)
        cmds.xform(PLACEMENT_GROUP, worldSpace=True, matrix=placement_matrix)
    if not cmds.objExists(world_ref):
        cmds.group(empty=True, name=world_ref)
        cmds.setAttr(world_ref + ".visibility", 0)
    cmds.xform(world_ref, worldSpace=True, matrix=placement_matrix)
    reverse = _with_namespace("ARKit_FollowHead_REVERSE")
    if cmds.objExists(reverse): cmds.delete(reverse)
    constraint = cmds.parentConstraint(world_ref, head_controller, PLACEMENT_GROUP,
                                       maintainOffset=True, name=HEAD_CONSTRAINT)[0]
    aliases = cmds.parentConstraint(constraint, query=True, weightAliasList=True) or []
    if len(aliases) >= 2:
        reverse = cmds.createNode("reverse", name=reverse)
        cmds.connectAttr(switch + ".followHead", reverse + ".inputX")
        cmds.connectAttr(reverse + ".outputX", constraint + "." + aliases[0])
        cmds.connectAttr(switch + ".followHead", constraint + "." + aliases[1])
    cmds.setAttr(switch + ".followHead", current)
    _store_head_controller(head_controller)
    return switch


def update_follow_switch_position():
    zero = _with_namespace("ARKit_CTRL_FollowHead_ZERO")
    if not cmds.objExists(zero):
        return False
    try:
        cmds.setAttr(zero + ".translateX", 0.0)
        cmds.setAttr(zero + ".translateY", -6.05)
        cmds.setAttr(zero + ".translateZ", 0.0)
        return True
    except RuntimeError:
        return False


VROID_UNUSED = {"Cheek_L", "Cheek_R", "CheekPuff", "MouthShift", "NoseSneer_L", "NoseSneer_R"}
VROID_INPUTS = {a for targets in VROID_MAPPING.values() for a, _ in targets} | {
    "mouthShrugUpper","mouthShrugLower","mouthRollUpper","mouthRollLower"}


def vroid_joints():
    result = {}
    for key, name in (("head", "J_Bip_C_Head"), ("leftJoint", "J_Adj_L_FaceEye"),
                      ("rightJoint", "J_Adj_R_FaceEye")):
        matches = cmds.ls(_with_namespace(name), type="joint") or []
        if len(matches) == 1:
            result[key] = matches[0]
    return result


def configure_vroid_eyes(settings):
    previous = eye_rig_settings()
    if settings["mode"] != "BlendShape":
        for side in ("Left", "Right"):
            key = side.lower()+"Joint"
            joint = settings[key]
            if not joint or not cmds.objExists(joint):
                raise RuntimeError("Select both eye joints or use BlendShape mode.")
            if previous.get(key) != joint or previous["mode"] == "BlendShape":
                settings["neutral"+side] = list(cmds.getAttr(joint+".rotate")[0])
    return save_eye_rig_settings(settings)


def _create_vroid_emotion_control():
    """Create a selectable text control exposing keyable VRoid emotions."""
    ctrl = _with_namespace("ARKit_CTRL_Emotion")
    zero = ctrl + "_ZERO"
    if not cmds.objExists(ctrl):
        ctrl = cmds.createNode("transform", name=ctrl)
        zero = cmds.group(ctrl, name=zero)
        cmds.parent(zero, RIG_GROUP)
        cmds.setAttr(ctrl + ".scaleX", 0.55)
        cmds.setAttr(ctrl + ".scaleY", 0.55)
        cmds.setAttr(ctrl + ".scaleZ", 0.55)
    # Rebuild missing text shapes on older/broken controls. Maya textCurves
    # creates a hierarchy per letter, so instance each shape directly under
    # the controller before deleting the temporary hierarchy.
    direct_shapes = cmds.listRelatives(ctrl, shapes=True, fullPath=True) or []
    if direct_shapes:
        cmds.delete(direct_shapes)
    temporary = cmds.textCurves(font="Arial", text="Emotion")[0]
    text_shapes = [node for node in
                   (cmds.listRelatives(temporary, allDescendents=True,
                                       fullPath=True) or [])
                   if cmds.nodeType(node) == "nurbsCurve"]
    for shape in text_shapes:
        degree = cmds.getAttr(shape + ".degree")
        form = cmds.getAttr(shape + ".form")
        flat_points = cmds.xform(shape + ".cv[*]", query=True,
                                 worldSpace=True, translation=True) or []
        points = [tuple(flat_points[index:index + 3])
                  for index in range(0, len(flat_points), 3)]
        if not points:
            continue
        duplicate = cmds.curve(degree=degree, point=points)
        if form and len(points) > degree:
            duplicate = cmds.closeCurve(duplicate, constructionHistory=False,
                                        replaceOriginal=True)[0]
        for duplicate_shape in cmds.listRelatives(duplicate, shapes=True,
                                                   fullPath=True) or []:
            cmds.parent(duplicate_shape, ctrl, shape=True, relative=True)
        if cmds.objExists(duplicate):
            cmds.delete(duplicate)
    cmds.delete(temporary)
    child_transforms = cmds.listRelatives(ctrl, children=True, type="transform",
                                          fullPath=True) or []
    if child_transforms:
        cmds.delete(child_transforms)
    for shape in cmds.listRelatives(ctrl, shapes=True, fullPath=True) or []:
        cmds.setAttr(shape + ".overrideEnabled", 1)
        cmds.setAttr(shape + ".overrideColor", 9)
    if not cmds.objExists(ctrl + ".emotionChannels"):
        cmds.addAttr(ctrl, longName="emotionChannels", attributeType="enum",
                     enumName="VRoid Emotions", keyable=False)
        cmds.setAttr(ctrl + ".emotionChannels", channelBox=True, lock=True)
    supported = {a for node, _ in find_vroid_blendshapes() for a in _vroid_alias_map(node)}
    for attr, _target in VROID_EMOTION_CHANNELS:
        if not cmds.objExists(ctrl + "." + attr):
            cmds.addAttr(ctrl, longName=attr, attributeType="double",
                         minValue=0.0, maxValue=1.0, defaultValue=0.0,
                         keyable=True)
        cmds.setAttr(ctrl+"."+attr, keyable=_target in supported)
    for attr in ("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz", "v"):
        cmds.setAttr(ctrl + "." + attr, lock=True, keyable=False, channelBox=False)
    cmds.setAttr(zero + ".translateX", 5.923)
    cmds.setAttr(zero + ".translateY", -5.217)
    cmds.setAttr(zero + ".translateZ", 0.0)
    cmds.setAttr(zero + ".rotateX", 0.0)
    cmds.setAttr(zero + ".rotateY", 0.0)
    cmds.setAttr(zero + ".rotateZ", 0.0)
    cmds.setAttr(zero + ".scaleX", 2.407)
    cmds.setAttr(zero + ".scaleY", 2.407)
    cmds.setAttr(zero + ".scaleZ", 2.407)
    return ctrl


DETAIL_GROUPS = {
    "Eye_R": [a for a in ARKIT_52 if a.startswith("eye") and a.endswith("Right")],
    "Eye_L": [a for a in ARKIT_52 if a.startswith("eye") and a.endswith("Left")],
    "Brow": [a for a in ARKIT_52 if a.startswith("brow")],
    "Cheek_Nose": [a for a in ARKIT_52 if a.startswith(("cheek", "nose"))],
    "Jaw_Tongue": [a for a in ARKIT_52 if a.startswith(("jaw", "tongue"))],
    "Mouth_R": [a for a in ARKIT_52 if a.startswith("mouth") and a.endswith("Right")],
    "Mouth_L": [a for a in ARKIT_52 if a.startswith("mouth") and a.endswith("Left")],
    "Lips": [a for a in ARKIT_52 if a.startswith("mouth") and not a.endswith(("Left", "Right"))],
}
DETAIL_POS = [( -6.4,3.6),(6.4,3.6),(-6.4,6),(6.4,6),(-6.4,-4),
              (-6.4,-1.5),(6.4,-1.5),(6.4,-4)]


def detail_plugs():
    return {a: _control_node("Detail_" + group) + "." + a
            for group, channels in DETAIL_GROUPS.items() for a in channels}


def ensure_details():
    for (group, channels), (x, y) in zip(DETAIL_GROUPS.items(), DETAIL_POS):
        ctrl = _control_node("Detail_" + group)
        if not cmds.objExists(ctrl):
            points = [(-.63,-.31),(.63,-.31),(.75,0),(.63,.31),(-.63,.31),(-.75,0),(-.63,-.31)]
            ctrl = cmds.curve(name=ctrl, degree=1, point=[(x+i,y+j,0) for i,j in points])
            cmds.parent(ctrl, RIG_GROUP, relative=True)
            cmds.setAttr(ctrl+".overrideEnabled", 1)
            cmds.setAttr(ctrl+".overrideColor", 18 if x>0 else 21)
            for attr in ("tx","ty","tz","rx","ry","rz","sx","sy","sz","v"):
                cmds.setAttr(ctrl+"."+attr, lock=True, keyable=False, channelBox=False)
        for a in channels:
            src, dst = ctrl+"."+a, DATA_NODE+"."+a
            if not cmds.objExists(src):
                cmds.addAttr(ctrl, longName=a, attributeType="double", minValue=0, maxValue=1, keyable=True)
            if not cmds.isConnected(src, dst):
                if cmds.connectionInfo(dst, isDestination=True) or cmds.getAttr(dst):
                    raise RuntimeError("Existing capture data on " + dst + ". Use a clean rig copy.")
                cmds.connectAttr(src, dst)


def validate_detail_rig():
    return [a for a, p in detail_plugs().items()
            if not cmds.objExists(p) or not cmds.isConnected(p, DATA_NODE+"."+a)
            or not cmds.objExists(_with_namespace("ARKit_SUM_"+a))
            or not cmds.isConnected(DATA_NODE+"."+a, _with_namespace("ARKit_SUM_"+a)+".input1D[0]")]


def create_animator_rig(head_controller=None, follow_head=False, vroid=None):
    create_data_nodes()
    if vroid is None:
        vroid = vroid_mode_enabled()
    else:
        _set_output_mode(vroid)
    if not cmds.objExists(RIG_GROUP):
        cmds.group(empty=True, name=RIG_GROUP)
    _ensure_placement_group()
    # Preserve existing keyed transforms when switching modes.
    for name in VROID_UNUSED:
        zero = _control_node(name)+"_ZERO"
        if cmds.objExists(zero):
            cmds.setAttr(zero+".visibility", not vroid)
    ensure_details()
    controls = []
    for name, (x, y) in CONTROL_LAYOUT.items():
        if vroid and name in VROID_UNUSED:
            continue
        ctrl = _control_node(name)
        zero = ctrl + "_ZERO"
        travel_x = _control_travel(name, "X")
        travel_y = _control_travel(name, "Y")
        if not cmds.objExists(ctrl):
            ctrl = cmds.circle(name=ctrl, normal=(0, 0, 1), radius=.28, sections=16)[0]
            zero = cmds.group(ctrl, name=zero)
            cmds.parent(zero, RIG_GROUP)
            cmds.setAttr(ctrl + ".overrideEnabled", 1)
            cmds.setAttr(ctrl + ".overrideColor", 17 if "_L" in name else (13 if "_R" in name else 14))
            for attr in ("tz", "rx", "ry", "rz", "sx", "sy", "sz", "v"):
                cmds.setAttr(ctrl + "." + attr, lock=True, keyable=False, channelBox=False)
            cmds.transformLimits(ctrl, tx=(-travel_x, travel_x), etx=(1, 1),
                                 ty=(-travel_y, travel_y), ety=(1, 1))
        # Re-apply compact travel limits when upgrading an existing rig.
        cmds.transformLimits(ctrl, tx=(-travel_x, travel_x), etx=(1, 1),
                             ty=(-travel_y, travel_y), ety=(1, 1))
        if name in ("Squint_L", "Squint_R", "Jaw") and not vroid:
            # Standard ARKit keeps the original X -> cheekSquint behavior.
            cmds.setAttr(ctrl + ".translateX", lock=False)
            cmds.setAttr(ctrl + ".translateX", keyable=True)
        if name.startswith(("Brow", "Cheek", "NoseSneer", "Blink")):
            cmds.transformLimits(ctrl, tx=(0, 0), etx=(1, 1))
            cmds.setAttr(ctrl + ".translateX", lock=True, keyable=False, channelBox=False)
        elif name in ("UpperLip", "LowerLip"):
            # Lip roll is an explicit 0..1 custom channel, not X movement.
            roll_attr = "mouthRollUpper" if name == "UpperLip" else "mouthRollLower"
            roll_plug = ctrl + "." + roll_attr
            if not cmds.objExists(roll_plug):
                cmds.addAttr(ctrl, longName=roll_attr, attributeType="double",
                             minValue=0.0, maxValue=1.0, defaultValue=0.0, keyable=True)
            cmds.setAttr(ctrl + ".translateX", lock=False)
            cmds.cutKey(ctrl + ".translateX", clear=True)
            cmds.setAttr(ctrl + ".translateX", 0)
            cmds.transformLimits(ctrl, tx=(0, 0), etx=(1, 1))
            cmds.setAttr(ctrl + ".translateX", lock=True, keyable=False, channelBox=False)
        elif name in ("MouthCorner_L", "MouthCorner_R"):
            limits = (0, travel_x) if name.endswith("_L") else (-travel_x, 0)
            cmds.transformLimits(ctrl, tx=limits, etx=(1, 1))
        # Other mapped axes keep the symmetric limits initialized above.
        if name.startswith("EyeAim"):
            cmds.setAttr(zero+".visibility", not vroid or eye_rig_settings()["mode"] != "BlendShape")
        for axis in _unused_control_axes(name, vroid):
            plug = ctrl + ".translate" + axis
            cmds.setAttr(plug, lock=False)
            if cmds.keyframe(plug, query=True, keyframeCount=True):
                raise RuntimeError("Existing axis animation: " + plug + ". Use a clean rig copy.")
            cmds.setAttr(plug, 0)
            limit_flag = "tx" if axis == "X" else "ty"
            enable_flag = "etx" if axis == "X" else "ety"
            cmds.transformLimits(ctrl, **{limit_flag: (0, 0), enable_flag: (1, 1)})
            cmds.setAttr(plug, lock=True, keyable=False, channelBox=False)
        # Re-layout is safe: animator keys remain on the child control.
        cmds.setAttr(zero + ".translateX", x)
        cmds.setAttr(zero + ".translateY", y)
        # Keep every control ZERO group on the same facial-picker plane.
        cmds.setAttr(zero + ".translateZ", 0.0)
        # Channel Box values stay normalized, but viewport travel is compact.
        cmds.setAttr(zero + ".scaleX", CONTROL_WORLD_TRAVEL)
        cmds.setAttr(zero + ".scaleY", CONTROL_WORLD_TRAVEL)
        _style_control_curve(ctrl, name)
        for axis in "XY":
            dst = ANIM_NODE + "." + name + "_" + axis
            if ((name.startswith(("Brow", "Cheek", "NoseSneer", "Blink")) and axis == "X")
                    or axis in _unused_control_axes(name, vroid)):
                old_source = cmds.connectionInfo(dst, sourceFromDestination=True)
                if old_source:
                    cmds.disconnectAttr(old_source, dst)
                cmds.setAttr(dst, 0.0)
                continue
            src = _normalized_control_source(name, axis, dst)
            old_translate_src = ctrl + ".translate" + axis
            if src != old_translate_src and cmds.isConnected(old_translate_src, dst):
                cmds.disconnectAttr(old_translate_src, dst)
            if not cmds.isConnected(src, dst):
                cmds.connectAttr(src, dst, force=True)
        controls.append(ctrl)
    emotion_zero = _with_namespace("ARKit_CTRL_Emotion_ZERO")
    if vroid:
        controls.append(_create_vroid_emotion_control())
    elif (cmds.objExists(emotion_zero)
          and not cmds.referenceQuery(emotion_zero, isNodeReferenced=True)):
        cmds.delete(emotion_zero)
    if head_controller:
        position_rig_next_to_head(head_controller)
        create_head_follow_switch(head_controller, follow_head)
    return controls


def _style_control_curve(ctrl, name):
    """Give each control a readable face-rig silhouette without replacing transforms."""
    shapes = cmds.listRelatives(ctrl, shapes=True, fullPath=True) or []
    for shape in shapes:
        try: cmds.delete(shape)
        except RuntimeError: pass
    import math
    # Static tracks live beside the keyed transform under the same ZERO.
    zero = cmds.listRelatives(ctrl, parent=True, fullPath=True)[0]
    track = zero + "|ARKit_Track_" + name
    if cmds.objExists(track):
        cmds.delete(track)
    x, y = [cmds.transformLimits(ctrl, query=True, **{flag: True})
            for flag in ("tx", "ty")]
    if x[0] == x[1]:
        path = [(0, y[0]), (0, y[1])]
        rx, ry = (.73, .26) if name.startswith("Brow") or name.endswith("Lip") else (.49, .29)
    elif y[0] == y[1]:
        path = [(x[0], 0), (x[1], 0)]
        rx, ry = .29, .49
    else:
        path = [(x[0], y[0]), (x[1], y[0]), (x[1], y[1]),
                (x[0], y[1]), (x[0], y[0])]
        rx = ry = .42
    if name.startswith("EyeAim"):
        # Enclose diagonal travel plus the pupil without changing XY limits.
        path = [(1.9 * math.cos(i * math.pi / 32), 1.9 * math.sin(i * math.pi / 32))
                for i in range(64)]
        path.append(path[0])
    rail = cmds.curve(name="ARKit_Track_" + name, degree=1,
                      point=[(a, b, -.08) for a, b in path])
    rail = cmds.parent(rail, zero, relative=True)[0]
    cmds.setAttr(rail + ".overrideEnabled", 1)
    cmds.setAttr(rail + ".overrideDisplayType", 2)
    cmds.setAttr(rail + ".overrideColor", 18)
    if name.startswith("EyeAim"):
        cmds.setAttr(rail + ".overrideRGBColors", 1)
        cmds.setAttr(rail + ".overrideColorRGB", .55, .86, 1.0)
        for shape in cmds.listRelatives(rail, shapes=True, fullPath=True):
            cmds.setAttr(shape + ".lineWidth", 1.6)
    points = [(rx * math.cos(i * math.pi / 12), ry * math.sin(i * math.pi / 12), 0)
              for i in range(24)]
    temp = cmds.curve(degree=1, point=points + points[:1])
    cmds.setAttr(ctrl + ".overrideEnabled", 0)
    for shape in cmds.listRelatives(temp, shapes=True, fullPath=True) or []:
        cmds.parent(shape, ctrl, shape=True, relative=True)
    cmds.delete(temp)
    color = 18 if "_L" in name else (21 if "_R" in name else 17)
    for shape in cmds.listRelatives(ctrl, shapes=True, fullPath=True) or []:
        cmds.setAttr(shape + ".overrideEnabled", 1)
        cmds.setAttr(shape + ".overrideColor", color)
        cmds.setAttr(shape + ".lineWidth", 2.5)
    if cmds.objExists(ctrl + ".selectionChildHighlighting"):
        cmds.setAttr(ctrl + ".selectionChildHighlighting", 0)


def enable_safe_viewport_evaluation():
    """Avoid VP2 click deadlocks after dense controller animation imports."""
    cmds.play(state=False)
    try:
        if "cache" in (cmds.evaluator(query=True, names=True) or []):
            cmds.evaluator(name="cache", enable=False)
    except Exception:
        pass
    try:
        cmds.evaluationManager(mode="off")
    except Exception:
        pass
    for control in CONTROL_LAYOUT:
        ctrl = _control_node(control)
        if cmds.objExists(ctrl + ".selectionChildHighlighting"):
            try: cmds.setAttr(ctrl + ".selectionChildHighlighting", 0)
            except RuntimeError: pass
    return {"evaluationMode": cmds.evaluationManager(query=True, mode=True)}


def create_face_guide(vroid=None):
    """Create a non-rendering, template face silhouette behind the controls."""
    create_animator_rig(vroid=vroid)
    guide = "ARKit_FaceGuide_GRP"
    if cmds.objExists(guide): cmds.delete(guide)
    guide = cmds.group(empty=True, name=guide, parent=RIG_GROUP)
    curves = []
    head = [(-4.7, 6.5, .15), (-5.2, 3.5, .15), (-4.7, .2, .15), (-3.6, -3.4, .15),
            (-2.0, -5.8, .15), (0, -6.7, .15), (2.0, -5.8, .15), (3.6, -3.4, .15),
            (4.7, .2, .15), (5.2, 3.5, .15), (4.7, 6.5, .15), (2.7, 8.4, .15),
            (0, 9.0, .15), (-2.7, 8.4, .15), (-4.7, 6.5, .15)]
    for _ in range(3):
        head = [tuple(a + t * (b - a) for a, b in zip(p, q))
                for p, q in zip(head, head[1:]) for t in (.25, .75)]
        head.append(head[0])
    curves.append(cmds.curve(name="ARKit_GUIDE_Head", degree=1, point=head))
    nose = [(0, 3.0, .15), (-.65, .5, .15), (0, .1, .15), (.65, .5, .15), (0, 3.0, .15)]
    mouth = [(-2.3, -1.5, .15), (-1.0, -1.0, .15), (0, -1.35, .15), (1.0, -1.0, .15),
             (2.3, -1.5, .15), (1.0, -2.0, .15), (0, -1.75, .15), (-1.0, -2.0, .15), (-2.3, -1.5, .15)]
    curves.extend([cmds.curve(name="ARKit_GUIDE_Nose", degree=1, point=nose),
                   cmds.curve(name="ARKit_GUIDE_Mouth", degree=1, point=mouth)])
    for curve in curves:
        cmds.parent(curve, guide, relative=True)
        for shape in cmds.listRelatives(curve, shapes=True) or []:
            cmds.setAttr(shape + ".overrideEnabled", 1); cmds.setAttr(shape + ".overrideColor", 3)
            cmds.setAttr(shape + ".overrideDisplayType", 2)
    return guide


def _delete_network_nodes():
    # Maya's cmds.ls multi-type filtering can ignore name patterns in some builds.
    # Filter explicitly so ARKit_DATA/FINAL/ANIMATOR nodes can never be removed.
    allowed_types = {"multiplyDivide", "condition", "plusMinusAverage", "clamp"}
    prefixes = ("ARKit_MAP_", "ARKit_SUM_", "ARKit_CLAMP_", "ARKit_VROID_")
    nodes = [node for node in (cmds.ls() or [])
             if node.rsplit(":", 1)[-1].startswith(prefixes)
             and cmds.nodeType(node) in allowed_types
             and ((":" not in node and not ACTIVE_NAMESPACE)
                  or node.rsplit(":", 1)[0] == ACTIVE_NAMESPACE)]
    # Isolate the disposable graph before Maya cascades orphan deletion
    # into capture/animator network nodes during a rebuild.
    disposable = set(nodes)
    for node in nodes:
        outputs = cmds.listConnections(node, source=False, destination=True,
                                       connections=True, plugs=True) or []
        for src, dst in zip(outputs[::2], outputs[1::2]):
            if dst.split(".", 1)[0] not in disposable:
                cmds.disconnectAttr(src, dst)
        pairs = cmds.listConnections(node, source=True, destination=False,
                                     connections=True, plugs=True) or []
        for dst, src in zip(pairs[::2], pairs[1::2]):
            if src.split(".", 1)[0] not in disposable:
                cmds.disconnectAttr(src, dst)
    if nodes: cmds.delete(nodes)


def vroid_pose(inputs, live=False):
    """Same bounded linear combinations for Maya DG and direct CSV baking."""
    def mix(tag, *terms):
        if not live:
            return min(1., max(0., sum(value * w for value, w in terms)))
        prefix = _with_namespace("ARKit_VROID_" + tag)
        total = cmds.createNode("plusMinusAverage", name=prefix+"_sum")
        for i, (plug, weight) in enumerate(terms):
            if weight != 1:
                mult = cmds.createNode("multiplyDivide", name=prefix+"_scale")
                cmds.connectAttr(plug, mult+".input1X")
                cmds.setAttr(mult+".input2X", weight)
                plug = mult+".outputX"
            cmds.connectAttr(plug, "%s.input1D[%d]" % (total, i))
        limit = cmds.createNode("clamp", name=prefix+"_limit")
        cmds.setAttr(limit+".maxR", 1)
        cmds.connectAttr(total+".output1D", limit+".inputR")
        return limit+".outputR"

    def avg(name):
        return mix(name, (inputs[name+"Left"], .5), (inputs[name+"Right"], .5))

    result = {a:mix(a, *((inputs[k], w) for k,w in terms))
              for a,terms in VROID_MAPPING.items()
              if a not in {"Fcl_MTH_A","Fcl_MTH_U","Fcl_MTH_O","Fcl_MTH_Up","Fcl_MTH_Down",
                           "Fcl_EYE_Joy_L","Fcl_EYE_Joy_R"}}
    upper, lower = avg("mouthUpperUp"), avg("mouthLowerDown")
    shrug_u, shrug_l = inputs["mouthShrugUpper"], inputs["mouthShrugLower"]
    # Lip gap in units of full jaw opening. Up/Down translate the whole mouth.
    gap = mix("Gap", (inputs["jawOpen"],1), (inputs["mouthClose"],-1),
              (inputs["mouthFunnel"],.61), (upper,.08), (lower,.19),
              (shrug_u,.24), (shrug_l,-.27), (inputs["mouthRollUpper"],.07),
              (inputs["mouthRollLower"],-.05), (inputs["mouthPucker"],.02))
    # Reserve room for opening caused by the smile and rounded vowels.
    remain = mix("Reserve", (gap,1), (result["Fcl_MTH_Joy"],-.33))
    def cap(tag, value, ceiling, factor):
        excess = mix(tag+"Excess", (value,1), (ceiling,-factor))
        return mix(tag, (value,1), (excess,-1))
    o = cap("O", inputs["mouthFunnel"], remain, .86)
    rest = mix("Rest", (remain,1), (o,-1.16))
    u = cap("U", inputs["mouthPucker"], rest, 1.75)
    result["Fcl_MTH_O"], result["Fcl_MTH_U"] = o, u
    result["Fcl_MTH_A"] = mix("A", (rest,1), (u,-.57))
    lift = [(upper,.14), (lower,-.13), (shrug_u,.48), (shrug_l,.36),
            (inputs["mouthClose"],-.22), (inputs["jawOpen"],-.19),
            (avg("mouthSmile"),.32), (o,.36)]
    result["Fcl_MTH_Up"] = mix("Lift", *lift)
    result["Fcl_MTH_Down"] = mix("Drop", *((p,-.55*w) for p,w in lift))
    for side in ("Left","Right"):
        # Joy closes much of the same lid as blink. Reserve closure for blink.
        blink = inputs["eyeBlink"+side]
        squint = mix("Squint"+side, (inputs["eyeSquint"+side],.32))
        overflow = mix("Overflow"+side, (squint,1), (blink,1))
        result["Fcl_EYE_Joy_"+side[0]] = mix("Joy"+side, (overflow,1), (blink,-1))
    return result


def build_vroid_mapping():
    """Convert FINAL_ARKIT_52 values into standard VRoid Fcl_ outputs."""
    output = _ensure_network(VROID_NODE)
    connected = {}
    pose = vroid_pose({a: FINAL_NODE+"."+a for a in ARKIT_52}, live=True)
    for target, source in pose.items():
        target_plug = _ensure_attr(output, target, hidden=True, minimum=0., maximum=1.)
        cmds.connectAttr(source, target_plug, force=True)
        connected[target] = source
    emotion_ctrl = _with_namespace("ARKit_CTRL_Emotion")
    if cmds.objExists(emotion_ctrl):
        for attr, target in VROID_EMOTION_CHANNELS:
            target_plug = _ensure_attr(output, target, hidden=True,
                                       minimum=0.0, maximum=1.0)
            cmds.connectAttr(emotion_ctrl + "." + attr, target_plug, force=True)
            connected[target] = [emotion_ctrl + "." + attr]
    _hide_from_history(output)
    return connected


# Fine corrections on primary controls for channels without a dedicated axis.
FINE_CORRECTIONS = {
    "Jaw": ["jawForward", "tongueOut"],
    "UpperLip": ["mouthClose", "mouthUpperUpLeft", "mouthUpperUpRight"],
    "LowerLip": ["mouthLowerDownLeft", "mouthLowerDownRight"],
    **{"MouthCorner_" + side: ["mouthStretch"+suffix, "mouthPress"+suffix,
                               "mouthDimple"+suffix]
       for side, suffix in (("L", "Left"), ("R", "Right"))},
}


def setup_corrections():
    offsets = {}
    for name, channels in FINE_CORRECTIONS.items():
        ctrl = _control_node(name)
        for a in channels:
            active = not vroid_mode_enabled() or a in VROID_INPUTS
            plug = _ensure_attr(ctrl, a+"Adjust", minimum=-1, maximum=1)
            cmds.setAttr(plug, keyable=active)
            if active:
                offsets[a] = plug
    for part in ("Upper", "Lower"):
        cmds.setAttr(_control_node(part+"Lip")+".mouthRoll"+part, keyable=True)
        cmds.addAttr(_control_node(part+"Lip")+".mouthRoll"+part, edit=True, minValue=-1)
    return offsets


def _signed_delta(source, control, axis, channel, weight, side, targets):
    """Reduce the active expression first. Only excess drives its opposite."""
    tag = control + "_" + axis + "_" + channel
    mult = cmds.createNode("multiplyDivide", name="ARKit_MAP_MULT_"+tag)
    cmds.connectAttr(source, mult+".input1X")
    cmds.setAttr(mult+".input2X", weight if side == "pos" else -weight)
    delta = mult+".outputX"
    opposite = [(a,w) for a,w,s in targets if s != side]
    if not opposite:
        return delta
    # For a grouped opposite (lower lips), wait until both sides release.
    threshold = None
    for a,w in opposite:
        plug = DATA_NODE+"."+a
        if w != weight:
            scale = cmds.createNode("multiplyDivide", name="ARKit_MAP_SCALE_"+tag)
            cmds.connectAttr(plug, scale+".input1X")
            cmds.setAttr(scale+".input2X", weight/w)
            plug = scale+".outputX"
        if threshold:
            peak = cmds.createNode("condition", name="ARKit_MAP_PEAK_"+tag)
            cmds.setAttr(peak+".operation", 2)
            for pin in ("firstTerm","colorIfTrueR"):
                cmds.connectAttr(plug, peak+"."+pin)
            for pin in ("secondTerm","colorIfFalseR"):
                cmds.connectAttr(threshold, peak+"."+pin)
            plug = peak+".outColorR"
        threshold = plug
    sub = cmds.createNode("plusMinusAverage", name="ARKit_MAP_SUB_"+tag)
    cmds.setAttr(sub+".operation", 2)
    cmds.connectAttr(delta, sub+".input1D[0]")
    cmds.connectAttr(threshold, sub+".input1D[1]")
    positive = cmds.createNode("clamp", name="ARKit_MAP_EXCESS_"+tag)
    cmds.setAttr(positive+".maxR", 1)
    cmds.connectAttr(sub+".output1D", positive+".inputR")
    switch = cmds.createNode("condition", name="ARKit_MAP_"+tag)
    cmds.setAttr(switch+".operation", 2)
    cmds.setAttr(switch+".secondTerm", 0)
    cmds.connectAttr(delta, switch+".firstTerm")
    cmds.connectAttr(positive+".outputR", switch+".colorIfTrueR")
    cmds.connectAttr(delta, switch+".colorIfFalseR")
    return switch+".outColorR"


def build_mapping(blendshape=None, ensure_rig=True, vroid=None):
    if vroid is None:
        vroid = vroid_mode_enabled()
    if ensure_rig:
        create_animator_rig(vroid=vroid)
    # Re-assert dynamic attributes here as well. Maya can expose a freshly
    # created network node before all of its dynamic attributes are visible to
    # the next operation in some commandPort/evaluation states.
    _validate_data_nodes()
    # Remove outputs from the previous mode before rebuilding/switching.
    disconnect_all_blendshapes()
    _set_output_mode(vroid)
    _delete_network_nodes()
    eye_mode = eye_rig_settings().get("mode", "BlendShape")
    contributions = {c: [] for c in ARKIT_52}
    for a, plug in setup_corrections().items():
        contributions[a].append(plug)
    for (control, axis), targets in MAPPING.items():
        _ensure_attr(ANIM_NODE, control + "_" + axis, minimum=-1.0, maximum=1.0)
        source = "%s.%s_%s" % (ANIM_NODE, control, axis)
        for channel, weight, side in targets:
            if eye_mode == "Joint" and control.startswith("EyeAim"):
                continue
            contributions[channel].append(
                _signed_delta(source, control, axis, channel, weight, side, targets))
    for channel in ARKIT_52:
        _ensure_attr(DATA_NODE, channel, hidden=True, minimum=0.0, maximum=1.0)
        _ensure_attr(FINAL_NODE, channel, hidden=True, minimum=0.0, maximum=1.0)
        summ = cmds.createNode("plusMinusAverage", name="ARKit_SUM_" + channel)
        cmds.setAttr(summ + ".operation", 1)
        cmds.connectAttr(DATA_NODE + "." + channel, summ + ".input1D[0]")
        for i, plug in enumerate(contributions[channel], 1):
            cmds.connectAttr(plug, "%s.input1D[%d]" % (summ, i))
        clamp = cmds.createNode("clamp", name="ARKit_CLAMP_" + channel)
        cmds.setAttr(clamp + ".minR", 0); cmds.setAttr(clamp + ".maxR", 1)
        if eye_mode != "Joint" or not channel.startswith("eyeLook"):
            cmds.connectAttr(summ + ".output1D", clamp + ".inputR")
        cmds.connectAttr(clamp + ".outputR", FINAL_NODE + "." + channel, force=True)
    vroid_mapping = build_vroid_mapping() if vroid else {}
    connections = connect_all_blendshapes()
    hide_arkit_history()
    diagnostics = mapping_diagnostics(blendshape)
    diagnostics["connectedBlendShapes"] = connections
    diagnostics["connectedNodes"] = len(connections)
    diagnostics["connectedChannels"] = sum(len(aliases) for aliases in connections.values())
    diagnostics["outputMode"] = "VRoid" if vroid else "ARKit"
    diagnostics["vroidMappedChannels"] = sorted(vroid_mapping)
    return diagnostics


def hide_arkit_history():
    """Hide generated DG helpers from Channel Box input/output traversal."""
    hidden = 0
    prefixes = ("ARKit_MAP_", "ARKit_SUM_", "ARKit_CLAMP_", "ARKit_EYE_", "ARKit_VROID_")
    for node in cmds.ls("ARKit_*") or []:
        if node in (DATA_NODE, ANIM_NODE) or node.startswith(prefixes):
            _hide_from_history(node); hidden += 1
    if cmds.objExists(FINAL_NODE):
        _hide_from_history(FINAL_NODE); hidden += 1
    if cmds.objExists(VROID_NODE):
        _hide_from_history(VROID_NODE); hidden += 1
    for node in cmds.ls(type="unitConversion") or []:
        history = cmds.listHistory(node, pruneDagObjects=True) or []
        if any(item.startswith("ARKit_EYE_") for item in history):
            _hide_from_history(node); hidden += 1
    for control in CONTROL_LAYOUT:
        ctrl = _control_node(control)
        if not cmds.objExists(ctrl):
            continue
        for shape in cmds.listRelatives(ctrl, shapes=True, fullPath=True) or []:
            _hide_from_history(shape); hidden += 1
        curves = cmds.listConnections(ctrl, source=True, destination=False,
                                      type="animCurve") or []
        for curve in curves:
            _hide_from_history(curve); hidden += 1
    return hidden


def _normalized(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def blendshape_aliases(node):
    aliases = cmds.aliasAttr(node, query=True) or []
    return {aliases[i]: aliases[i + 1] for i in range(0, len(aliases), 2)}


def find_arkit_blendshapes():
    found = []
    wanted = {_normalized(c) for c in ARKIT_52}
    for node in cmds.ls(type="blendShape") or []:
        leaf = node.rsplit("|", 1)[-1]
        node_namespace = leaf.rsplit(":", 1)[0] if ":" in leaf else ""
        if node_namespace != ACTIVE_NAMESPACE:
            continue
        aliases = blendshape_aliases(node)
        count = sum(1 for a in aliases if any(_normalized(a).endswith(w) for w in wanted))
        if count: found.append((node, count))
    return sorted(found, key=lambda x: x[1], reverse=True)


def find_vroid_blendshapes():
    found = []
    wanted = {_normalized(channel) for channel in VROID_MAPPING}
    wanted.update(_normalized(target) for _attr, target in VROID_EMOTION_CHANNELS)
    for node in cmds.ls(type="blendShape") or []:
        leaf = node.rsplit("|", 1)[-1]
        node_namespace = leaf.rsplit(":", 1)[0] if ":" in leaf else ""
        if node_namespace != ACTIVE_NAMESPACE:
            continue
        aliases = blendshape_aliases(node)
        count = sum(1 for alias in aliases
                    if any(_normalized(alias).endswith(channel) for channel in wanted))
        if count:
            found.append((node, count))
    return sorted(found, key=lambda item: item[1], reverse=True)


def _channel_alias_map(node):
    aliases = blendshape_aliases(node)
    result = {}
    for channel in ARKIT_52:
        matches = [a for a in aliases if _normalized(a).endswith(_normalized(channel))]
        if matches: result[channel] = matches[0]
    return result


def _vroid_alias_map(node):
    aliases = blendshape_aliases(node)
    result = {}
    channels = list(VROID_MAPPING)
    channels.extend(target for _attr, target in VROID_EMOTION_CHANNELS)
    for channel in channels:
        matches = [alias for alias in aliases
                   if _normalized(alias).endswith(_normalized(channel))]
        if matches:
            result[channel] = matches[0]
    return result


def connect_blendshape(node):
    if not node or not cmds.objExists(node) or cmds.nodeType(node) != "blendShape":
        raise RuntimeError("Choose a valid blendShape node.")
    aliases = _channel_alias_map(node)
    for channel, alias in aliases.items():
        cmds.connectAttr(FINAL_NODE + "." + channel, node + "." + alias, force=True)
    return aliases


def connect_all_blendshapes():
    """Connect every matching channel using the rig's stored output mode."""
    connected = {}
    vroid = vroid_mode_enabled()
    candidates = find_vroid_blendshapes() if vroid else find_arkit_blendshapes()
    for node, _count in candidates:
        if vroid:
            aliases = _vroid_alias_map(node)
            for channel, alias in aliases.items():
                cmds.connectAttr(VROID_NODE + "." + channel,
                                 node + "." + alias, force=True)
        else:
            aliases = connect_blendshape(node)
        if aliases:
            connected[node] = sorted(aliases)
    return connected


def disconnect_blendshape(node):
    if not node or not cmds.objExists(node): return
    for channel, alias in _channel_alias_map(node).items():
        dst = node + "." + alias
        src = cmds.connectionInfo(dst, sourceFromDestination=True)
        if src and src.startswith(FINAL_NODE + "."): cmds.disconnectAttr(src, dst)


def disconnect_all_blendshapes():
    disconnected = {}
    candidates = list({node: count for node, count in
                       (find_arkit_blendshapes() + find_vroid_blendshapes())}.items())
    for node, _count in candidates:
        aliases = dict(_channel_alias_map(node))
        aliases.update(_vroid_alias_map(node))
        count = 0
        for channel, alias in aliases.items():
            dst = node + "." + alias
            src = cmds.connectionInfo(dst, sourceFromDestination=True)
            if src and (src.startswith(FINAL_NODE + ".") or src.startswith(VROID_NODE + ".")):
                cmds.disconnectAttr(src, dst)
                count += 1
        if count:
            disconnected[node] = count
    return disconnected


def _header_channel(header):
    norm = _normalized(header)
    for channel in ARKIT_52:
        if norm.endswith(_normalized(channel)): return channel
    return None


def find_capture_csv(folder):
    """Choose the most likely Live Link Face raw CSV inside a capture folder."""
    if not os.path.isdir(folder):
        raise RuntimeError("Capture folder not found: " + folder)
    candidates = []
    for root, _directories, files in os.walk(folder):
        for filename in files:
            if not filename.lower().endswith(".csv"):
                continue
            path = os.path.join(root, filename)
            lower = filename.lower()
            try:
                with open(path, "r", encoding="utf-8-sig", newline="") as stream:
                    headers = next(csv.reader(stream), [])
            except (OSError, UnicodeError):
                continue
            channel_count = len({_header_channel(header) for header in headers
                                 if _header_channel(header)})
            score = channel_count * 10
            if lower.endswith("_raw.csv"): score += 1000
            elif "_raw" in lower: score += 500
            if "neutral" in lower: score -= 1000
            if lower == "frame_log.csv" or "frame_log" in lower: score -= 1500
            if "cal" in lower: score -= 300
            candidates.append((score, channel_count, os.path.getmtime(path), path))
    valid = [item for item in candidates if item[1] > 0]
    if not valid:
        raise RuntimeError("No CSV containing ARKit facial channels was found in the selected folder.")
    valid.sort(reverse=True)
    selected = valid[0]
    try:
        fps, fps_source = detect_capture_fps(folder, selected[3])
    except RuntimeError:
        fps, fps_source = None, "Manual input required"
    return {"path": selected[3], "recognizedChannels": selected[1],
            "candidateCount": len(valid), "sourceFps": fps,
            "sourceFpsDetectedFrom": fps_source}


def _fps_number(value):
    if isinstance(value, (int, float)):
        return float(value) if 1.0 <= float(value) <= 240.0 else None
    if isinstance(value, str):
        ratio = re.search(r"([0-9.]+)\s*/\s*([0-9.]+)", value)
        if ratio and float(ratio.group(2)):
            result = float(ratio.group(1)) / float(ratio.group(2))
            return result if 1.0 <= result <= 240.0 else None
        match = re.search(r"([0-9]+(?:\.[0-9]+)?)", value)
        if match:
            result = float(match.group(1))
            return result if 1.0 <= result <= 240.0 else None
    return None


def detect_capture_fps(folder, csv_path):
    """Detect capture FPS from iPhone metadata, CSV columns, or timestamps."""
    fps_keys = {"fps", "framerate", "frame_rate", "capturefps", "sourcefps",
                "videoframerate", "nominalframerate"}

    def walk_json(value, source):
        if isinstance(value, dict):
            for key, item in value.items():
                if _normalized(str(key)) in {_normalized(k) for k in fps_keys}:
                    number = _fps_number(item)
                    if number: return number, source + ":" + str(key)
                found = walk_json(item, source)
                if found: return found
        elif isinstance(value, list):
            for item in value:
                found = walk_json(item, source)
                if found: return found
        return None

    for root, _directories, files in os.walk(folder):
        for filename in sorted(files):
            if not filename.lower().endswith(".json"): continue
            path = os.path.join(root, filename)
            try:
                with open(path, "r", encoding="utf-8-sig") as stream:
                    found = walk_json(json.load(stream), filename)
                if found: return found
            except (OSError, UnicodeError, ValueError): pass
    movie = find_capture_movie(folder, csv_path)
    ffprobe = _ffmpeg_executable("ffprobe")
    if movie and ffprobe:
        try:
            output = subprocess.check_output(
                [ffprobe, "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=avg_frame_rate,r_frame_rate",
                 "-of", "json", movie], stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            streams = json.loads(output.decode("utf-8", "replace")).get("streams", [])
            if streams:
                for key in ("avg_frame_rate", "r_frame_rate"):
                    number = _fps_number(streams[0].get(key))
                    if number: return number, "MOV via ffprobe:" + key
        except (OSError, subprocess.CalledProcessError, ValueError): pass
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    fps, source = _detect_csv_fps(rows, 0.0)
    if fps > 0: return fps, source
    timestamp_headers = [h for h in rows[0] if _normalized(h) in
                         ("timestamp", "time", "timeseconds", "seconds")]
    if timestamp_headers:
        values = []
        for row in rows[:120]:
            try: values.append(float(row[timestamp_headers[0]]))
            except (TypeError, ValueError): pass
        deltas = sorted(b - a for a, b in zip(values, values[1:]) if b > a)
        if deltas:
            fps = 1.0 / deltas[len(deltas) // 2]
            if 1.0 <= fps <= 240.0: return fps, "CSV timestamp spacing"
    raise RuntimeError(
        "Capture FPS could not be detected from metadata or CSV. "
        "Check video_metadata.json/take.json for a frame-rate value."
    )


def ffmpeg_folder():
    return cmds.optionVar(query=FFMPEG_OPTIONVAR) if cmds.optionVar(exists=FFMPEG_OPTIONVAR) else ""


def _resolve_ffmpeg_folder(path):
    """Return the actual bin folder from common FFmpeg extraction layouts."""
    path = os.path.abspath(os.path.expandvars(os.path.expanduser((path or "").strip().strip('"'))))
    if os.path.isfile(path):
        path = os.path.dirname(path)
    candidates = [path, os.path.join(path, "bin")]
    if os.path.isdir(path):
        try:
            for child in sorted(os.listdir(path)):
                child_path = os.path.join(path, child)
                if os.path.isdir(child_path):
                    candidates.extend((child_path, os.path.join(child_path, "bin")))
        except OSError:
            pass
    for candidate in candidates:
        if os.path.isfile(os.path.join(candidate, "ffmpeg.exe")):
            return os.path.normpath(candidate)
    return ""


def set_ffmpeg_folder(folder):
    if not (folder or "").strip():
        cmds.optionVar(stringValue=(FFMPEG_OPTIONVAR, ""))
        return ""
    resolved = _resolve_ffmpeg_folder(folder)
    if not resolved:
        raise RuntimeError(
            "ffmpeg.exe was not found. Select the FFmpeg folder, its bin folder, "
            "or ffmpeg.exe itself."
        )
    cmds.optionVar(stringValue=(FFMPEG_OPTIONVAR, resolved))
    return resolved


def _ffmpeg_executable(name="ffmpeg"):
    folder = ffmpeg_folder()
    path = os.path.join(folder, name + ".exe") if folder else ""
    return path if path and os.path.isfile(path) else None


def find_capture_movie(folder, csv_path=None):
    movies = []
    csv_stem = os.path.splitext(os.path.basename(csv_path or ""))[0].lower().replace("_raw", "")
    for root, _directories, files in os.walk(folder):
        for filename in files:
            if os.path.splitext(filename)[1].lower() not in (".mov", ".mp4", ".m4v"):
                continue
            stem = os.path.splitext(filename)[0].lower()
            score = 100 if csv_stem and (stem in csv_stem or csv_stem in stem) else 0
            movies.append((score, os.path.getmtime(os.path.join(root, filename)),
                           os.path.join(root, filename)))
    return sorted(movies, reverse=True)[0][2] if movies else None


def import_capture_audio(folder, csv_path, start_frame=1.0):
    movie = find_capture_movie(folder, csv_path)
    if not movie:
        return {"audio": "No MOV file found"}
    wav = os.path.splitext(movie)[0] + ".wav"
    extracted = False
    if not os.path.isfile(wav):
        ffmpeg = _ffmpeg_executable("ffmpeg")
        if not ffmpeg:
            raise RuntimeError(
                "No matching WAV exists and FFmpeg is not configured. "
                "Choose the folder containing ffmpeg.exe."
            )
        process = subprocess.run(
            [ffmpeg, "-y", "-i", movie, "-vn", "-acodec", "pcm_s16le",
             "-ar", "48000", wav], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if process.returncode or not os.path.isfile(wav):
            message = process.stderr.decode("utf-8", "replace")[-800:]
            raise RuntimeError("FFmpeg WAV extraction failed:\n" + message)
        extracted = True
    normalized = os.path.normcase(os.path.abspath(wav))
    audio_node = None
    for node in cmds.ls(type="audio") or []:
        try:
            existing = cmds.getAttr(node + ".filename") or ""
            if os.path.normcase(os.path.abspath(existing)) == normalized:
                audio_node = node; break
        except (OSError, RuntimeError): pass
    if not audio_node:
        base = ((_safe(ACTIVE_NAMESPACE) + "_") if ACTIVE_NAMESPACE else "") + "ARkitForAnimators_Audio"
        audio_node = cmds.sound(file=wav, name=base, offset=float(start_frame))
    else:
        cmds.setAttr(audio_node + ".offset", float(start_frame))
    if not cmds.about(batch=True):
        slider = mel.eval("$tmp=$gPlayBackSlider")
        cmds.timeControl(slider, edit=True, sound=audio_node, displaySound=True)
    return {"movie": movie, "wav": wav, "audioNode": audio_node,
            "wavExtracted": extracted}


def eye_rig_settings():
    settings = dict(DEFAULT_EYE_RIG)
    if not cmds.objExists(ANIM_NODE):
        return settings
    plug = ANIM_NODE + "." + EYE_RIG_ATTR
    if cmds.objExists(plug):
        try:
            settings.update(json.loads(cmds.getAttr(plug) or "{}"))
        except (TypeError, ValueError):
            pass
    return settings


def save_eye_rig_settings(settings):
    _validate_data_nodes()
    plug = ANIM_NODE + "." + EYE_RIG_ATTR
    if not cmds.objExists(plug):
        cmds.addAttr(ANIM_NODE, longName=EYE_RIG_ATTR, dataType="string")
    merged = dict(DEFAULT_EYE_RIG); merged.update(settings)
    cmds.setAttr(plug, json.dumps(merged, sort_keys=True), type="string")
    return merged


def capture_eye_neutral(settings=None):
    previous = eye_rig_settings()
    settings = save_eye_rig_settings(settings or previous)
    # Remove the live driver before sampling. Otherwise a non-zero EyeAim
    # position is accidentally baked into neutral and can cancel an invert.
    _delete_eye_driver_nodes()
    for side, key in (("Left", "leftJoint"), ("Right", "rightJoint")):
        joint = settings.get(key, "")
        if not joint or not cmds.objExists(joint):
            raise RuntimeError("Register the %s eye joint first." % side.lower())
        previous_joint = previous.get(key, "")
        previous_neutral = previous.get("neutral" + side)
        if joint == previous_joint and previous_neutral:
            # Restore the known undriven pose before capturing again.
            for index, axis in enumerate("XYZ"):
                plug = joint + ".rotate" + axis
                if cmds.getAttr(plug, settable=True):
                    cmds.setAttr(plug, float(previous_neutral[index]))
        settings["neutral" + side] = list(cmds.getAttr(joint + ".rotate")[0])
    settings = save_eye_rig_settings(settings)
    build_eye_joint_mapping(settings)
    return settings


def build_eye_joint_mapping(settings=None):
    """Connect EyeAim controls to registered eye joints using Maya DG nodes."""
    settings = settings or eye_rig_settings()
    _delete_eye_driver_nodes()
    if settings.get("mode", "BlendShape") not in ("Joint", "Both"):
        return {"connectedEyeJoints": []}
    h_axis = settings.get("horizontalAxis", "Y").upper()
    v_axis = settings.get("verticalAxis", "X").upper()
    if h_axis == v_axis:
        raise RuntimeError("Eye horizontal and vertical rotation axes must be different.")
    connected = []
    for side, joint_key, neutral_key in (
            ("L", "leftJoint", "neutralLeft"), ("R", "rightJoint", "neutralRight")):
        joint = settings.get(joint_key, "")
        if not joint or not cmds.objExists(joint):
            raise RuntimeError("Joint eye output requires valid left and right eye joints.")
        neutral = settings.get(neutral_key, [0.0, 0.0, 0.0])
        for label, control_axis, rotate_axis, maximum, invert in (
                ("H", "X", h_axis, float(settings.get("horizontalMax", 30.0)), settings.get("invertHorizontal", False)),
                ("V", "Y", v_axis, float(settings.get("verticalMax", 25.0)), settings.get("invertVertical", False))):
            destination = joint + ".rotate" + rotate_axis
            incoming = cmds.connectionInfo(destination, sourceFromDestination=True)
            if incoming:
                source_node = incoming.split(".", 1)[0]
                history = cmds.listHistory(source_node, pruneDagObjects=True) or []
                is_our_driver = source_node.startswith("ARKit_EYE_") or any(
                    node.startswith("ARKit_EYE_") for node in history)
                if is_our_driver:
                    cmds.disconnectAttr(incoming, destination)
                elif cmds.nodeType(source_node).startswith("animCurve"):
                    raise RuntimeError("Eye joint already has animation: " + destination)
                else:
                    raise RuntimeError("Eye joint channel already has a rig connection: " + destination)
            if cmds.getAttr(destination, lock=True):
                raise RuntimeError("Eye joint channel is locked: " + destination)
            mult = cmds.createNode(_double_linear_node_type("mult"), name="ARKit_EYE_%s_%s_MULT" % (side, label))
            add = cmds.createNode(_double_linear_node_type("add"), name="ARKit_EYE_%s_%s_NEUTRAL" % (side, label))
            diff = cmds.createNode("plusMinusAverage", name="ARKit_EYE_%s_%s_DIFF" % (side,label))
            cmds.setAttr(diff+".operation", 2)
            for a, _, direction in MAPPING[("EyeAim_"+side, control_axis)]:
                cmds.connectAttr(detail_plugs()[a], diff+".input1D[%d]" % (direction=="neg"))
            total = cmds.createNode(_double_linear_node_type("add"), name="ARKit_EYE_%s_%s_TOTAL" % (side,label))
            cmds.connectAttr(diff+".output1D",total+".input1")
            cmds.connectAttr(_control_node("EyeAim_"+side)+".translate"+control_axis, total+".input2")
            cmds.connectAttr(total+".output",mult+".input1")
            travel = _control_travel("EyeAim_" + side, control_axis)
            cmds.setAttr(mult + ".input2",
                         (maximum / travel) * (-1.0 if invert else 1.0))
            cmds.connectAttr(mult + ".output", add + ".input1")
            cmds.setAttr(add + ".input2", float(neutral["XYZ".index(rotate_axis)]))
            cmds.connectAttr(add + ".output", destination, force=True)
        connected.append(joint)
    return {"connectedEyeJoints": connected}


def _eye_source_is_ours(source_plug, visited=None):
    """Trace through conversion helpers to identify an ARkitForAnimators eye driver."""
    if not source_plug:
        return False
    node = source_plug.split(".", 1)[0]
    leaf = node.rsplit(":", 1)[-1]
    if leaf.startswith("ARKit_EYE_"):
        return True
    visited = visited or set()
    if node in visited or not cmds.objExists(node):
        return False
    visited.add(node)
    upstream = cmds.listConnections(node, source=True, destination=False, plugs=True) or []
    return any(_eye_source_is_ours(plug, visited) for plug in upstream)


def _delete_eye_driver_nodes(settings=None):
    """Remove every old eye-axis driver and restore unused axes to neutral."""
    settings = settings or eye_rig_settings()
    disconnected = []
    for side, joint_key, neutral_key in (
            ("Left", "leftJoint", "neutralLeft"),
            ("Right", "rightJoint", "neutralRight")):
        joint = settings.get(joint_key, "")
        if not joint or not cmds.objExists(joint):
            continue
        neutral = settings.get(neutral_key, [0.0, 0.0, 0.0])
        for index, axis in enumerate("XYZ"):
            destination = joint + ".rotate" + axis
            incoming = cmds.connectionInfo(destination, sourceFromDestination=True)
            if incoming and _eye_source_is_ours(incoming):
                cmds.disconnectAttr(incoming, destination)
                disconnected.append(destination)
            if destination in disconnected and cmds.getAttr(destination, settable=True):
                cmds.setAttr(destination, float(neutral[index]))

    drivers = []
    for node_type in (_double_linear_node_type("mult"), _double_linear_node_type("add"), "plusMinusAverage"):
        for node in cmds.ls("ARKit_EYE_*") or []:
            if cmds.nodeType(node) != node_type:
                continue
            leaf = node.rsplit(":", 1)[-1]
            if leaf.startswith("ARKit_EYE_"):
                drivers.append(node)
    helpers = []
    for node in drivers:
        helpers.extend(cmds.listConnections(node, source=False, destination=True,
                                            type="unitConversion") or [])
    doomed = list(dict.fromkeys(drivers + helpers))
    if doomed:
        cmds.delete(doomed)
    return {"disconnectedAxes": disconnected, "deletedNodes": doomed}


def repair_arkit_scene():
    """Restore required nodes and remove orphan helpers from failed rebuilds."""
    _validate_data_nodes()
    orphan_helpers = []
    for node in cmds.ls(type="unitConversion") or []:
        sources = cmds.listConnections(node, source=True, destination=False) or []
        destinations = cmds.listConnections(node, source=False, destination=True) or []
        if not sources and any(dst.startswith(("ARKit_", "FINAL_")) for dst in destinations):
            orphan_helpers.append(node)
    if orphan_helpers:
        cmds.delete(orphan_helpers)
    create_animator_rig()
    result = build_mapping(ensure_rig=False)
    result["removedOrphanHelpers"] = len(orphan_helpers)
    return result


def _bake_eye_joints(samples, settings):
    mode = settings.get("mode", "BlendShape")
    if mode not in ("Joint", "Both"):
        return {"eyeJointKeys": 0, "eyeJoints": []}
    h_axis = settings.get("horizontalAxis", "Y").upper()
    v_axis = settings.get("verticalAxis", "X").upper()
    if h_axis == v_axis:
        raise RuntimeError("Eye horizontal and vertical rotation axes must be different.")
    axes = ((h_axis, float(settings.get("horizontalMax", 30.0)), "invertHorizontal"),
            (v_axis, float(settings.get("verticalMax", 25.0)), "invertVertical"))
    keyed_plugs = []
    for side, joint_key, neutral_key in (
            ("Left", "leftJoint", "neutralLeft"), ("Right", "rightJoint", "neutralRight")):
        joint = settings.get(joint_key, "")
        if not joint or not cmds.objExists(joint):
            raise RuntimeError("Joint eye output requires a valid %s eye joint." % side.lower())
        neutral = settings.get(neutral_key, [0.0, 0.0, 0.0])
        for axis, _maximum, _invert in axes:
            plug = joint + ".rotate" + axis
            if cmds.getAttr(plug, lock=True) or not cmds.getAttr(plug, settable=True):
                raise RuntimeError("Eye joint channel is locked or connected: " + plug)
            cmds.cutKey(plug, clear=True)
            keyed_plugs.append(plug)
        for frame, values in samples:
            if side == "Left":
                horizontal = values.get("eyeLookOutLeft", 0.0) - values.get("eyeLookInLeft", 0.0)
            else:
                horizontal = values.get("eyeLookInRight", 0.0) - values.get("eyeLookOutRight", 0.0)
            vertical = values.get("eyeLookUp" + side, 0.0) - values.get("eyeLookDown" + side, 0.0)
            amounts = {h_axis: horizontal, v_axis: vertical}
            maxima = {h_axis: axes[0][1], v_axis: axes[1][1]}
            inversions = {h_axis: settings.get(axes[0][2], False), v_axis: settings.get(axes[1][2], False)}
            for axis in (h_axis, v_axis):
                index = "XYZ".index(axis)
                sign = -1.0 if inversions[axis] else 1.0
                cmds.setKeyframe(joint + ".rotate" + axis, time=frame,
                                 value=float(neutral[index]) + amounts[axis] * maxima[axis] * sign)
    if keyed_plugs:
        cmds.keyTangent(keyed_plugs, edit=True, inTangentType="linear", outTangentType="linear")
    return {"eyeJointKeys": len(samples) * len(keyed_plugs),
            "eyeJoints": [settings.get("leftJoint"), settings.get("rightJoint")]}


def _maya_fps():
    unit = cmds.currentUnit(query=True, time=True)
    standard = {"game": 15.0, "film": 24.0, "pal": 25.0, "ntsc": 30.0,
                "show": 48.0, "palf": 50.0, "ntscf": 60.0}
    if unit in standard:
        return standard[unit]
    match = re.match(r"([0-9.]+)fps$", unit)
    return float(match.group(1)) if match else 24.0


def _set_maya_fps(fps):
    fps = float(fps)
    if fps <= 0:
        raise RuntimeError("Maya FPS must be greater than zero.")
    standard = {15.0: "game", 24.0: "film", 25.0: "pal", 30.0: "ntsc",
                48.0: "show", 50.0: "palf", 60.0: "ntscf"}
    unit = standard.get(fps, ("%g" % fps) + "fps")
    cmds.currentUnit(time=unit, updateAnimation=False)
    return _maya_fps()


def _detect_csv_fps(rows, fallback):
    for header in rows[0]:
        if _normalized(header) in ("fps", "framerate", "capturefps", "sourcefps"):
            for row in rows[:10]:
                try:
                    value = float(row.get(header, ""))
                    if value > 0: return value, "CSV column: " + header
                except (TypeError, ValueError): pass
    return float(fallback), "UI fallback"


def import_csv(path, start_frame=None, source_fps=30.0, preserve_timing=True,
               auto_detect_fps=True, maya_fps=None):
    # Stop playback before changing thousands of controller keys. Otherwise a
    # dense facial rig can keep evaluating while import edits the animCurves.
    cmds.play(state=False)
    eye_settings = eye_rig_settings()
    if not os.path.isfile(path): raise RuntimeError("CSV file not found: " + path)
    with open(path, "r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames and len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("Duplicate CSV headers")
        rows = list(reader)
    if not rows: raise RuntimeError("CSV has no data rows.")
    channel_headers = {h: _header_channel(h) for h in rows[0] if h and _header_channel(h)}
    if set(channel_headers.values()) != set(ARKIT_52):
        raise ValueError("Missing ARKit channels: " + ", ".join(sorted(set(ARKIT_52)-set(channel_headers.values()))))
    if not channel_headers: raise RuntimeError("No ARKit 52 columns were found in the CSV header.")
    frame_headers = [h for h in rows[0] if _normalized(h) in ("frame", "framenumber")]
    timestamp_headers = [h for h in rows[0] if _normalized(h) in
                         ("timestamp", "time", "timeseconds", "seconds")]
    detected_fps, fps_source = _detect_csv_fps(rows, source_fps) if auto_detect_fps \
        else (float(source_fps), "UI value")
    if detected_fps <= 0: raise RuntimeError("Source FPS must be greater than zero.")
    maya_fps = _set_maya_fps(maya_fps) if maya_fps is not None else _maya_fps()
    # Only touch the scene after the file has been fully validated. Never
    # rebuild the mapping here: reconnecting hundreds of blendShape plugs can
    # stall a production Maya scene and is unrelated to baking CSV keys.
    if ACTIVE_NAMESPACE:
        required = (RIG_GROUP, DATA_NODE, FINAL_NODE, ANIM_NODE,
                    _control_node("Jaw"), _control_node("EyeAim_L"))
        missing = [node for node in required if not cmds.objExists(node)]
        if missing:
            raise RuntimeError("Selected character does not contain a complete ARKit rig: " +
                               ", ".join(missing))
    required_mapping_nodes = [_with_namespace("ARKit_SUM_jawOpen"),
                              _with_namespace("ARKit_SUM_mouthRollUpper"),
                              _with_namespace("ARKit_SUM_eyeBlinkLeft")]
    if not all(cmds.objExists(node) for node in required_mapping_nodes):
        raise RuntimeError(
            "Controller mapping is not built. Click Create Animator Rig once, "
            "then import the CSV again."
        )
    if validate_detail_rig():
        raise RuntimeError("Build the V1.2.1 rig before importing.")
    base = cmds.playbackOptions(query=True, minTime=True) if start_frame is None else float(start_frame)
    plugs = detail_plugs()
    controller_plugs = list(plugs.values())
    if len(channel_headers) != len(set(channel_headers.values())) or None in rows[0]:
        raise ValueError("Duplicate ARKit channels")
    samples = []
    first = None
    for i, row in enumerate(rows):
        seconds = i / detected_fps
        if preserve_timing and (timestamp_headers or frame_headers):
            stamp = float(row[(timestamp_headers or frame_headers)[0]])
            if first is None:
                first = stamp
            seconds = (stamp - first) / (1 if timestamp_headers else detected_fps)
        frame = base + seconds * maya_fps if preserve_timing else base + i
        if not math.isfinite(frame) or (samples and frame <= samples[-1][0]):
            raise ValueError("Invalid or duplicate sample time at row %d" % (i+2))
        values = {a:float(row[h]) for h,a in channel_headers.items()}
        for a, value in values.items():
            if not 0 <= value <= 1:
                raise ValueError("Expected 0..1 at row %d: %s" % (i+2,a))
        samples.append((frame, values))
    for p in controller_plugs:
        if not cmds.getAttr(p, settable=True):
            raise RuntimeError("Locked or driven channel: "+p)
    eye_connection_result = ({"connectedEyeJoints": [eye_settings.get("leftJoint"),
                                                       eye_settings.get("rightJoint")]}
                             if ACTIVE_NAMESPACE else build_eye_joint_mapping(eye_settings))
    for p in controller_plugs:
        cmds.cutKey(p, clear=True)
        cmds.setAttr(p, 0)
    for frame, values in samples:
        for a, value in values.items():
            cmds.setKeyframe(plugs[a], time=frame, value=value)
    timeline_end = max(base, frame)
    cmds.playbackOptions(minTime=base, maxTime=timeline_end,
                         animationStartTime=base, animationEndTime=timeline_end)
    cmds.currentTime(base, edit=True, update=False)
    if controller_plugs:
        # setKeyframe above already creates ordinary animCurve keys. Avoid
        # bakeResults(simulation=True), which evaluates an entire production
        # scene per frame and can make Maya appear frozen.
        cmds.keyTangent(controller_plugs, edit=True, inTangentType="linear", outTangentType="linear")
    hide_arkit_history()
    # Do not dirty/refresh the entire Maya scene here. Production characters
    # may contain several heavy blendShape deformers; forcing all plugs dirty
    # can block Maya long after the CSV keys have already been created.
    if not cmds.objExists(ANIM_NODE + ".csvSource"):
        cmds.addAttr(ANIM_NODE, longName="csvSource", dataType="string")
    cmds.setAttr(ANIM_NODE + ".csvSource", os.path.normpath(path), type="string")
    actual_keys = sum(cmds.keyframe(plug, query=True, keyframeCount=True) or 0
                      for plug in controller_plugs)
    result = {
        "rows": len(rows), "channels": len(set(channel_headers.values())),
        "controllerChannels": len(controller_plugs), "keys": actual_keys,
        "start": base, "end": frame,
        "sourceFps": detected_fps, "sourceFpsDetectedFrom": fps_source,
        "mayaFps": maya_fps, "preserveTiming": bool(preserve_timing),
        "durationSeconds": (frame - base) / maya_fps if maya_fps else 0.0,
    }
    result.update(eye_connection_result)
    result["eyeJointKeys"] = 0
    result["eyeJointDriver"] = "Detail 52 + EyeAim"
    result["eyeOutputMode"] = eye_settings.get("mode", "BlendShape")
    result["viewportSafety"] = enable_safe_viewport_evaluation()
    return result


def import_capture_folder(folder, start_frame=1.0, source_fps_override=None):
    """Import at capture FPS, then restore Maya FPS and retime keys automatically."""
    selection = find_capture_csv(folder)
    original_unit = cmds.currentUnit(query=True, time=True)
    original_fps = _maya_fps()
    detected_fps = selection.get("sourceFps")
    selected_fps = source_fps_override if source_fps_override is not None else detected_fps
    if selected_fps is None:
        raise RuntimeError("CAPTURE_FPS_INPUT_REQUIRED")
    source_fps = float(selected_fps)
    if source_fps <= 0:
        raise RuntimeError("Source FPS must be greater than zero.")
    fps_source = ("Manual user input" if source_fps_override is not None
                  else selection["sourceFpsDetectedFrom"])
    result = import_csv(selection["path"], start_frame=start_frame, source_fps=source_fps,
                        preserve_timing=True, auto_detect_fps=False)
    keyed_plugs = list(detail_plugs().values())
    key_times = []
    for plug in keyed_plugs:
        key_times.extend(cmds.keyframe(plug, query=True, timeChange=True) or [])
    if key_times:
        start, end = min(key_times), max(key_times)
        cmds.playbackOptions(minTime=start, maxTime=end,
                             animationStartTime=start, animationEndTime=end)
        cmds.currentTime(start, edit=True, update=False)
    else:
        start = end = float(start_frame)
    if not cmds.referenceQuery(ANIM_NODE, isNodeReferenced=True):
        if not cmds.objExists(ANIM_NODE + ".captureFolder"):
            cmds.addAttr(ANIM_NODE, longName="captureFolder", dataType="string")
        cmds.setAttr(ANIM_NODE + ".captureFolder", os.path.normpath(folder), type="string")
    result.update({
        "selectedCsv": selection["path"],
        "folderCsvCandidates": selection["candidateCount"],
        "sourceFps": source_fps,
        "sourceFpsDetectedFrom": fps_source,
        "originalMayaFps": original_fps,
        "restoredMayaFps": _maya_fps(),
        "start": start, "end": end,
        "timingWorkflow": "sample times in scene FPS",
    })
    result["audioImport"] = import_capture_audio(folder, selection["path"], start)
    return result


def _mesh_source_samples(rows, source_fps):
    """Return normalized source seconds for each CSV row."""
    frame_headers = [header for header in rows[0]
                     if _normalized(header) in ("frame", "framenumber")]
    timestamp_headers = [header for header in rows[0] if _normalized(header) in
                         ("timestamp", "time", "timeseconds", "seconds")]
    samples = []
    first_frame = None
    first_timestamp = None
    for row_index, row in enumerate(rows):
        seconds = float(row_index) / source_fps
        if timestamp_headers:
            try:
                timestamp = float(row[timestamp_headers[0]])
                if first_timestamp is None:
                    first_timestamp = timestamp
                seconds = timestamp - first_timestamp
            except (TypeError, ValueError):
                pass
        elif frame_headers:
            try:
                frame = float(row[frame_headers[0]])
                if first_frame is None:
                    first_frame = frame
                seconds = (frame - first_frame) / source_fps
            except (TypeError, ValueError):
                pass
        samples.append(max(0.0, seconds))
    return samples


def _linear_sample(times, values, sample_time):
    if sample_time <= times[0]:
        return values[0]
    if sample_time >= times[-1]:
        return values[-1]
    right = bisect.bisect_right(times, sample_time)
    left = right - 1
    span = times[right] - times[left]
    if span <= 0.0:
        return values[left]
    ratio = (sample_time - times[left]) / span
    return values[left] + ((values[right] - values[left]) * ratio)


def import_csv_to_mesh(path, blendshape, start_frame=1.0, source_fps=60.0):
    """Resample ARKit CSV to Maya FPS and key blendShape channels directly."""
    cmds.play(state=False)
    if not blendshape or not cmds.objExists(blendshape) or cmds.nodeType(blendshape) != "blendShape":
        raise RuntimeError("Choose a valid ARKit BlendShape before importing to Mesh.")
    source_fps = float(source_fps)
    if source_fps <= 0.0:
        raise RuntimeError("Source FPS must be greater than zero.")
    if not os.path.isfile(path):
        raise RuntimeError("CSV file not found: " + path)
    with open(path, "r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise RuntimeError("CSV has no data rows.")
    channel_headers = {header: _header_channel(header) for header in rows[0]
                       if _header_channel(header)}
    if not channel_headers:
        raise RuntimeError("No ARKit 52 columns were found in the CSV header.")
    aliases = _channel_alias_map(blendshape)
    vr = not aliases and bool(_vroid_alias_map(blendshape))
    if vr:
        aliases = _vroid_alias_map(blendshape)
        headers = {a:h for h,a in channel_headers.items()}
        if set(headers) != set(ARKIT_52):
            raise ValueError("VRoid retargeting requires all 52 ARKit inputs.")
        rows = [dict(row, **vroid_pose({a:float(row[h]) for a,h in headers.items()}))
                for row in rows]
        channel_headers = {a:a for a in VROID_MAPPING if a in aliases}
    available = {channel: header for header, channel in channel_headers.items()
                 if channel in aliases}
    if not available:
        raise RuntimeError(
            "The selected BlendShape has no ARKit 52 aliases. "
            "Import CSV to Mesh requires an ARKit-compatible BlendShape node."
        )

    source_times = _mesh_source_samples(rows, source_fps)
    target_fps = _maya_fps()
    # Count samples rather than only first-to-last intervals: 60 rows at 60fps
    # represent one second and therefore become 30 integer-frame keys at 30fps.
    if len(source_times) > 1:
        last_step = max(1.0 / source_fps, source_times[-1] - source_times[-2])
    else:
        last_step = 1.0 / source_fps
    duration_seconds = source_times[-1] + last_step
    target_count = max(1, int(round(duration_seconds * target_fps)))
    target_frames = [float(start_frame) + index for index in range(target_count)]
    target_seconds = [index / target_fps for index in range(target_count)]
    disconnected = []

    cmds.undoInfo(openChunk=True, chunkName="Import ARKit CSV to Mesh")
    try:
        for channel, header in available.items():
            alias = aliases[channel]
            destination = "%s.%s" % (blendshape, alias)
            incoming = cmds.listConnections(destination, source=True,
                                            destination=False, plugs=True) or []
            for source in incoming:
                if cmds.isConnected(source, destination):
                    cmds.disconnectAttr(source, destination)
                    disconnected.append(destination)
            values = []
            for row in rows:
                try:
                    values.append(max(0.0, min(1.0, float(row[header]))))
                except (TypeError, ValueError):
                    values.append(values[-1] if values else 0.0)
            cmds.cutKey(blendshape, attribute=alias, clear=True)
            for frame, seconds in zip(target_frames, target_seconds):
                value = _linear_sample(source_times, values, seconds)
                cmds.setKeyframe(blendshape, attribute=alias, time=frame, value=value)
            cmds.keyTangent(blendshape, attribute=alias, edit=True,
                            inTangentType="linear", outTangentType="linear")
        timeline_end = target_frames[-1]
        cmds.playbackOptions(minTime=start_frame, maxTime=timeline_end,
                             animationStartTime=start_frame, animationEndTime=timeline_end)
        cmds.currentTime(start_frame, edit=True, update=False)
    finally:
        cmds.undoInfo(closeChunk=True)
    return {
        "mode": "VRoid Mesh direct" if vr else "Mesh direct",
        "selectedCsv": os.path.normpath(path),
        "blendShape": blendshape,
        "sourceRows": len(rows),
        "sourceFps": source_fps,
        "mayaFps": target_fps,
        "channels": len(available),
        "keysPerChannel": target_count,
        "start": target_frames[0],
        "end": target_frames[-1],
        "durationSeconds": duration_seconds,
        "disconnectedInputs": len(set(disconnected)),
        "missingBlendShapeTargets": sorted(set(channel_headers.values()) - set(available)),
    }


def import_capture_folder_to_mesh(folder, blendshape, start_frame=1.0,
                                  source_fps_override=None):
    """Find the raw capture CSV, detect FPS, and bake it directly to a mesh."""
    selection = find_capture_csv(folder)
    source_fps = (float(source_fps_override) if source_fps_override is not None
                  else selection.get("sourceFps"))
    if source_fps is None:
        raise RuntimeError("CAPTURE_FPS_INPUT_REQUIRED")
    result = import_csv_to_mesh(selection["path"], blendshape,
                                start_frame=start_frame, source_fps=source_fps)
    result.update({
        "captureFolder": os.path.normpath(folder),
        "folderCsvCandidates": selection["candidateCount"],
        "sourceFpsDetectedFrom": ("Manual user input" if source_fps_override is not None
                                  else selection["sourceFpsDetectedFrom"]),
    })
    result["audioImport"] = import_capture_audio(
        folder, selection["path"], result["start"])
    return result


def reload_csv(source_fps=30.0, preserve_timing=True, auto_detect_fps=True,
               maya_fps=None):
    plug = ANIM_NODE + ".csvSource"
    legacy_plug = DATA_NODE + ".csvSource"
    if not cmds.objExists(plug) and cmds.objExists(legacy_plug):
        path = cmds.getAttr(legacy_plug)
        if path: return import_csv(path, source_fps=source_fps,
                                   preserve_timing=preserve_timing,
                                   auto_detect_fps=auto_detect_fps,
                                   maya_fps=maya_fps)
    if not cmds.objExists(plug) or not cmds.getAttr(plug): raise RuntimeError("No previous CSV path is stored.")
    return import_csv(cmds.getAttr(plug), source_fps=source_fps,
                      preserve_timing=preserve_timing,
                      auto_detect_fps=auto_detect_fps,
                      maya_fps=maya_fps)


def zero_animator_correction():
    reset = []
    skipped = []
    for control in CONTROL_LAYOUT:
        ctrl = _control_node(control)
        if cmds.objExists(ctrl):
            for axis in "XY":
                plug = ctrl + ".translate" + axis
                if cmds.getAttr(plug, lock=True) or not cmds.getAttr(plug, settable=True):
                    skipped.append(plug)
                    continue
                cmds.setAttr(plug, 0)
                reset.append(plug)
    fine = [_control_node(name)+"."+a+"Adjust" for name, channels in FINE_CORRECTIONS.items()
            for a in channels]
    for plug in fine + [_control_node("UpperLip") + ".mouthRollUpper",
                        _control_node("LowerLip") + ".mouthRollLower"]:
        if cmds.objExists(plug) and cmds.getAttr(plug, settable=True):
            cmds.setAttr(plug, 0)
            reset.append(plug)
    return {"resetChannels": len(reset), "skippedLockedChannels": len(skipped)}


def _timeline_frames():
    """Return one-sample-per-frame times across the current playback range."""
    start = float(cmds.playbackOptions(query=True, minTime=True))
    end = float(cmds.playbackOptions(query=True, maxTime=True))
    frames = []
    value = start
    while value <= end + 1e-6:
        frames.append(round(value, 6))
        value += 1.0
    if not frames or abs(frames[-1] - end) > 1e-6:
        frames.append(end)
    return start, end, frames


def bake_connected_facial_outputs():
    """Bake tool-driven blendShapes and eye rotations over the timeline."""
    start, end, frames = _timeline_frames()
    blendshape_plugs = []
    for node in cmds.ls(type="blendShape") or []:
        leaf = node.rsplit("|", 1)[-1]
        node_namespace = leaf.rsplit(":", 1)[0] if ":" in leaf else ""
        if node_namespace != ACTIVE_NAMESPACE:
            continue
        for alias in blendshape_aliases(node):
            plug = node + "." + alias
            source = cmds.connectionInfo(plug, sourceFromDestination=True)
            if source and (source.startswith(FINAL_NODE + ".")
                           or source.startswith(VROID_NODE + ".")):
                blendshape_plugs.append(plug)

    eye_plugs = []
    settings = eye_rig_settings()
    for key in ("leftJoint", "rightJoint"):
        joint = settings.get(key, "")
        if not joint or not cmds.objExists(joint):
            continue
        for axis in "XYZ":
            plug = joint + ".rotate" + axis
            source = cmds.connectionInfo(plug, sourceFromDestination=True)
            if source and _eye_source_is_ours(source):
                eye_plugs.append(plug)

    plugs = blendshape_plugs + eye_plugs
    if not plugs:
        raise RuntimeError("No tool-driven BlendShape channels or eye joints were found.")

    current = cmds.currentTime(query=True)
    auto_key = cmds.autoKeyframe(query=True, state=True)
    samples = {plug: [] for plug in plugs}
    cmds.undoInfo(openChunk=True, chunkName="Bake ARkitForAnimators Outputs")
    try:
        cmds.autoKeyframe(state=False)
        cmds.refresh(suspend=True)
        for frame in frames:
            cmds.currentTime(frame, edit=True, update=True)
            for plug in plugs:
                samples[plug].append(float(cmds.getAttr(plug)))
        for plug in plugs:
            source = cmds.connectionInfo(plug, sourceFromDestination=True)
            if source:
                cmds.disconnectAttr(source, plug)
        _delete_eye_driver_nodes()
        for plug, values in samples.items():
            for frame, value in zip(frames, values):
                cmds.setKeyframe(plug, time=frame, value=value)
        if plugs:
            cmds.keyTangent(plugs, time=(start, end), inTangentType="auto",
                            outTangentType="auto")
    finally:
        cmds.refresh(suspend=False)
        cmds.autoKeyframe(state=auto_key)
        cmds.currentTime(current, edit=True, update=True)
        cmds.undoInfo(closeChunk=True)
    return {
        "start": start, "end": end, "sampleCount": len(frames),
        "blendShapeChannels": len(blendshape_plugs),
        "eyeJointChannels": len(eye_plugs),
        "keysCreated": len(frames) * len(plugs),
    }


def delete_generated_rig():
    """Delete only nodes generated by ARkitForAnimators for this character."""
    if (cmds.objExists(RIG_GROUP)
            and cmds.referenceQuery(RIG_GROUP, isNodeReferenced=True)):
        raise RuntimeError("A referenced facial rig cannot be deleted from this scene.")
    disconnected = disconnect_all_blendshapes()
    eye_result = _delete_eye_driver_nodes()
    _delete_network_nodes()
    deleted = []
    world_ref = _with_namespace("ARKit_FacialControls_WORLD_REF")
    # PLACEMENT_GROUP is the parent of RIG_GROUP, while WORLD_REF is a
    # separate hidden constraint target. Both must be removed explicitly.
    for node in (HEAD_CONSTRAINT, PLACEMENT_GROUP, RIG_GROUP, world_ref,
                 VROID_NODE, FINAL_NODE, DATA_NODE, ANIM_NODE):
        if cmds.objExists(node) and not cmds.referenceQuery(node, isNodeReferenced=True):
            cmds.delete(node)
            deleted.append(node)
    return {
        "deletedNodes": deleted,
        "disconnectedBlendShapes": disconnected,
        "eyeDriversRemoved": eye_result,
    }


def mapping_diagnostics(blendshape=None):
    mapped = set(ARKIT_52) - set(validate_detail_rig())
    result = {"mappedChannels": sorted(mapped), "unmappedChannels": sorted(set(ARKIT_52) - mapped)}
    if blendshape and cmds.objExists(blendshape):
        vroid = vroid_mode_enabled()
        recognized = _vroid_alias_map(blendshape) if vroid else _channel_alias_map(blendshape)
        expected = (set(VROID_MAPPING) |
                    {target for _attr, target in VROID_EMOTION_CHANNELS}) if vroid else set(ARKIT_52)
        result.update({"blendShape": blendshape, "recognized": len(recognized),
                       "outputMode": "VRoid" if vroid else "ARKit",
                       "missingBlendShapeTargets": sorted(expected - set(recognized))})
    return result


def maya_main_window():
    window = omui.MQtUtil.mainWindow()
    return wrapInstance(int(window), QtWidgets.QWidget) if window else None


def _close_tool_workspace():
    """Close the tool from its custom dock-tab close button."""
    instance = FacialToolWindow.INSTANCE
    if instance:
        try:
            instance.close()
        except RuntimeError:
            pass
    control = "ARkitForAnimatorsWorkspaceControl"
    if cmds.workspaceControl(control, exists=True):
        try:
            cmds.workspaceControl(control, edit=True, close=True)
        except RuntimeError:
            pass


def _install_dock_tab_close_button():
    """Place a small X to the left of the Maya dock tab label."""
    main = maya_main_window()
    if not main:
        return False
    left_side = getattr(QtWidgets.QTabBar, "LeftSide", None)
    if left_side is None:
        left_side = QtWidgets.QTabBar.ButtonPosition.LeftSide
    for tab_bar in main.findChildren(QtWidgets.QTabBar):
        for index in range(tab_bar.count()):
            if tab_bar.tabText(index).strip() != "ARkitForAnimators":
                continue
            existing = tab_bar.tabButton(index, left_side)
            if existing and existing.objectName() == "ARkitForAnimatorsTabCloseButton":
                return True
            button = QtWidgets.QToolButton(tab_bar)
            button.setObjectName("ARkitForAnimatorsTabCloseButton")
            button.setText("×")
            button.setAutoRaise(True)
            button.setFixedSize(16, 16)
            button.setToolTip("Close ARkitForAnimators")
            button.setStyleSheet(
                "QToolButton {border:none;color:#b8b8b8;font-weight:bold;padding:0px;}"
                "QToolButton:hover {color:white;background:#b94242;border-radius:2px;}"
            )
            button.clicked.connect(_close_tool_workspace)
            tab_bar.setTabButton(index, left_side, button)
            return True
    return False


class FacialToolWindow(MayaQWidgetDockableMixin, QtWidgets.QWidget):
    INSTANCE = None
    def __init__(self, parent=maya_main_window()):
        super(FacialToolWindow, self).__init__(parent)
        self.setWindowTitle("ARkitForAnimators")
        self.setObjectName("ARkitForAnimators")
        self.setMinimumWidth(430)
        self.resize(560, 900)
        self._dock_tab_timer = QtCore.QTimer(self)
        self._dock_tab_timer.setInterval(1000)
        self._dock_tab_timer.timeout.connect(_install_dock_tab_close_button)
        self._dock_tab_timer.start()
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QtWidgets.QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        content = QtWidgets.QWidget()
        content.setMinimumWidth(410)
        root = QtWidgets.QVBoxLayout(content)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        branding = QtWidgets.QHBoxLayout(); root.addLayout(branding)
        title = QtWidgets.QLabel("ARkitForAnimators v%s" % __version__)
        title.setStyleSheet("font-size:16px;font-weight:bold;padding:6px")
        branding.addWidget(title)
        branding.addStretch(1)
        credit = QtWidgets.QLabel("청강 융합콘텐츠스쿨 김도형 교수")
        credit.setStyleSheet("color:#aaaaaa;padding:6px")
        branding.addWidget(credit)
        character_row = QtWidgets.QHBoxLayout(); root.addLayout(character_row)
        character_row.addWidget(QtWidgets.QLabel("Character"))
        self.character_combo = QtWidgets.QComboBox(); character_row.addWidget(self.character_combo, 1)
        for namespace in available_character_namespaces():
            self.character_combo.addItem(namespace or "<Root>", namespace)
        if self.character_combo.count() == 0:
            self.character_combo.addItem("<Root>", "")
        refresh_characters = QtWidgets.QPushButton("Refresh")
        refresh_characters.clicked.connect(self.refresh_characters)
        character_row.addWidget(refresh_characters)
        _set_active_namespace(self.character_combo.currentData() or "")
        update_follow_switch_position()
        self.character_combo.currentIndexChanged.connect(self.character_changed)
        row = QtWidgets.QHBoxLayout(); root.addLayout(row)
        self.bs_combo = QtWidgets.QComboBox(); row.addWidget(self.bs_combo, 1)
        self.vroid_mode = QtWidgets.QCheckBox("VRoid")
        self.vroid_mode.setToolTip(
            "Create an ARKit-to-VRoid mapping for standard Fcl_ blendShapes. "
            "CSV data is still baked as ordinary controller keyframes."
        )
        self.vroid_mode.setChecked(vroid_mode_enabled())
        self.vroid_mode.toggled.connect(self.refresh_blendshapes)
        row.addWidget(self.vroid_mode)
        self.find_blendshape_button = QtWidgets.QPushButton("Find BlendShape")
        self.find_blendshape_button.clicked.connect(self.refresh_blendshapes)
        row.addWidget(self.find_blendshape_button)
        head_row = QtWidgets.QHBoxLayout(); root.addLayout(head_row)
        head_row.addWidget(QtWidgets.QLabel("Head Controller"))
        self.head_edit = QtWidgets.QLineEdit(); self.head_edit.setPlaceholderText("Select the head control")
        head_row.addWidget(self.head_edit, 1)
        use_head = QtWidgets.QPushButton("Use Selected"); use_head.clicked.connect(self.use_selected_head)
        head_row.addWidget(use_head)
        self.follow_head = QtWidgets.QCheckBox("Follow Head")
        self.follow_head.setToolTip("On: follow the head. Off: stay fixed in world space.")
        self.follow_head.toggled.connect(self.toggle_head_follow)
        head_row.addWidget(self.follow_head)

        eye_group = QtWidgets.QGroupBox("Eye Joint Output (optional)"); root.addWidget(eye_group)
        eye_layout = QtWidgets.QGridLayout(eye_group)
        self.left_eye_edit = QtWidgets.QLineEdit(); self.right_eye_edit = QtWidgets.QLineEdit()
        for row_index, (label, edit, side) in enumerate((
                ("Left Eye Joint", self.left_eye_edit, "left"),
                ("Right Eye Joint", self.right_eye_edit, "right"))):
            eye_layout.addWidget(QtWidgets.QLabel(label), row_index, 0)
            eye_layout.addWidget(edit, row_index, 1, 1, 3)
            button = QtWidgets.QPushButton("Use Selected")
            button.clicked.connect(partial(self.use_selected_eye_joint, side))
            eye_layout.addWidget(button, row_index, 4)
        eye_layout.addWidget(QtWidgets.QLabel("Output"), 2, 0)
        self.eye_mode = QtWidgets.QComboBox(); self.eye_mode.addItems(("BlendShape", "Joint", "Both"))
        eye_layout.addWidget(self.eye_mode, 2, 1)
        eye_layout.addWidget(QtWidgets.QLabel("Horizontal Axis"), 2, 2)
        self.eye_h_axis = QtWidgets.QComboBox(); self.eye_h_axis.addItems(("X", "Y", "Z"))
        eye_layout.addWidget(self.eye_h_axis, 2, 3)
        self.eye_h_invert = QtWidgets.QCheckBox("Invert H"); eye_layout.addWidget(self.eye_h_invert, 2, 4)
        eye_layout.addWidget(QtWidgets.QLabel("Vertical Axis"), 3, 0)
        self.eye_v_axis = QtWidgets.QComboBox(); self.eye_v_axis.addItems(("X", "Y", "Z"))
        eye_layout.addWidget(self.eye_v_axis, 3, 1)
        self.eye_v_invert = QtWidgets.QCheckBox("Invert V"); eye_layout.addWidget(self.eye_v_invert, 3, 2)
        self.eye_h_max = QtWidgets.QDoubleSpinBox(); self.eye_h_max.setRange(0.1, 90.0); self.eye_h_max.setSuffix(" deg")
        self.eye_v_max = QtWidgets.QDoubleSpinBox(); self.eye_v_max.setRange(0.1, 90.0); self.eye_v_max.setSuffix(" deg")
        eye_layout.addWidget(QtWidgets.QLabel("H Max"), 4, 0); eye_layout.addWidget(self.eye_h_max, 4, 1)
        eye_layout.addWidget(QtWidgets.QLabel("V Max"), 4, 2); eye_layout.addWidget(self.eye_v_max, 4, 3)
        capture_eye = QtWidgets.QPushButton("Capture Neutral / Save Eye Setup")
        capture_eye.clicked.connect(self.capture_eye_setup); eye_layout.addWidget(capture_eye, 4, 4)
        self.eye_h_invert.toggled.connect(self.apply_eye_setup)
        self.eye_v_invert.toggled.connect(self.apply_eye_setup)

        fps_group = QtWidgets.QGroupBox("CSV Timing - Automatic"); root.addWidget(fps_group)
        fps_layout = QtWidgets.QHBoxLayout(fps_group)
        self.timing_status = QtWidgets.QLabel(
            "Capture FPS: detected from folder metadata  |  Maya FPS: %.3g (restored after import)"
            % _maya_fps()
        )
        self.timing_status.setWordWrap(True)
        fps_layout.addWidget(self.timing_status)
        ffmpeg_row = QtWidgets.QHBoxLayout(); root.addLayout(ffmpeg_row)
        ffmpeg_row.addWidget(QtWidgets.QLabel("FFmpeg Folder"))
        self.ffmpeg_edit = QtWidgets.QLineEdit(ffmpeg_folder())
        self.ffmpeg_edit.setPlaceholderText("Folder containing ffmpeg.exe and ffprobe.exe")
        self.ffmpeg_edit.editingFinished.connect(self.save_ffmpeg_path)
        ffmpeg_row.addWidget(self.ffmpeg_edit, 1)
        ffmpeg_browse = QtWidgets.QPushButton("Browse")
        ffmpeg_browse.clicked.connect(self.pick_ffmpeg_folder)
        ffmpeg_row.addWidget(ffmpeg_browse)
        buttons = [("Create Animator Rig", self.make_rig),
                   ("Select / Move Facial Rig", self.select_rig),
                   ("Import CSV to Ctrl rig", self.pick_csv),
                   ("Import CSV to Mesh", self.pick_csv_to_mesh)]
        for text, callback in buttons:
            button = QtWidgets.QPushButton(text); button.clicked.connect(callback); root.addWidget(button)
        self.picker_buttons = {}
        detail = QtWidgets.QGroupBox("Detail 52  |  Select group, edit keys in Channel Box")
        root.addWidget(detail)
        layout = QtWidgets.QGridLayout(detail)
        for i, (group, channels) in enumerate(DETAIL_GROUPS.items()):
            b = QtWidgets.QPushButton(group.replace("_", " "))
            b.setToolTip("\n".join(channels))
            self._register_picker(b, "Detail_" + group)
            layout.addWidget(b, i//4, i%4)
        picker = QtWidgets.QGroupBox("Facial Picker   |   Shift + click to toggle")
        grid = QtWidgets.QGridLayout(picker); root.addWidget(picker)
        grid.setHorizontalSpacing(6); grid.setVerticalSpacing(5)
        for i, (label, mode) in enumerate((("Sel. ALL", "all"), ("Corrections", "main"), ("Detail 52", "detail"))):
            btn = QtWidgets.QPushButton(label)
            btn.setMinimumHeight(30)
            btn.clicked.connect(partial(self.select_group, mode))
            if not i:
                btn.setStyleSheet("QPushButton {background:#87ded2;color:#10282a;font-weight:bold;border-radius:5px;} QPushButton:hover {background:#b2fff4;}")
                btn.setToolTip("Select all correction and Detail controls for the active character")
            grid.addWidget(btn, 0, (0, 3, 7)[i], 1, (3, 4, 3)[i])
        grid.setContentsMargins(10, 12, 10, 14)
        picker_colors = {
            "brow": "#446044", "eye": "#236267", "mid": "#394e79", "mouth": "#813f53"
        }
        for name, (r, c, span) in PICKER_UI_LAYOUT.items():
            if name.startswith("Brow"):
                color = picker_colors["brow"]
            elif name.startswith(("Eye", "Squint")):
                color = picker_colors["eye"]
            elif name.startswith(("Cheek", "Nose")):
                color = picker_colors["mid"]
            else:
                color = picker_colors["mouth"]
            label = name.replace("Pucker_Funnel", "Pucker\nFunnel").replace("_", "\n")
            b = QtWidgets.QPushButton(label)
            b.setMinimumSize(62, 38); b.setMaximumHeight(40)
            if name.startswith("EyeAim"):
                color = "#087a93"
                b.setText("◉  Eye Aim " + name[-1])
            if name == "MouthShift":
                b.setText("↔  Shift")
            b.setToolTip(_control_node(name))
            b.setStyleSheet(
                "QPushButton {background:%s;color:white;font-weight:bold;"
                "border:1px solid rgba(255,255,255,40);border-radius:6px;padding:2px;}"
                "QPushButton:hover {background:%s;border:1px solid white;}"
                "QPushButton:pressed {padding-top:5px;}" % (color, color)
            )
            self._register_picker(b, name)
            grid.addWidget(b, r+1, c, 1, span)
        emotion = QtWidgets.QPushButton("Emotion")
        emotion.setToolTip("VRoid expressions | Edit in Channel Box")
        self._register_picker(emotion, "Emotion")
        grid.addWidget(emotion, 9, 6, 1, 3)
        self.vroid_mode.toggled.connect(self._vroid_defaults)
        self.eye_mode.currentTextChanged.connect(self._filter_picker)
        self._filter_picker()
        for column in range(10):
            grid.setColumnStretch(column, 1)
        util = QtWidgets.QHBoxLayout(); root.addLayout(util)
        for text, callback in (("Zero Corrections", self.zero), ("Disconnect", self.disconnect),
                               ("Reconnect", self.reconnect), ("Reload CSV", self.reload),
                               ("Bake", self.bake_outputs), ("Del. Rig", self.delete_rig),
                               ("Diagnostics", self.diagnostics)):
            b = QtWidgets.QPushButton(text); b.clicked.connect(callback); util.addWidget(b)
        self.status = QtWidgets.QPlainTextEdit(); self.status.setReadOnly(True); self.status.setMaximumHeight(125); root.addWidget(self.status)
        self.refresh_blendshapes()
        stored_head = _stored_head_controller() if cmds.objExists(RIG_GROUP) else ""
        if stored_head:
            self.head_edit.setText(stored_head)
        self.follow_head.blockSignals(True)
        switch_plug = _with_namespace("ARKit_CTRL_FollowHead") + ".followHead"
        self.follow_head.setChecked(bool(cmds.getAttr(switch_plug)) if cmds.objExists(switch_plug) else False)
        self.follow_head.blockSignals(False)
        self.load_eye_setup()
        self._filter_picker()

    def log(self, value): self.status.setPlainText(value if isinstance(value, str) else json.dumps(value, indent=2))
    def activate_character(self):
        return _set_active_namespace(self.character_combo.currentData() or "")
    def refresh_characters(self):
        previous = self.character_combo.currentData() or ""
        namespaces = available_character_namespaces()
        self.character_combo.blockSignals(True); self.character_combo.clear()
        for namespace in namespaces or [""]:
            self.character_combo.addItem(namespace or "<Root>", namespace)
        index = self.character_combo.findData(previous)
        self.character_combo.setCurrentIndex(index if index >= 0 else 0)
        self.character_combo.blockSignals(False)
        self.character_changed()
    def character_changed(self, _index=None):
        namespace = self.activate_character()
        if hasattr(self, "picker_buttons"):
            self.sync_picker()
        self.vroid_mode.blockSignals(True)
        self.vroid_mode.setChecked(vroid_mode_enabled())
        self.vroid_mode.blockSignals(False)
        update_follow_switch_position()
        switch_plug = _with_namespace("ARKit_CTRL_FollowHead") + ".followHead"
        self.follow_head.blockSignals(True)
        self.follow_head.setChecked(bool(cmds.getAttr(switch_plug)) if cmds.objExists(switch_plug) else False)
        self.follow_head.blockSignals(False)
        referenced = bool(ACTIVE_NAMESPACE and cmds.objExists(RIG_GROUP) and
                          cmds.referenceQuery(RIG_GROUP, isNodeReferenced=True))
        self.follow_head.setEnabled(True)
        self.follow_head.setToolTip(
            "Referenced rig setup: choose the namespaced head control once. "
            "After creation, use ARKit_CTRL_FollowHead near Jaw."
            if referenced else "Initial setup option. Use the FollowHead curve near Jaw afterward."
        )
        self.refresh_blendshapes()
        self.load_eye_setup()
        self._filter_picker()
        self.log("Active character: " + (namespace or "<Root>"))
    def _vroid_defaults(self, enabled):
        if enabled:
            joints = vroid_joints()
            if not self.head_edit.text():
                self.head_edit.setText(joints.get("head",""))
            if "leftJoint" in joints and "rightJoint" in joints and not eye_rig_settings().get("leftJoint"):
                self.left_eye_edit.setText(joints["leftJoint"])
                self.right_eye_edit.setText(joints["rightJoint"])
                self.eye_mode.setCurrentText("Both")
                self.eye_h_axis.setCurrentText("Z")
                self.eye_v_axis.setCurrentText("X")
                for box, flag in ((self.eye_v_invert,True),(self.eye_h_invert,False)):
                    box.blockSignals(True)
                    box.setChecked(flag)
                    box.blockSignals(False)
        else:
            self.load_eye_setup()
        self._filter_picker()

    def _filter_picker(self, *_):
        vr = self.vroid_mode.isChecked()
        eyes = self.eye_mode.currentText() != "BlendShape"
        for name, btn in self.picker_buttons.items():
            visible = name != "Emotion"
            if vr:
                visible = name not in VROID_UNUSED and (eyes or not name.startswith("EyeAim"))
            btn.setVisible(visible)
            if name.startswith("Detail_"):
                channels = DETAIL_GROUPS[name[7:]]
                btn.setToolTip("\\n".join(a if not vr or a in VROID_INPUTS or (eyes and a.startswith("eyeLook"))
                                          else a+" (CSV only)" for a in channels))

    def selected_bs(self): return self.bs_combo.currentText().split("  [")[0] if self.bs_combo.currentText() else None
    def refresh_blendshapes(self, _checked=None):
        self.activate_character()
        self.bs_combo.clear()
        vroid = self.vroid_mode.isChecked()
        found = find_vroid_blendshapes() if vroid else find_arkit_blendshapes()
        total = (len(VROID_MAPPING) + len(VROID_EMOTION_CHANNELS)) if vroid else len(ARKIT_52)
        for node, count in found:
            self.bs_combo.addItem("%s  [%d/%d]" % (node, count, total))
        self.log(
            "Found %d %s-compatible blendShape node(s).\n"
            "All matching nodes will be connected automatically."
            % (self.bs_combo.count(), "VRoid" if vroid else "ARKit")
        )
    def use_selected_head(self):
        selected = cmds.ls(selection=True, long=True) or []
        if not selected:
            self.log("Select a head controller in Maya first.")
            return
        self.head_edit.setText(selected[0])
        self.log("Head controller: " + selected[0])
    def pick_ffmpeg_folder(self):
        paths = cmds.fileDialog2(fileMode=3, caption="Choose FFmpeg bin Folder")
        if not paths: return
        try:
            folder = set_ffmpeg_folder(paths[0])
            self.ffmpeg_edit.setText(folder)
            probe = os.path.isfile(os.path.join(folder, "ffprobe.exe"))
            self.log("FFmpeg folder saved. ffprobe: " + ("found" if probe else "not found"))
        except RuntimeError as error:
            self.log(str(error))
    def save_ffmpeg_path(self):
        try:
            folder = set_ffmpeg_folder(self.ffmpeg_edit.text())
            self.ffmpeg_edit.setText(folder)
            probe = bool(folder and os.path.isfile(os.path.join(folder, "ffprobe.exe")))
            self.log(
                "FFmpeg folder saved: %s\nffprobe: %s"
                % (folder or "<Not configured>", "found" if probe else "not found")
            )
        except RuntimeError as error:
            self.ffmpeg_edit.setText(ffmpeg_folder())
            self.log(str(error))
    def use_selected_eye_joint(self, side):
        selected = cmds.ls(selection=True, long=True, type="joint") or []
        if not selected:
            self.log("Select an eye joint in Maya first.")
            return
        (self.left_eye_edit if side == "left" else self.right_eye_edit).setText(selected[0])
        self.log(("Left" if side == "left" else "Right") + " eye joint: " + selected[0])
    def eye_setup_from_ui(self):
        settings = eye_rig_settings()
        settings.update({
            "leftJoint": self.left_eye_edit.text().strip(),
            "rightJoint": self.right_eye_edit.text().strip(),
            "mode": self.eye_mode.currentText(),
            "horizontalAxis": self.eye_h_axis.currentText(),
            "verticalAxis": self.eye_v_axis.currentText(),
            "horizontalMax": self.eye_h_max.value(), "verticalMax": self.eye_v_max.value(),
            "invertHorizontal": self.eye_h_invert.isChecked(),
            "invertVertical": self.eye_v_invert.isChecked(),
        })
        return settings
    def load_eye_setup(self):
        settings = eye_rig_settings()
        self.left_eye_edit.setText(settings.get("leftJoint", "")); self.right_eye_edit.setText(settings.get("rightJoint", ""))
        self.eye_mode.setCurrentText(settings.get("mode", "BlendShape"))
        self.eye_h_axis.setCurrentText(settings.get("horizontalAxis", "Y")); self.eye_v_axis.setCurrentText(settings.get("verticalAxis", "X"))
        self.eye_h_max.setValue(float(settings.get("horizontalMax", 30.0))); self.eye_v_max.setValue(float(settings.get("verticalMax", 25.0)))
        self.eye_h_invert.blockSignals(True); self.eye_v_invert.blockSignals(True)
        self.eye_h_invert.setChecked(bool(settings.get("invertHorizontal", False)))
        self.eye_v_invert.setChecked(bool(settings.get("invertVertical", False)))
        self.eye_h_invert.blockSignals(False); self.eye_v_invert.blockSignals(False)
    def capture_eye_setup(self):
        try:
            settings = capture_eye_neutral(self.eye_setup_from_ui())
            self.log("Eye setup saved. Neutral rotations:\nLeft %s\nRight %s" %
                     (settings["neutralLeft"], settings["neutralRight"]))
        except RuntimeError as error:
            self.log(str(error))
    def apply_eye_setup(self, _checked=None):
        # UI initialization can emit signals before all widgets/settings exist.
        if not hasattr(self, "eye_v_max") or not cmds.objExists(RIG_GROUP):
            return
        try:
            settings = (configure_vroid_eyes(self.eye_setup_from_ui()) if self.vroid_mode.isChecked()
                        else save_eye_rig_settings(self.eye_setup_from_ui()))
            result = build_eye_joint_mapping(settings)
            self.log("Eye settings applied immediately.\n%s" % json.dumps(result, indent=2))
        except RuntimeError as error:
            self.log(str(error))
    def toggle_head_follow(self, enabled):
        if not cmds.objExists(RIG_GROUP):
            return
        head = self.head_edit.text().strip()
        if not head:
            self.log("Choose a head controller before enabling Follow Head.")
            self.follow_head.blockSignals(True); self.follow_head.setChecked(False); self.follow_head.blockSignals(False)
            return
        try:
            set_head_follow(head, enabled)
            self.log("Facial controls: " + ("following head" if enabled else "fixed in world"))
        except RuntimeError as error:
            self.log(str(error))
            self.follow_head.blockSignals(True); self.follow_head.setChecked(False); self.follow_head.blockSignals(False)
    def make_rig(self):
        self.activate_character()
        if ACTIVE_NAMESPACE and cmds.referenceQuery(RIG_GROUP, isNodeReferenced=True):
            self.log("Referenced character rigs are read-only. Select the character and use Import CSV.")
            return
        head = self.head_edit.text().strip()
        vroid = self.vroid_mode.isChecked()
        if vroid:
            configure_vroid_eyes(self.eye_setup_from_ui())
        controls = create_animator_rig(
            head or None, self.follow_head.isChecked(), vroid=vroid)
        create_face_guide(vroid=vroid)
        self.refresh_blendshapes()
        blendshape = self.selected_bs()
        diagnostics = build_mapping(
            blendshape, ensure_rig=False, vroid=vroid)
        if vroid:
            build_eye_joint_mapping()
        self.log(
            "Data nodes ready: %s, %s, %s\n"
            "Created/repositioned %d controls with face guide.\n"
            "Mapping network built automatically.\n"
            "Placement: %s\n"
            "Primary BlendShape: %s\n\n%s"
            % (
                DATA_NODE, FINAL_NODE, ANIM_NODE, len(controls),
                ("right of " + head + (" (following)" if self.follow_head.isChecked() else " (world fixed)"))
                if head else "unchanged (no head controller)",
                blendshape or "No compatible blendShape found",
                json.dumps(diagnostics, indent=2),
            )
        )
    def select_rig(self):
        self.activate_character()
        if not cmds.objExists(RIG_GROUP):
            self.log("Create Animator Rig first.")
            return
        cmds.select(RIG_GROUP, replace=True)
        self.log(
            "Selected %s. Use Maya Move/Rotate/Scale to fit the picker to the face.\n"
            "Manual offsets work in both Follow Head and World Fixed modes." % RIG_GROUP
        )
    def _register_picker(self, button, name):
        self.picker_buttons[name] = button
        button.setCheckable(True)
        button.setStyleSheet(button.styleSheet() +
            "QPushButton:checked, QPushButton:checked:hover {background:#ffda68;"
            "color:#201905;border:2px solid #fff3bf;border-radius:5px;font-weight:bold;}")
        button.clicked.connect(partial(self.select_control, name))

    def sync_picker(self, *_):
        ns = self.character_combo.currentData() or ""
        selected = {path.rsplit("|", 1)[-1] for path in
                    (cmds.ls(selection=True, objectsOnly=True, long=True) or [])}
        for name, button in self.picker_buttons.items():
            button.setChecked(_with_namespace("ARKit_CTRL_" + name, ns) in selected)

    def _pick(self, nodes):
        shift = QtWidgets.QApplication.keyboardModifiers() & QtCore.Qt.ShiftModifier
        if shift and isinstance(nodes, str):
            cmds.select(nodes, toggle=True)
        elif shift:
            selected = set(cmds.ls(selection=True, long=True) or [])
            missing = [p for p in cmds.ls(nodes, long=True) if p not in selected]
            if missing:
                cmds.select(missing, add=True)
            else:
                cmds.select(nodes, deselect=True)
                self.sync_picker()
                return False
        else:
            cmds.select(nodes, replace=True)
        self.sync_picker()
        return True

    def select_group(self, mode, *_):
        self.activate_character()
        names = [] if mode == "detail" else list(CONTROL_LAYOUT) + ["Emotion"]
        if mode != "main":
            names.extend("Detail_" + group for group in DETAIL_GROUPS)
        nodes = [_control_node(n) for n in names if cmds.objExists(_control_node(n))
                 and n in self.picker_buttons and not self.picker_buttons[n].isHidden()]
        if not nodes:
            self.log("Create Animator Rig first.")
            return
        active = self._pick(nodes)
        self.log(("Selected" if active else "Deselected") + " %d facial controls." % len(nodes))

    def select_control(self, name, *_):
        self.activate_character()
        node = _control_node(name)
        if cmds.objExists(node):
            self._pick(node)
            self.log(("Selected " if self.picker_buttons[name].isChecked() else "Deselected ") + node)
        else:
            self.sync_picker()
            self.log("Create Animator Rig first.")
    def pick_csv(self):
        self.activate_character()
        paths = cmds.fileDialog2(fileMode=3, caption="Select iPhone Facial Capture Folder")
        if paths:
            try:
                if self.ffmpeg_edit.text().strip():
                    set_ffmpeg_folder(self.ffmpeg_edit.text().strip())
                capture = find_capture_csv(paths[0])
                source_fps_override = None
                if capture.get("sourceFps") is None:
                    value, accepted = QtWidgets.QInputDialog.getDouble(
                        self, "Source FPS Required",
                        "Capture FPS could not be detected.\n"
                        "Enter the source recording FPS:",
                        30.0, 1.0, 240.0, 3,
                    )
                    if not accepted:
                        self.log("CSV import cancelled. No FPS or keys were changed.")
                        return
                    source_fps_override = value
                self.log("Importing CSV and creating controller keys... Please wait.")
                QtWidgets.QApplication.processEvents()
                if not ACTIVE_NAMESPACE:
                    save_eye_rig_settings(self.eye_setup_from_ui())
                result = import_capture_folder(
                    paths[0], start_frame=1.0,
                    source_fps_override=source_fps_override)
                self.timing_status.setText(
                    "Capture FPS: %.3g (%s)  |  Maya FPS restored: %.3g"
                    % (result["sourceFps"], result["sourceFpsDetectedFrom"],
                       result["restoredMayaFps"])
                )
                self.log("CSV baked to controller animation keys.\n%s" % json.dumps(result, indent=2))
            except Exception as error:
                self.log("CSV import failed:\n%s" % error)
    def pick_csv_to_mesh(self):
        self.activate_character()
        blendshape = self.selected_bs()
        if not blendshape:
            self.log("Find and choose an ARKit BlendShape before importing to Mesh.")
            return
        paths = cmds.fileDialog2(fileMode=3, caption="Select iPhone Facial Capture Folder")
        if not paths:
            return
        try:
            if self.ffmpeg_edit.text().strip():
                set_ffmpeg_folder(self.ffmpeg_edit.text().strip())
            capture = find_capture_csv(paths[0])
            source_fps_override = None
            if capture.get("sourceFps") is None:
                value, accepted = QtWidgets.QInputDialog.getDouble(
                    self, "Source FPS Required",
                    "Capture FPS could not be detected.\nEnter the source recording FPS:",
                    60.0, 1.0, 240.0, 3,
                )
                if not accepted:
                    self.log("Mesh import cancelled. No connections or keys were changed.")
                    return
                source_fps_override = value
            self.log("Resampling CSV to Maya FPS and keying Mesh... Please wait.")
            QtWidgets.QApplication.processEvents()
            result = import_capture_folder_to_mesh(
                paths[0], blendshape, start_frame=1.0,
                source_fps_override=source_fps_override)
            self.timing_status.setText(
                "Capture FPS: %.3g (%s)  |  Maya FPS: %.3g  |  Mesh direct"
                % (result["sourceFps"], result["sourceFpsDetectedFrom"], result["mayaFps"])
            )
            self.log(
                "CSV resampled and baked directly to BlendShape channels.\n"
                "Controller rig and ARKit data nodes were bypassed.\n%s"
                % json.dumps(result, indent=2)
            )
        except Exception as error:
            self.log("CSV to Mesh import failed:\n%s" % error)
    def zero(self):
        self.activate_character()
        result = zero_animator_correction()
        self.log(
            "Animator corrections zeroed. CSV keys unchanged.\n%s"
            % json.dumps(result, indent=2)
        )
    def disconnect(self):
        self.activate_character(); self.log({"disconnected": disconnect_all_blendshapes()})
    def reconnect(self):
        self.activate_character(); self.log({"connected": connect_all_blendshapes()})
    def reload(self):
        self.activate_character()
        try:
            folder_plug = ANIM_NODE + ".captureFolder"
            if not cmds.objExists(folder_plug) or not cmds.getAttr(folder_plug):
                raise RuntimeError("No previous capture folder is stored.")
            result = import_capture_folder(cmds.getAttr(folder_plug), start_frame=1.0)
            self.timing_status.setText(
                "Capture FPS: %.3g (%s)  |  Maya FPS restored: %.3g"
                % (result["sourceFps"], result["sourceFpsDetectedFrom"],
                   result["restoredMayaFps"])
            )
            self.log("CSV re-baked to controller animation keys.\n%s" % json.dumps(result, indent=2))
        except Exception as error:
            self.log("CSV reload failed:\n%s" % error)
    def bake_outputs(self):
        self.activate_character()
        try:
            result = bake_connected_facial_outputs()
            self.log(
                "Facial outputs baked to BlendShapes and eye joints.\n"
                "The baked target channels are now disconnected from the live rig.\n%s"
                % json.dumps(result, indent=2)
            )
        except Exception as error:
            self.log("Bake failed:\n%s" % error)
    def delete_rig(self):
        self.activate_character()
        answer = QtWidgets.QMessageBox.question(
            self, "Delete ARkitForAnimators Rig",
            "Delete the selected character's ARkitForAnimators rig?\n"
            "Controller animation on the rig will also be deleted.",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No,
        )
        if answer != QtWidgets.QMessageBox.Yes:
            return
        try:
            result = delete_generated_rig()
            self.log("ARkitForAnimators rig deleted.\n%s" %
                     json.dumps(result, indent=2))
            self.refresh_characters()
            self.refresh_blendshapes()
        except Exception as error:
            self.log("Delete rig failed:\n%s" % error)
    def diagnostics(self):
        self.activate_character(); self.log(mapping_diagnostics(self.selected_bs()))


def show(docked=False):
    """Show the tool floating by default while keeping it user-dockable."""
    # Repair history visibility on scenes created by older tool versions.
    hide_arkit_history()
    if FacialToolWindow.INSTANCE:
        try: FacialToolWindow.INSTANCE.close(); FacialToolWindow.INSTANCE.deleteLater()
        except RuntimeError: pass
    workspace_control = "ARkitForAnimatorsWorkspaceControl"
    for old_control in (workspace_control, "ARKitAdditiveFacialToolWorkspaceControl"):
        if cmds.workspaceControl(old_control, exists=True):
            cmds.deleteUI(old_control)
    FacialToolWindow.INSTANCE = FacialToolWindow()
    FacialToolWindow.INSTANCE.show(
        dockable=True,
        area="right",
        floating=not docked,
        retain=True,
        allowedArea="all",
    )
    window = FacialToolWindow.INSTANCE
    window.selection_job = cmds.scriptJob(event=["SelectionChanged", window.sync_picker],
                                          parent=workspace_control)
    window.sync_picker()
    if not docked:
        FacialToolWindow.INSTANCE.resize(560, 900)
    # Maya creates/reparents the dock tab asynchronously. Retry after each
    # likely layout pass so the close button also appears after manual docking.
    for delay in (0, 100, 400, 1000):
        QtCore.QTimer.singleShot(delay, _install_dock_tab_close_button)
    FacialToolWindow.INSTANCE.raise_()
    return FacialToolWindow.INSTANCE
