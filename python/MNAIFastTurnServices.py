"""Exact Python turn-loop accelerators backed by narrow DLL services."""

from CvPythonExtensions import *
import CustomFunctions
import Blizzards


def _doHellTerrainCpp(self):
	CyMap().mnaiDoHellTerrain()


def _doBlizzardTurnCpp(self):
	CyMap().mnaiDoBlizzardTurn()


try:
	_serviceAvailable = hasattr(CyMap(), 'mnaiDoHellTerrain')
except:
	_serviceAvailable = False

if _serviceAvailable:
	CustomFunctions.CustomFunctions.doHellTerrain = _doHellTerrainCpp

try:
	_blizzardServiceAvailable = hasattr(CyMap(), 'mnaiDoBlizzardTurn')
except:
	_blizzardServiceAvailable = False

if _blizzardServiceAvailable:
	Blizzards.Blizzards.doBlizzardTurn = _doBlizzardTurnCpp
