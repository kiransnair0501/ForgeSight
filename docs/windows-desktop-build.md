# Windows Desktop Build

ForgeSight can be packaged as a Windows x64 folder containing `ForgeSight.exe`, its Python runtime and libraries, and the compiled React frontend. The executable starts a loopback-only FastAPI service and opens the workspace in the default browser; it does not expose the API to the local network.

## Build

From the project root in PowerShell, install the normal backend and frontend dependencies first, then run:

```powershell
.\desktop\build-windows.ps1
```

The script builds the frontend for same-origin API requests, installs the pinned PyInstaller build dependency into `backend\.venv` when needed, and writes:

```text
artifacts\windows\ForgeSight\ForgeSight.exe
```

The executable depends on the neighboring files in that folder. Move or distribute the entire `ForgeSight` directory, not the `.exe` by itself. The build script supports `-Clean` to remove and recreate only its output folder.

## Run

Launch `ForgeSight.exe`. Keep its console window open while using the browser workspace; `Ctrl+C` stops the local service. Drawings and the SQLite database are stored under `%LOCALAPPDATA%\ForgeSight` by default. Set `FORGESIGHT_DATA_DIR` before launch to use a different writable folder.

The Windows build includes RapidOCR's default ONNX model weights, so its first analysis can run offline. Uploads, processed pages, and saved OCR review data remain local to the configured ForgeSight data directory. One analysis runs at a time. The toolbar reports page progress and lets you stop after the current page-sized step. To adjust the default two-thread cap for per-operation OpenCV and ONNX CPU work, set `FORGESIGHT_COMPUTE_THREADS` before launch.

## Scope

The executable packages the same OCR and geometry candidate pipeline as the web app; it does not increase recognition accuracy or reconstruct CAD. OCR values and geometric detections remain review candidates. See [module-03-drawing-analysis.md](module-03-drawing-analysis.md) for the labeled-drawing evaluation and accuracy boundaries.
