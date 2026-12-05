# Third-party software inside the packaged app

The source code of this project is MIT licensed (see `LICENSE`). The packaged
Windows app also carries the following software, unchanged, so that it runs
without a Python installation. Each stays under its own licence.

| Component | Used for | Licence | Home |
|---|---|---|---|
| Python runtime and standard library | running the program | Python Software Foundation License | <https://www.python.org/> |
| NumPy | arithmetic on camera frames | BSD 3-Clause (bundled libraries: see NumPy's `LICENSES_bundled`) | <https://numpy.org/> |
| OpenCV (`opencv-python`) | reading the camera, image processing | Apache License 2.0 | <https://opencv.org/> |
| FFmpeg libraries inside `opencv-python` (`opencv_videoio_ffmpeg*.dll`) | video file reading and writing | LGPL 2.1 or later; the DLL is a separate file and can be replaced | <https://ffmpeg.org/> |
| Tcl/Tk | the launcher window | Tcl/Tk licence (BSD style) | <https://www.tcl-lang.org/> |
| PyInstaller bootloader | starting the packaged program | GPL 2.0 or later with the PyInstaller exception that allows distributing packaged programs under any licence | <https://pyinstaller.org/> |
| Microsoft Visual C++ runtime DLLs | required by the above | Microsoft redistributable terms | |

The exact versions are the ones installed on the PC that built the package; the
package's `_internal` folder contains each component's own licence files where the
component ships them. Full licence texts are at the links above.
