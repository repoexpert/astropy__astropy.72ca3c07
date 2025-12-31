# Licensed under a 3-clause BSD style license - see LICENSE.rst
# This module implements the base NDData class.


import numpy as np
from copy import deepcopy

from .nddata_base import NDDataBase
from .nduncertainty import NDUncertainty, UnknownUncertainty
from astropy import log
from astropy.units import Unit, Quantity
from astropy.utils.metadata import MetaData
from astropy.wcs.wcsapi import (BaseLowLevelWCS, BaseHighLevelWCS,
                                SlicedLowLevelWCS, HighLevelWCSWrapper)

__all__ = ['NDData']

_meta_doc = """`dict`-like : Additional meta information about the dataset."""


class NDData(object):
    """
    A container for gridded data and associated metadata.

    This class is intended to be the base for all gridded data in Astropy.

    Parameters
    ----------
    data : `~numpy.ndarray`
        The data.

    error : `~numpy.ndarray`, optional
        The uncertainty in the data.

    mask : `~numpy.ndarray`, optional
        Masking of the data; Should be False/0 (or the empty string) where the
        data is *valid*.  All other values indicate that the value should be
        masked. Must be a shape that can be broadcast onto `data`.

    wcs : undefined, optional
        WCS-object containing the world coordinate system for the data.

    meta : `dict`, optional
        A dictionary of metadata.

    units : `str` or `~astropy.units.Unit`, optional
        The units of the data.

    copy : `bool`, optional
        If True, the data and error arrays are copied. If False,
        it will be referenced if possible (see `numpy.array` :attr:`copy`
        argument for details).

    validate : bool, optional
        If False, no type or shape-checking or array conversion will occur.
        Note that if `validate` is False, :attr:`copy` will be ignored.

    Raises
    ------
    ValueError
        If the `error` or `mask` arrays do not have the same shape as
        the `data` array.

    Notes
    -----
    This class is intended to be used as a container, and not for computation.
    The data can be accessed through the `data` attribute.  For a more
    functional class, see `~astropy.nddata.nddata_base.NDDataBase`.

    For example, to display the data with `matplotlib.pyplot.imshow`::

        >>> from astropy.nddata.nddata import NDData
        >>> import matplotlib.pyplot as plt
        >>> x = NDData([[1,2,3], [4,5,6]])
        >>> plt.imshow(x)
    """
    def __init__(self, data, error=None, mask=None, wcs=None, meta=None,
                 units=None, copy=True, validate=True):
        if validate:
            self.data = np.array(data, subok=True, copy=copy)

            if error is None:
                self.error = None
            else:
                self.error = np.array(error, subok=True, copy=copy)

            if mask is None:
                self.mask = None
            else:
                self.mask = np.array(mask, subok=True, copy=copy)

            self._validate_mask_and_error()

            self.wcs = wcs
            self.units = units
            if meta is None:
                self.meta = {}
            else:
                self.meta = dict(meta)  # makes a *copy* of the passed-in meta
        else:
            self.data = data
            self.error = error
            self.mask = mask
            self.wcs = wcs
            self.meta = meta
            self.units = units

    def _validate_mask_and_error(self):
        """
        Raises ValueError if they don't match (using ~numpy.broadcast)
        """

        try:
            if self.mask is not None:
                np.broadcast(self.data, self.mask)
            maskmatch = True
        except ValueError:
            maskmatch = False

        try:
            if self.error is not None:
                np.broadcast(self.data, self.error)
            errmatch = True
        except ValueError:
            errmatch = False

        if not errmatch and not maskmatch:
            raise ValueError('NDData error and mask do not match data')
        elif not errmatch:
            raise ValueError('NDData error does not match data')
        elif not maskmatch:
            raise ValueError('NDData mask does not match data')

    @property
    def boolmask(self):
        """
        The mask as a boolean array (or None if the mask is None).

        This mask is True where the data is *valid*, and False where the data
        should be *masked*.  This is the opposite of the convention used for
        `mask`, but allows simple retrieval of the unmasked data points as
        ``ndd.data[ndd.boolmask]``.
        """
        if self.mask is None:
            return None
        else:
            dtchar = self.mask.dtype.char
            if dtchar == 'U':
                return self.mask == u''
            elif dtchar == 'S':
                return self.mask == b''
            else:
                return ~self.mask.astype(bool)

    @property
    def shape(self):
        """
        The shape of the data.
        """
        return self.data.shape

    def __str__(self):
        return str(self.data)

    def __repr__(self):
        prefix = self.__class__.__name__ + '('
        body = np.array2string(self.data, separator=', ', prefix=prefix)
        return ''.join([prefix, body, ')'])