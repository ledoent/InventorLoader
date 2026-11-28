# The DXF importer needs ezdxf; every other format must import without it.
# Run from the addon folder:  freecadcmd tests/test_lazy_dxf.py
import os, sys, types, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
try:
	import ImportGui
except ImportError: # console mode
	sys.modules['ImportGui'] = types.ModuleType('ImportGui')
	sys.modules['ImportGui'].insert = lambda *args, **kwargs: None


class LazyDxfTest(unittest.TestCase):
	def setUp(self):
		names = [n for n in sys.modules if n in ('importerIL', 'importerDXF', 'ezdxf') or n.startswith('ezdxf.')]
		self.saved = dict((n, sys.modules.pop(n)) for n in names)
		sys.modules['ezdxf'] = None # 'import ezdxf' now fails like a missing package

	def tearDown(self):
		for n in ('importerIL', 'importerDXF', 'ezdxf'):
			sys.modules.pop(n, None)
		sys.modules.update(self.saved)

	def test_other_formats_import_without_ezdxf(self):
		import importerIL
		self.assertNotIn('importerDXF', sys.modules)
		self.assertIs(importerIL.read(os.path.join(ROOT, 'Demo-Status', 'Dice.sat')), sys.modules['importerSAT'])

	def test_dxf_reports_the_missing_package(self):
		import importerIL
		errors = []
		logError, importerIL.logError = importerIL.logError, lambda msg, *args: errors.append(msg % args)
		try:
			self.assertIsNone(importerIL.read('drawing.dxf'))
		finally:
			importerIL.logError = logError
		self.assertTrue(any('ezdxf' in e for e in errors), errors)


def run():
	'''freecadcmd runs this file without making it __main__, so collect the tests explicitly.'''
	return unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(LazyDxfTest))

run()
