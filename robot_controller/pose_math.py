"""Shared finite-vector and pose comparison helpers. No device access."""
import math
import cv2
import numpy as np

def vec(value, n=6):
    a = np.asarray(value, dtype=float)
    if a.shape != (n,) or not np.isfinite(a).all():
        raise ValueError('Invalid vector / missing configuration')
    return a


def angle(a,b):
    ra = cv2.Rodrigues(np.asarray(a)[3:].astype(float))[0]
    rb = cv2.Rodrigues(np.asarray(b)[3:].astype(float))[0]
    return float(np.linalg.norm(cv2.Rodrigues(ra.T @ rb)[0]))


def arrived(p,target):
    return np.linalg.norm(p[:3]-target[:3])<=.002 and angle(p,target)<=math.radians(1)


def inside(p,bounds):
    lo,hi,floor=bounds
    return bool(np.all(p[:3]>=lo) and np.all(p[:3]<=hi) and p[2]>=floor)
