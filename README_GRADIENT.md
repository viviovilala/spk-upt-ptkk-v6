# SPK UPT PTKK V6 — Gradient UI

Extract to a fresh folder. Local test: `py -3 -m unittest discover -s tests -v`. Run: `$env:SPK_PORT="8064"; py -3 app.py --open`.

Windows PowerShell 5.1 deployment: `powershell -NoProfile -ExecutionPolicy Bypass -File ".\DEPLOY_V6.ps1"`. Existing project only. Use the existing Neon connection string privately when prompted. Staged build, dry-run and migration checks are not optional. Verify runtime before PROMOTE. Never push the root ZIP or data directory to GitHub. Only the reviewed `vercel-app` directory may be uploaded.

See `audit/GRADIENT_UI.md` for changes and limitations.
