from pathlib import Path
import sys
from PyInstaller.utils.hooks import collect_dynamic_libs

root = Path(SPECPATH).parent
sys.path.insert(0, str(root))
from anotai import VERSION

vendor = root / "vendor"
analysis = Analysis([str(root / "launch.py")], pathex=[str(root)],
    binaries=[(str(vendor / "whisper-build/bin/whisper-cli"), "whisper"),
              *collect_dynamic_libs("_sounddevice_data")],
    datas=[(str(root / "ui"), "ui"), (str(root / "anotai/templates.json"), "anotai"),
           (str(root / "LICENSE"), "."), (str(vendor / "whisper.cpp/LICENSE"), "whisper"),
           (str(root / "packaging/Whisper-model-LICENSE.txt"), "models"),
           (str(vendor / "models/ggml-base.bin"), "models")],
    hiddenimports=["webview.platforms.cocoa"], excludes=["tkinter", "PyQt5", "PyQt6", "PySide6"])
pyz = PYZ(analysis.pure)
gui = EXE(pyz, analysis.scripts, [], exclude_binaries=True, name="anotAI", console=False, upx=False)
collection = COLLECT(gui, analysis.binaries, analysis.datas, name="anotAI", upx=False)
bundle = BUNDLE(collection, name="anotAI.app", version=VERSION,
    icon=str(root / "packaging/AppIcon.icns"), bundle_identifier="com.natanmendes.anotai.python",
    info_plist={
        "LSMinimumSystemVersion": "14.0",
        "NSMicrophoneUsageDescription": "O anotAI grava o microfone quando você inicia uma reunião.",
        "NSAudioCaptureUsageDescription": "O anotAI grava o áudio do computador quando você habilita essa fonte.",
    })
