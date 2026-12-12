# JARVIS SolidWorks local agent (Windows)

This agent runs on the Windows PC that has SolidWorks installed. It is separate from Streamlit Cloud because a cloud container cannot directly operate desktop SolidWorks.

## Setup

1. Install a supported SolidWorks version and configure a default Part template.
2. Install Python 3.10+ (64-bit, matching the SolidWorks COM environment).
3. In PowerShell:

```powershell
py -m pip install -r jarvis/cad_agent/requirements-windows.txt
$env:JARVIS_CAD_TOKEN = "replace-with-a-long-random-secret-at-least-24-characters"
py jarvis/cad_agent/solidworks_agent.py
```

4. The service listens only on `127.0.0.1:8765`.
5. It currently creates a confirmed rectangular sketch-and-extrude part and saves it under `Documents/JARVIS_CAD_OUTPUT`.

## API

`GET http://127.0.0.1:8765/health`

`POST http://127.0.0.1:8765/create-block` with header `Authorization: Bearer <JARVIS_CAD_TOKEN>` and JSON body:

```json
{
  "name": "Mounting_Block",
  "length_mm": 80,
  "width_mm": 50,
  "height_mm": 12,
  "confirm": true
}
```

The agent validates dimensions, sanitizes the filename, restricts output to its own folder, and requires explicit confirmation. It does not accept arbitrary macro code or arbitrary file paths.

## Important

- First prototype only: one extruded block, not a full feature-tree/assembly automation system.
- Test with non-critical parts first. The SolidWorks API and default templates vary by version/configuration.
- Do not bind this server to a public interface or expose port 8765 directly to the internet.
- The cloud Streamlit app cannot reach your PC's loopback address. Direct use is available when Streamlit runs on the same PC; remote cloud-to-PC operation needs a separately secured outbound agent/tunnel design.
