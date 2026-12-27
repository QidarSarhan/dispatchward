"""Run every test file in this folder."""
import pathlib, sys, unittest
here = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(here))
r = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover(str(here), "test_*.py")); sys.exit(not r.wasSuccessful())
