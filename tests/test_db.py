"""The portable database: imports the old files once, stores and finds lines, keeps what a reset removed."""
import json, os, sqlite3, subprocess, sys, tempfile, unittest

from tests.helpers import ROOT


class Database(unittest.TestCase):
    def test_import_and_use(self):
        d = tempfile.mkdtemp(prefix='ohd-db-')
        os.makedirs(os.path.join(d, 'transcripts'))
        with open(os.path.join(d, 'transcripts', '7100kHz.jsonl'), 'w') as f:
            f.write(json.dumps({'t': 100, 'freq': 7100, 'kind': 'voice', 'text': 'hello', 'calls': ['K1ABC']}) + '\n')
        json.dump([{'id': 'x', 'call': 'K1ABC', 'first': 100, 'last': 100, 'count': 1, 'freq': 7100}], open(os.path.join(d, 'logbook.json'), 'w'))
        json.dump({'call': 'W1TST'}, open(os.path.join(d, 'station.json'), 'w'))
        code = r'''
import db, identify, station, logbook, conversation
assert len(identify.transcript(7100, since_s=10**12)) == 1
identify.log_line({"t": 200, "freq": 7100.5, "mode": "lsb", "kind": "voice", "text": "second"})
assert [r["text"] for r in identify.transcript(7100, since_s=10**12)] == ["hello", "second"]
assert station.get()["call"] == "W1TST"
assert len(logbook.entries("", 100)) == 1
n, name = conversation.reset()
assert n == 2 and db.lines_count() == 0 and db.q("SELECT COUNT(*) FROM archive")[0][0] == 1
print("ok")
'''
        env = dict(os.environ, OHD_DATA=d, OHD_DB=os.path.join(d, "o.db")); env.pop("OHD_NO_LOG", None)
        p = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertIn("ok", p.stdout, p.stderr[-1500:])
        self.assertTrue(os.path.isdir(os.path.join(d, 'transcripts.imported')))
        self.assertTrue(os.path.isfile(os.path.join(d, 'logbook.json.imported')))


if __name__ == '__main__':
    unittest.main()
