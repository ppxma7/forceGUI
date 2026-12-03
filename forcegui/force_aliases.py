"""
ACCEPTED VARIABLE NAMES   (MATLAB: forceAliases.m)

Every loader looks for these names inside your .mat file. If your file uses
a different name (e.g. 'myforce'), add it to the right list below.
Names are checked in order; the first one found in the file is used.
"""


def force_aliases():
    A = {}
    A["Force"] = ["Force", "FORCE", "force", "Torque", "torque", "F", "ref_signal"]
    A["Target"] = ["Target", "target", "TARGET", "requested", "Desired"]
    A["fs"] = ["SamplingFrequency", "fs", "Fs", "fsamp", "SampleRate"]
    A["Time"] = ["Time", "time", "t", "TimeVector"]
    return A
