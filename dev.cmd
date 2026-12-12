@echo off
rem .\dev = run the app locally, .\dev --test = all tests, .\dev --copy-prod = refresh local data
uv run --project "%~dp0backend" python "%~dp0scripts\dev_local.py" %*
