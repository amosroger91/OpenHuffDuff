"""Geometry: great-circle distances and the ground/skywave path model. Part of kiwitdoa (split out of kiwitdoa.py; kiwitdoa re-exports everything here)."""
import argparse
import glob
import json
import math
import os
import re
import struct
import subprocess
import sys
import time
import urllib.request

import numpy as np

C_KM_S = 299792.458          # speed of light, km/s
R_EARTH = 6371.0             # km
HERE = os.path.dirname(os.path.abspath(__file__))
KIWICLIENT = os.path.join(HERE, 'vendor', 'kiwiclient')
LIST_URL = 'http://rx.linkfanel.net/kiwisdr_com.js'   # mirror of the kiwisdr.com/public list
USER_NAME = 'OpenHuffDuff'



# ----------------------------------------------------------------------------- geometry

def central_angle(lat1, lon1, lat2, lon2):
    """Great-circle angle (radians) between points given in degrees. Broadcasts."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dl = np.radians(np.asarray(lon2) - np.asarray(lon1))
    h = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))


def normalize_latlon(lat, lon):
    """Fold a latitude past a pole back over it (lat 95 -> 85 on the other side), wrap longitude."""
    lat = (lat + 90) % 360 - 90
    if lat > 90:
        lat, lon = 180 - lat, lon + 180
    return float(lat), float((lon + 180) % 360 - 180)


def ground_km(lat1, lon1, lat2, lon2):
    return R_EARTH * central_angle(lat1, lon1, lat2, lon2)


GROUND_WAVE_KM = 250.0


def path_km(ground, model='ground', height=300.0, hop_max=4000.0):
    """Radio path length for a given great-circle ground distance.

    ground: straight along the Earth's surface (ground wave / first-order approximation).
    sky:    n equal ionospheric hops off a mirror at `height` km, n = ceil(ground/hop_max).
    mixed:  ground wave for receivers within GROUND_WAVE_KM of the transmitter, sky wave beyond:
            a receiver right next to a transmitter hears its ground wave, distant ones the skywave.
    """
    ground = np.asarray(ground, dtype=float)
    if model == 'ground':
        return ground
    if model == 'mixed':
        return np.where(ground < GROUND_WAVE_KM, ground, path_km(ground, 'sky', height, hop_max))
    n = np.maximum(1, np.ceil(ground / hop_max))
    theta = ground / (2 * n * R_EARTH)
    rh = R_EARTH + height
    half = np.sqrt(R_EARTH ** 2 + rh ** 2 - 2 * R_EARTH * rh * np.cos(theta))
    return 2 * n * half
