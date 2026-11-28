# Unit tests for the ASM helix and thread-flank geometry (Acis.Helix, SurfaceSpline 'helix_spl_line').
# Run from the addon folder:  freecadcmd tests/test_helix.py
import os, shutil, sys, unittest
from math import pi, cos, sin

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import types
try:
	import ImportGui
except ImportError: # console mode
	sys.modules['ImportGui'] = types.ModuleType('ImportGui')
	sys.modules['ImportGui'].insert = lambda *args, **kwargs: None
import FreeCAD
from FreeCAD import Vector as VEC
import Acis


def make_helix(center=VEC(10, 20, 30), axis=VEC(1, 0, 0), radius=14.2875, pitch=-3.6286, t0=14.5754, t1=303.0993, apex=0.0, right=True):
	h = Acis.Helix()
	axis = VEC(axis).normalize()
	major = VEC(0, radius, 0) if (abs(axis.x) > 0.5) else VEC(radius, 0, 0)
	minor = axis.cross(major) if right else major.cross(axis)
	h.posCenter, h.dirMajor, h.dirMinor, h.dirPitch, h.facApex, h.vecAxis = VEC(center), major, minor, axis * pitch, apex, axis
	h.radAngles = Acis.Interval(Acis.Range('F', t0), Acis.Range('F', t1))
	return h


def asm_point(h, t):
	q = t / (2 * pi)
	return h.posCenter + (h.dirMajor * cos(t) + h.dirMinor * sin(t)) * (1 + h.facApex * q) + h.dirPitch * q


class HelixTest(unittest.TestCase):
	def test_evaluate_matches_asm_formula_with_absolute_angle(self):
		h = make_helix()
		for t in (14.5754, 100.0, 303.0993):
			self.assertLess((h.evaluate(t)[0] - asm_point(h, t)).Length, 1e-9)

	def test_derivatives(self):
		h = make_helix(apex=0.15)
		e = 1e-5
		for t in (1.0, 20.0):
			for k in range(3):
				numeric = (h.evaluate(t + e)[k] - h.evaluate(t - e)[k]) * (1 / (2 * e))
				self.assertLess((numeric - h.evaluate(t)[k + 1]).Length, 1e-4 * max(1.0, numeric.Length))

	def test_bspline_ends_on_the_curve_and_stays_within_tolerance(self):
		for kw in ({}, {'axis': VEC(0, 0, 1), 'right': False}, {'t0': -288.524, 't1': 0.0}, {'apex': 0.15, 't1': 40.0}, {'radius': 500.0, 't1': 80.0}):
			h = make_helix(**kw)
			bsc = h.build().Curve
			t0, t1 = h.radAngles.getLowerLimit(), h.radAngles.getUpperLimit()
			self.assertLess((bsc.value(t0) - asm_point(h, t0)).Length, 1e-9, kw)
			self.assertLess((bsc.value(t1) - asm_point(h, t1)).Length, 1e-9, kw)
			worst = max((bsc.value(t0 + (t1 - t0) * i / 997.0) - asm_point(h, t0 + (t1 - t0) * i / 997.0)).Length for i in range(998))
			self.assertLess(worst, Acis.HELIX_TOLERANCE * max(h.dirMajor.Length, 1.0) * 2, kw)
			self.assertEqual(bsc.Degree, 7)

	def test_knots_on_a_fixed_grid(self):
		'''Interior knots are multiples of 2pi/spans whatever the range, so curves of one helix family share knots.'''
		h = 2 * pi / 6
		for t0, t1 in ((1.0, 50.0), (3.0, 49.0)):
			bsc = Acis.buildHermiteBSpline(make_helix().evaluate, t0, t1, 6)
			for k in bsc.getKnots()[1:-1]:
				self.assertAlmostEqual(k / h, round(k / h), places=9)


