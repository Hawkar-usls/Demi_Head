import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from test_flow_i0_wave import summary, state
import nexus_habitat_v2_4 as nexus
import flow_i0_nexus as bridge

class NexusFlowTests(unittest.TestCase):
    def test_existing_route(self):
        s=summary(); r,e=nexus.build_measurement_route(s)
        p=bridge.project(s,r,e,state(),[])
        self.assertEqual(p["decision"]["action"],"PROBE")
        self.assertFalse(p["decision"]["execution_permitted"])
        e["control"]["external_effect_permitted"]=True
        with self.assertRaises(ValueError): bridge.project(s,r,e,state(),[])
