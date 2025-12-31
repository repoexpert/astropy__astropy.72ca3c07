# -*- coding: utf-8 -*-
# Licensed under a 3-clause BSD style license - see LICENSE.rst
"""
Contains the transformation functions for getting to "observed" systems from CIRS.
Currently that just means AltAz.
"""

import numpy as np
import erfa

from astropy import units as u
from astropy.coordinates.baseframe import frame_transform_graph
from astropy.coordinates.transformations import FunctionTransformWithFiniteDifference, FunctionTransform
from astropy.coordinates.representation import (SphericalRepresentation,
                                                UnitSphericalRepresentation)

from .cirs import CIRS
from .altaz import AltAz
from .utils import PIOVER2
from ..erfa_astrom import erfa_astrom


@frame_transform_graph.transform(FunctionTransformWithFiniteDifference, CIRS, AltAz)
def cirs_to_altaz(cirs_coo, altaz_frame):
    if (np.any(altaz_frame.location != cirs_coo.location) or
            np.any(cirs_coo.obstime != altaz_frame.obstime)):
        cirs_coo = cirs_coo.transform_to(CIRS(obstime=altaz_frame.obstime,
                                              location=altaz_frame.location))

    # We used to do "astrometric" corrections here, but these are no longer necesssary
    # CIRS has proper topocentric behaviour
    usrepr = cirs_coo.represent_as(UnitSphericalRepresentation)
    cirs_ra = usrepr.lon.to(u.radian).value
    cirs_dec = usrepr.lat.to(u.radian).value

    # first set up the astrometry context for CIRS<->AltAz
    astrom = erfa_astrom.get().apio(altaz_frame)
    az, zen, ha, obs_dec, obs_ra = erfa.atioq(cirs_ra, cirs_dec, astrom)

    dat = cirs_coo.data
    if dat.get_name() == 'unitspherical'  or dat.to_cartesian().x.unit == u.one:
        rep = UnitSphericalRepresentation(lat=u.Quantity(PIOVER2 - zen, u.radian, copy=False),
                                          lon=u.Quantity(az, u.radian, copy=False),
                                          copy=False)
    else:
        # since we've transformed to CIRS at the observatory location, just use CIRS distance
        rep = SphericalRepresentation(lat=u.Quantity(PIOVER2 - zen, u.radian, copy=False),
                                      lon=u.Quantity(az, u.radian, copy=False),
                                      distance=cirs_coo.distance,
                                      copy=False)
    return altaz_frame.realize_frame(rep)


@frame_transform_graph.transform(FunctionTransformWithFiniteDifference, AltAz, CIRS)
def altaz_to_cirs(altaz_coo, cirs_frame):
    usrepr = altaz_coo.represent_as(UnitSphericalRepresentation)
    az = usrepr.lon.to_value(u.radian)
    zen = PIOVER2 - usrepr.lat.to_value(u.radian)

    # first set up the astrometry context for ICRS<->CIRS at the altaz_coo time
    astrom = erfa_astrom.get().apio(altaz_coo)

    # the 'A' indicates zen/az inputs
    cirs_ra, cirs_dec = erfa.atoiq('A', az, zen, astrom) * u.radian
    if isinstance(altaz_coo.data, UnitSphericalRepresentation):
        distance = None
    else:
        locitrs = altaz_coo.location.get_itrs(altaz_coo.obstime)

        # To compute the distance in a way that is reversible with cirs_to_altaz
        # we use basic trigonometry.  The altaz_coo's distance ("d") is one leg
        # of a triangle, and the earth center -> EarthLocation distance ("r")
        # is a neighboring leg.  We can also easily get the angle between the
        # earth center->target (calculated above by apio13), and
        # earth center->EarthLocation vectors.  This is a Side-Side-Angle
        # situation, and the formula below is the trig formula to solve for
        # the remaining side

        ucirs = cirs_frame.realize_frame(UnitSphericalRepresentation(lon=cirs_ra, lat=cirs_dec))
        delta = ucirs.separation(locitrs)
        r = locitrs.spherical.distance
        d = altaz_coo.distance

        sindoverd = np.sin(delta) / d
        distance = np.sin(delta + np.arcsin(r*sindoverd))/sindoverd

    #the final transform may be a no-op if the obstimes are the same
    return CIRS(ra=cirs_ra, dec=cirs_dec, distance=distance,
                obstime=altaz_coo.obstime).transform_to(cirs_frame)


@frame_transform_graph.transform(FunctionTransform, AltAz, AltAz)
def altaz_to_altaz(from_coo, to_frame):
    # for now we just implement this through CIRS to make sure we get everything
    # covered
    return from_coo.transform_to(CIRS()).transform_to(to_frame)