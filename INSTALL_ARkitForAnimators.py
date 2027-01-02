"""Drag this file into a Maya viewport to install ARkitForAnimators."""
from __future__ import annotations

import os


def _install():
    import maya.cmds as cmds
    import maya.mel as mel

    install_dir = os.path.dirname(os.path.abspath(__file__))
    tool_file = os.path.join(install_dir, "arkit_facial_tool.py")
    if not os.path.isfile(tool_file):
        cmds.confirmDialog(
            title="ARkitForAnimators",
            message="arkit_facial_tool.py was not found beside the installer.\n"
                    "Keep the complete tool folder together.",
            button=["OK"], icon="critical",
        )
        return

    shelf_name = "Custom"
    button_label = "ARkitForAnimators v1.2.1"
    command = (
        "import sys, importlib\n"
        "tool_path = %r\n"
        "if tool_path in sys.path: sys.path.remove(tool_path)\n"
        "sys.path.insert(0, tool_path)\n"
        "import arkit_facial_tool\n"
        "importlib.reload(arkit_facial_tool)\n"
        "arkit_facial_tool.show()\n"
    ) % install_dir

    shelf_top = mel.eval("$tmp=$gShelfTopLevel")
    if not cmds.shelfLayout(shelf_name, exists=True):
        cmds.shelfLayout(shelf_name, parent=shelf_top)
    old_labels = (button_label, "ARkitForAnimators v1.2", "ARk4Anm", "ARkitForAnimators v1.3", "ARkitForAnimators", "ARkit For Animators", "ARKit Facial")
    for child in cmds.shelfLayout(shelf_name, query=True, childArray=True) or []:
        if cmds.objectTypeUI(child) == "shelfButton":
            if cmds.shelfButton(child, query=True, label=True) in old_labels:
                cmds.deleteUI(child)
    button = cmds.shelfButton(
        parent=shelf_name,
        label=button_label,
        annotation="ARkitForAnimators 열기 - 청강 융합콘텐츠스쿨 김도형 교수",
        image1="pythonFamily.png",
        style="iconAndTextVertical",
        sourceType="python",
        command=command,
    )
    cmds.saveShelf(shelf_name, cmds.internalVar(userShelfDir=True) + "shelf_" + shelf_name)
    choice = cmds.confirmDialog(
        title="ARkitForAnimators",
        message="Installation complete.\n\n"
                "A button was added to the Custom Shelf.\n"
                "Installed from:\n" + install_dir,
        button=["Open Tool", "Close"], defaultButton="Open Tool",
        cancelButton="Close", dismissString="Close",
    )
    if choice == "Open Tool":
        exec(command, {})
    return button


def onMayaDroppedPythonFile(*_args, **_kwargs):
    """Maya drag-and-drop entry point."""
    return _install()


if __name__ == "__main__":
    _install()
