from pathlib import Path
project_root = Path(SPECPATH).resolve()
a = Analysis([str(project_root / 'main.py')], pathex=[str(project_root)], binaries=[], datas=[(str(project_root / 'assets' / 'app.ico'), 'assets'), (str(project_root / 'assets' / 'logo.png'), 'assets')], hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False, optimize=0)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='BatchRenamer', debug=False, bootloader_ignore_signals=False, strip=False, upx=False, console=False, disable_windowed_traceback=False, argv_emulation=False, target_arch=None, codesign_identity=None, entitlements_file=None, icon=str(project_root / 'assets' / 'app.ico'), version=str(project_root / 'packaging' / 'version_info.txt'))
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, upx_exclude=[], name='BatchRenamer')
