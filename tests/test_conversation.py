import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import conversation as C


class Speakers(unittest.TestCase):
    def test_strength_pitch_and_self_ids(self):
        L = [dict(t=1, text='CQ CQ this is W1ABC calling', calls=['W1ABC'], rssi=-80, f0=120),
             dict(t=2, text='W1ABC this is K2XYZ, good signal', calls=['W1ABC', 'K2XYZ'], rssi=-95, f0=180),
             dict(t=3, text='Thanks, nice to hear you, over', calls=[], rssi=-81, f0=118),
             dict(t=4, text='Roger, the weather here is rain', calls=[], rssi=-94, f0=185),
             dict(t=5, text='I can hear you both', calls=[], rssi=-80, f0=210),
             dict(t=6, text='a line from before strength was saved', calls=[])]
        people, lines = C.speakers(dict(lines=L))
        self.assertEqual([l['who'] for l in lines], ['W1ABC', 'K2XYZ', 'W1ABC', 'K2XYZ', 'Person 1', 'Unknown speaker'])
        self.assertEqual(len(people), 3)

    def test_named_retroactively_when_called(self):
        L = [dict(t=1, text='Good evening, the band sounds good', calls=[], rssi=-80, f0=120),
             dict(t=2, text='W1ABC this is K2XYZ, five nine', calls=['W1ABC', 'K2XYZ'], rssi=-95, f0=180),
             dict(t=3, text='Thanks, nice to hear you', calls=[], rssi=-81, f0=118)]
        people, lines = C.speakers(dict(lines=L))
        self.assertEqual([l['who'] for l in lines], ['W1ABC', 'K2XYZ', 'W1ABC'])
        self.assertEqual(people[0]['named'], 'called by K2XYZ')

    def test_own_call_at_end_of_over(self):
        self.assertEqual(C._own_calls('Good copy, back to you, VE3ABC', ['VE3ABC']), ['VE3ABC'])
        self.assertEqual(C._own_calls('VE3ABC you are five nine', ['VE3ABC']), [])


if __name__ == '__main__':
    unittest.main()
