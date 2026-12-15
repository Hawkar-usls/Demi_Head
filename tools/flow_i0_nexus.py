"""Demi_Head NEXUS v2.4 -> FLOW candidate; no dispatch."""
import nexus_habitat_v2_4 as nexus
from flow_i0_wave import build_packet

def project(summary, receipt, envelope, state, history):
    if not nexus.verify_measurement_route(envelope, summary, receipt):
        raise ValueError("NEXUS measurement route replay failed")
    return build_packet(summary, receipt, state, history)
