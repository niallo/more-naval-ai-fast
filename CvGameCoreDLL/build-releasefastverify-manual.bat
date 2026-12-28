@echo off
setlocal

set MNAI_TARGET=ReleaseFastVerify
set MNAI_EXTRA_DEFINES=/DMNAI_AUTOVERIFY_AUTO_END_TURN /DMNAI_AUTOVERIFY_TURN_CSV

call build-releasefast-manual.bat
