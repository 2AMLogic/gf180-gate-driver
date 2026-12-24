"""GF180 single-finger MOS mismatch model used by the UVLO reference study."""

from math import sqrt


# sm141064.ngspice, .lib fets_mm: par_vth [V um], par_k [um], par_l / par_w [um].
PELGROM = {
    "nfet_06v0": (0.01155, 0.0, 0.4, -0.5),
    "pfet_06v0": (0.01051, 0.00517, 0.3, -0.4),
}


def model_sigma(model, length, width, term):
    """Threshold (delvto) or fractional mobility (mulu0) sigma for L/W in µm, par=nf=1."""
    vth, beta, dl, dw = PELGROM[model]
    factor = 0.7071 / sqrt((length - dl) * (width - dw))
    return (vth if term == "delvto" else beta) * factor
