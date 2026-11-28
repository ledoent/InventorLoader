# Tests for the Fusion importer (importerF3D, importerF3Z) that need no Fusion files.
# Run from the addon folder:  freecadcmd tests/test_f3d.py
import os, sys, shutil, tempfile, unittest, zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import FreeCAD, Part
import importerF3D, importerF3Z, importerUtils # no GUI module needed


class SewingTest(unittest.TestCase):
	def setUp(self):
		self.doc = FreeCAD.newDocument('SewingTest')
		self.step = os.path.join(tempfile.mkdtemp(), 'shapes.step')

	def tearDown(self):
		FreeCAD.closeDocument(self.doc.Name)
		shutil.rmtree(os.path.dirname(self.step), True)

	def test_faces_that_close_nothing_are_kept(self):
		box = Part.makeBox(10, 10, 10)
		Part.makeCompound(box.Faces + [Part.makePlane(5, 5, FreeCAD.Vector(30, 0, 0))]).exportStep(self.step)
		importerF3D._label = "O'Brien part"
		created = importerF3D._insert_as_solids(self.step, self.doc.Name)
		self.assertEqual([(obj.Label, role, len(obj.Shape.Faces)) for obj, role in created],
			[("O'Brien part", 'solid', 6), ("O'Brien part_open_faces", 'open_faces', 1)])
		self.assertAlmostEqual(created[0][0].Shape.Volume, 1000.0, places=6)


class ArchiveTest(unittest.TestCase):
	def test_only_the_archives_designs_are_imported(self):
		root = tempfile.mkdtemp()
		try:
			found = []
			for version, designs in (('v1', ['Alpha.f3d', 'Beta.f3d']), ('v2', ['Alpha.f3d'])):
				os.mkdir(os.path.join(root, version))
				archive = os.path.join(root, version, 'assembly.f3z') # same name both times
				with zipfile.ZipFile(archive, 'w') as f3z:
					for name in designs:
						f3z.writestr(name, b'not a design')
				folder, parts = importerF3Z._extract(archive)
				shutil.rmtree(folder)
				found.append([label for label, path, isRoot in parts])
			self.assertEqual(found, [['Alpha', 'Beta'], ['Alpha']])
		finally:
			shutil.rmtree(root, True)


class TempFolderTest(unittest.TestCase):
	def setUp(self):
		self.saved = tempfile.tempdir
		tempfile.tempdir = tempfile.mkdtemp()

	def tearDown(self):
		shutil.rmtree(tempfile.tempdir, True)
		tempfile.tempdir = self.saved

	def test_private_folder(self):
		folder = importerUtils.getTempFolder()
		self.assertTrue(os.path.isdir(folder))
		if (os.name != 'nt'):
			self.assertEqual(os.stat(folder).st_mode & 0o777, 0o700)

	@unittest.skipIf(os.name == 'nt', 'symbolic links need extra rights on Windows')
	def test_symbolic_link_is_refused(self):
		import getpass
		os.symlink(tempfile.mkdtemp(), os.path.join(tempfile.tempdir, u"InventorLoader-%s" % getpass.getuser()))
		self.assertRaises(IOError, importerUtils.getTempFolder)


class ZstandardTest(unittest.TestCase):
	def test_all_frames_are_read(self):
		try:
			import zstandard
		except ImportError:
			self.skipTest('zstandard not installed')
		compressor = zstandard.ZstdCompressor()
		data = compressor.compress(b'a' * 1000) + compressor.compress(b'b' * 1000)
		self.assertEqual(importerF3D._getZstdDecompress()(data), b'a' * 1000 + b'b' * 1000)


def run():
	'''freecadcmd runs this file without making it __main__, so collect the tests explicitly.'''
	suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (SewingTest, ArchiveTest, TempFolderTest, ZstandardTest))
	return unittest.TextTestRunner(verbosity=2).run(suite)

run()
