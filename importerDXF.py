# -*- coding: utf-8 -*-

import io, os, FreeCAD

from importerUtils import setDumpFolder, getDumpFolder, chooseImportStrategyAcis, STRATEGY_SAT, STRATEGY_STEP, STRATEGY_NATIVE, logWarning
from importerSAT   import dumpSat, importModel, convertModel
from Acis          import setReader, AcisReader
from ezdxf         import readfile
from ezdxf.entities.acis import Solid3d

_3dSolids = []

def _getSatFileName(name):
	return  os.path.join(getDumpFolder(), "%s.sat" %(name))

def __is_binary__(entry):
	return hasattr(entry, 'sab') and len(getattr(entry, 'sab'))>0

def __is_text__(entry):
	return hasattr(entry, 'sat') and len(getattr(entry, 'sat'))>0

def __read_binary__(sab, name, matrix):
	global _3dSolids
	stream = io.BytesIO(sab)
	reader = AcisReader(stream)
	if (reader.readBinary()):
		reader.name = name
		reader.matrix = matrix
		_3dSolids.append(reader)

def __read_text__(sat, name, matrix):
	global _3dSolids
	stream = io.StringIO('\n'.join(sat))
	reader = AcisReader(stream)
	if (reader.readText()):
		reader.name = name
		reader.matrix = matrix
		_3dSolids.append(reader)

def _entities(doc, entities, matrix = None, depth = 0):
	'''The model space entities, and those of the blocks its INSERTs reference, with the block-to-world
	transformation for each (None for the model space itself). AutoCAD often keeps all solids in a block.'''
	from ezdxf.math import Matrix44
	for entry in entities:
		if ((entry.dxftype() == 'INSERT') and (depth < 16) and (entry.dxf.name in doc.blocks)):
			m = entry.matrix44() if (matrix is None) else Matrix44.chain(entry.matrix44(), matrix)
			for sub in _entities(doc, doc.blocks[entry.dxf.name], m, depth + 1):
				yield sub
		else:
			yield entry, matrix

def _placementMatrix(matrix):
	'''ezdxf matrices map row vectors, FreeCAD matrices column vectors.'''
	ux, uy, uz, o = matrix.ux, matrix.uy, matrix.uz, matrix.origin
	return FreeCAD.Matrix(ux.x, uy.x, uz.x, o.x, ux.y, uy.y, uz.y, o.y, ux.z, uy.z, uz.z, o.z, 0, 0, 0, 1)

def read(filename):
	global _3dSolids

	_3dSolids = []
	name      = os.path.basename(os.path.splitext(filename)[0])
	i         = 0

	setDumpFolder(filename)
	doc = readfile(filename)
	for entry, matrix in _entities(doc, doc.modelspace()):
		if (__is_binary__(entry)):
			__read_binary__(entry.sab, '%s_%d' %(name, i), matrix)
			i += 1
		elif (__is_text__(entry)):
			__read_text__(entry.sat, '%s_%d' %(name, i), matrix)
			i += 1
	if (not _3dSolids):
		logWarning(u"No 3D solids (3DSOLID, BODY, REGION) found in the model space of '%s' or in its block references.", filename)
	return len(_3dSolids) > 0

def create3dModel(group, doc):
	global _3dSolids

	strategy = chooseImportStrategyAcis()
	for reader in _3dSolids:
		setReader(reader)
		before = set(o.Name for o in doc.Objects)
		if (strategy in (STRATEGY_SAT, STRATEGY_NATIVE)):
			importModel(group)
		elif (strategy == STRATEGY_STEP):
			convertModel(group, doc.Name)
		if (reader.matrix is not None): # the solid came from a block: put it where the INSERT puts it
			placement = FreeCAD.Placement(_placementMatrix(reader.matrix))
			new = [o for o in doc.Objects if o.Name not in before]
			for obj in new:
				if (hasattr(obj, 'Placement') and not any(p in new for p in obj.InList)):
					obj.Placement = placement.multiply(obj.Placement)
		satFile = _getSatFileName(reader.name)
		if (not os.path.exists(satFile)):
			dumpSat(satFile, reader, False)
		setReader(None)
	return
