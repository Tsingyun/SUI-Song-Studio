"""Collect locally installed distribution notices without network calls."""
from importlib.metadata import distribution,PackageNotFoundError
import shutil,sys,subprocess,json
from pathlib import Path

root=Path(sys.argv[1])
dest=root/'licenses'
dest.mkdir(exist_ok=True)
manifest={'python':sys.version}
for name in ('PySide6 PySide6_Addons PySide6_Essentials shiboken6 glcontext moderngl Pillow av psutil '
             'requests numpy PyInstaller certifi charset_normalizer urllib3 idna PyYAML bcrypt cryptography '
             'brotli pyreadline3 cffi opencv-python-headless').split():
    try:d=distribution(name)
    except PackageNotFoundError:continue
    manifest[name]={'version':d.version,'url':d.metadata.get('Home-page') or d.metadata.get('Project-URL')}
    for file in d.files or []:
        if file.name.lower().startswith(('license','notice','copying','lgpl','gpl','apache','bsd','mit.')):
            source=Path(d.locate_file(file))
            if source.is_file() and source.suffix.lower() in ('','.txt','.md','.rst'):
                location=dest/name
                location.mkdir(exist_ok=True)
                shutil.copyfile(source,location/source.name)
tool=Path(shutil.which('ffmpeg'))
shutil.copyfile(tool.parents[1]/'LICENSE',dest/'FFmpeg-LICENSE.txt')
shutil.copyfile(Path(sys.base_prefix)/'LICENSE.txt',dest/'Python-LICENSE.txt')
manifest['ffmpeg']=subprocess.check_output([str(root/'bin/ffmpeg.exe'),'-version'],text=True)
(dest/'versions.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')

