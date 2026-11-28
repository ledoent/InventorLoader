# Fusion stores lengths in cm: its B-rep streams get scale 10, whatever their header says.
# Run from the addon folder:  freecadcmd tests/test_f3d_scale.py
# With IL_SAMPLES set to a folder holding 'Stepper Motor Through Hole v1.f3d' and '.step' (Ship-SAFE testbed,
# CC-BY-SA-4.0, testbed/CAD/Stepper_Through_Hole) the result is also compared with Fusion's own STEP export.
import os, sys, types, unittest, zipfile, tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
	import ImportGui
except ImportError: # console mode
	sys.modules['ImportGui'] = types.ModuleType('ImportGui')
	sys.modules['ImportGui'].insert = lambda *args, **kwargs: None
import Part, Acis

SAMPLES = os.environ.get('IL_SAMPLES', '')
STEPPER = os.path.join(SAMPLES, 'Stepper Motor Through Hole v1')


def header(prodId, scale):
	return types.SimpleNamespace(prodId = prodId, scale = scale)


class FusionScaleTest(unittest.TestCase):
	def test_fusion_header_scale_is_ignored(self):
		for scale in (20.0, 40.0, 230.0):
			h = header(Acis.FUSION_PRODUCT, scale)
			Acis.setFusionScale(h)
			self.assertEqual(h.scale, 10.0)

	def test_other_products_keep_their_scale(self):
		h = header('Autodesk Translation Framework', 1.0)
		Acis.setFusionScale(h)
		self.assertEqual(h.scale, 1.0)

	@unittest.skipUnless(os.path.exists(STEPPER + '.f3d'), 'set IL_SAMPLES to the Ship-SAFE stepper sample')
	def test_sizes_match_fusions_own_step(self):
		import importerF3D, importerSAT
		from Acis2Step import export
		importerF3D._set_thumbnail = lambda f3d, path: True
		expected = Part.read(STEPPER + '.step').BoundBox
		def size(acis):
			return Part.read(export(acis.name, acis.header, importerSAT.resolveNodes(acis))).BoundBox
		self.assertTrue(importerF3D.read(STEPPER + '.f3d'))
		for acis in importerF3D.smb_files:
			b = size(acis)
			self.assertAlmostEqual(b.XLength, expected.XLength, places=2)
			self.assertAlmostEqual(b.ZLength, expected.ZLength, places=2)
		# the same .smbh stream, opened on its own
		with zipfile.ZipFile(STEPPER + '.f3d') as f3d:
			name = [n for n in f3d.namelist() if n.endswith('.smbh')][0]
			path = os.path.join(tempfile.mkdtemp(), name.split('/')[-1])
			with open(path, 'wb') as smbh:
				smbh.write(f3d.read(name))
		self.assertTrue(importerSAT.readBinary(path))
		self.assertAlmostEqual(size(Acis.getReader()).ZLength, expected.ZLength, places=2)


def run():
	'''freecadcmd runs this file without making it __main__, so collect the tests explicitly.'''
	return unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(FusionScaleTest))

run()
