import os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
# tests never touch your real database: they get their own throwaway data folder (inherited by any server
# the tests start). Downloaded reference caches still come from the real data folder.
if 'OHD_DATA' not in os.environ:
    _d = tempfile.mkdtemp(prefix='ohd-test-')
    os.environ['OHD_DATA'] = _d
    os.environ['OHD_DB'] = os.path.join(_d, 'test.db')
