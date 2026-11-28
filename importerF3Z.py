# -*- coding: utf-8 -*-
'''
importerF3Z.py

Opens an Autodesk Fusion archive (*.f3z): an assembly saved together with the designs it
references. Every referenced design is an ordinary .f3d; each is imported through importerF3D
(ACIS -> STEP -> sewn solids) and labelled with its Fusion component name.

Limits: the assembly's own placements, joints and repeated instances live in the root design's
undocumented BulkStream and are not read. Parts appear where they sit in their own design file,
which lines up only when they were modelled in place.
'''

import io
import json
import os
import shutil
import tempfile
import zipfile

import FreeCAD

import Acis
import importerF3D
from importerUtils import getTempFolder



def _extract(filename):
	'''Unpack the archive (any Zstandard entries decoded) into a fresh folder, which the caller removes.
	Returns (folder, [(label, path, is_root)]).'''
	plain = importerF3D._zip_without_zstd(filename)
	out = tempfile.mkdtemp(dir=getTempFolder())
	try:
		with zipfile.ZipFile(plain) as z:
			z.extractall(out)
			designs = sorted(n for n in z.namelist() if n.lower().endswith('.f3d') and ('/' not in n))
	finally:
		if (plain != filename):
			shutil.rmtree(os.path.dirname(plain), True)
	names, root = {}, None
	try:
		with io.open(os.path.join(out, 'Manifest.json'), encoding='utf-8') as fh:   # module-level open() below shadows the builtin
			root = json.load(fh).get('root')
	except Exception:
		pass
	try:
		with io.open(os.path.join(out, 'DesignDescription.json'), encoding='utf-8') as fh:
			desc = json.load(fh)
		for graph in desc['designDescription']['designGraphs']:
			for obj in graph.get('designObjects', []):
				names[obj.get('relativePath')] = obj.get('friendlyName') or obj.get('displayName')
	except Exception:
		pass
	return out, [(names.get(f) or os.path.splitext(f)[0], os.path.join(out, f), f == root) for f in designs]


def insert(filename, docname):
	doc = FreeCAD.getDocument(docname)
	folder, parts = _extract(filename)
	group = doc.addObject('App::DocumentObjectGroup', 'FusionParts')
	group.Label = os.path.splitext(os.path.basename(filename))[0]
	failed = []
	try:
		for label, path, is_root in parts:
			try:
				importerF3D.read(path)
				created = importerF3D.convertModel(docname)
			except ImportError:
				doc.removeObject(group.Name)
				raise # e.g. zstandard missing: the same for every design
			except Exception as e:
				FreeCAD.Console.PrintWarning(u"f3z: %s could not be imported: %s\n" % (label, e))
				failed.append(label)
				continue
			solids = [obj for obj, role in created if (role == 'solid')]
			if (is_root and not any(obj.Shape.Volume > 1e-9 for obj in solids)):
				for obj, role in created:	# the assembly's own sheets/sketch bodies: not parts
					doc.removeObject(obj.Name)
				continue
			for i, obj in enumerate(solids):
				obj.Label = label if (len(solids) == 1) else u"%s_%d" % (label, i + 1)
			for obj, role in created:
				if (role == 'open_faces'):
					obj.Label = label + u"_open_faces"
				group.addObject(obj)
	finally:
		shutil.rmtree(folder, True)
		Acis.releaseMemory() # the last ACIS reader is not needed any more
	doc.recompute()
	if (failed):
		FreeCAD.Console.PrintWarning(u"f3z: not imported: %s\n" % ', '.join(failed))
	FreeCAD.Console.PrintMessage(u"f3z: %d of %d designs imported from %s; assembly placements/joints are not applied\n" % (len(parts) - len(failed), len(parts), os.path.basename(filename)))
	if (FreeCAD.GuiUp):
		import FreeCADGui
		FreeCADGui.SendMsgToActiveView("ViewFit")


def open(filename):
	name = os.path.splitext(os.path.basename(filename))[0]
	doc = FreeCAD.newDocument(name.replace(' ', '_'))
	doc.Label = name
	insert(filename, doc.Name)