class ThreadFlankTest(unittest.TestCase):
	def flank(self, x=0.6966793693904739, z=-0.5, u1=0.214398, scale=10.0):
		s = Acis.SurfaceSpline()
		s.path = Acis.CurveInt(subtype='helix_int_cur')
		s.path.helix = make_helix(radius=12.4308, t0=0.0, t1=60.0)
		s.direction = VEC(x, 0.0, z)
		s.rangeLine = Acis.Interval(Acis.Range('F', 0.0), Acis.Range('F', u1))
		s.rangeHelix = Acis.Interval(Acis.Range('F', 0.0), Acis.Range('F', 60.0))
		self._getScale = Acis.getScale
		Acis.getScale = lambda: scale
		return s

	def tearDown(self):
		if hasattr(self, '_getScale'):
			Acis.getScale = self._getScale

	def exact(self, s, u, t, scale=10.0):
		h = s.path.helix
		line = (h.dirMajor * cos(t) + h.dirMinor * sin(t)) * s.direction.x + h.vecAxis * (s.direction.z * scale)
		return asm_point(h, t) + line * u

	def test_surface_is_exact_along_the_line_and_close_along_the_helix(self):
		s = self.flank()
		bss = s.buildHelixLine()
		self.assertEqual((bss.UDegree, bss.VDegree), (1, 7))
		for u in (0.0, 0.1, 0.214398):
			for t in (0.0, 13.3, 60.0):
				self.assertLess((bss.value(u, t) - self.exact(s, u, t)).Length, 1e-4, (u, t))

	def test_parameter_inverts_the_surface(self):
		s = self.flank()
		for u, t in ((0.0, 0.0), (0.05, 7.7), (0.214398, 59.0)):
			uv = s.getHelixLineParameter(self.exact(s, u, t))
			self.assertAlmostEqual(uv[0], u, places=9)
			self.assertAlmostEqual(uv[1], t, places=9)

	def test_parameter_declines_unsupported_flanks(self):
		self.assertIsNone(self.flank(x=0.0).getHelixLineParameter(VEC(0, 0, 0)))


class StepWriterTest(unittest.TestCase):
	def test_small_numbers_use_step_notation(self):
		import Acis2Step
		for d in (5e-5, 7e-5, 9.99e-5):
			text = Acis2Step._dbl2str(d)
			self.assertTrue(('.' in text) and ('E' in text), text)

	def test_only_intcurves_have_a_written_bspline(self):
		import Acis2Step
		self.assertIsNone(Acis2Step._getCurveAsWritten(Acis.CurveStraight()))


class CoilTest(unittest.TestCase):
	'''tests/data/coil.sat: an Inventor coil (from Demo-Status/Demo-Status-0.6_ipt): a pipe along a helix, two end caps.'''
	def test_step_keeps_the_pipe_and_reports_the_helix(self):
		import Part, Acis2Step, importerSAT
		errors = []
		printError, FreeCAD.Console.PrintError = FreeCAD.Console.PrintError, lambda msg: errors.append(msg)
		data = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
		try:
			importerSAT.readText(os.path.join(data, 'coil.sat'))
			reader = Acis.getReader()
			shape = Part.read(Acis2Step.export(reader.name, reader.header, importerSAT.resolveNodes(reader)))
		finally:
			FreeCAD.Console.PrintError = printError
			shutil.rmtree(os.path.join(data, 'coil_sat'), True) # debug dumps, where the importer writes them next to the file
		self.assertIn('BSplineSurface', [type(face.Surface).__name__ for face in shape.Faces]) # the pipe
		# Inventor's helix data seems to be stored at another scale: the helix misses its vertices, which is reported
		self.assertTrue(any('misses its vertices' in e for e in errors))


def run():
	'''freecadcmd runs this file without making it __main__, so collect the tests explicitly.'''
	suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (HelixTest, ThreadFlankTest, StepWriterTest, CoilTest))
	return unittest.TextTestRunner(verbosity=2).run(suite)

run()
