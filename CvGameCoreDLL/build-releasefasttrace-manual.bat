@echo off
setlocal

set MNAI_TARGET=ReleaseFastTrace
set MNAI_EXTRA_DEFINES=/DMNAI_AUTOVERIFY_AUTO_END_TURN /DMNAI_AUTOVERIFY_TURN_CSV /DMNAI_RELEASE_TRACE

call build-releasefast-manual.bat
