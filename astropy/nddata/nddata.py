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
    """A Superclass for array-based data in Astropy.

    The key distinction from raw numpy arrays is the presence of additional
    metadata such as uncertainties, a mask, units, flags, and/or a coordinate system.

    Parameters
    -----------
    data : `~numpy.ndarray` or `~astropy.nddata.NDData`
        The actual data contained in this `NDData` object.

    uncertainty : `~astropy.nddata.NDUncertainty`, optional
        Uncertainties on the data.

    mask : `~numpy.ndarray`, optional
        Mask for the data, given as a boolean Numpy array with a shape
        matching that of the data. The values must be ``False`` where the
        data is *valid* and ``True`` when it is not (as for Numpy masked
        arrays).

    flags : `~numpy.ndarray` or `~astropy.nddata.FlagCollection`, optional
        Flags giving information about each pixel. These can be specified
        either as a Numpy array of any type with a shape matching the data,
        or as a `~astropy.nddata.FlagCollection` instance.

    wcs : undefined, optional
        WCS-object containing the world coordinate system for the data.

    meta : `dict`-like object, optional
        Additional meta-information about the dataset. If a `dict` is provided,
        it will be converted to an `~collections.OrderedDict`. The dictionary's
        keys should be strings, and the values should be strings or numbers, in
        order to be serializable.  However, this is not enforced, and the meta
        attribute is not intended to store large, complex objects such as the
        entire FITS header. The meta attribute is for storing a limited set
        of meta-data, such as the exposure time, filter name, etc., that are
        specific to this particular observation. For more general information,
        such as the telescope name, or the PI, this should be stored in the
        meta attribute of the containing `~astropy.io.fits.HDUList`. It is
        recommended to use `astropy.io.fits` to read the data, since this will
        properly parse the FITS header and store it in the `~astropy.io.fits.HDUList`.
        The `meta` attribute of the `NDData` object is then used to store a
        limited set of meta-data that is specific to this particular object.
        e.g., creation date, unique identifier, simulation parameters, exposure
        time, telescope name, etc.

    units : `astropy.units.UnitBase` instance or str, optional
        The units of the data.

    copy : bool, optional
        If True, the array will be *copied* from the provided `data`, otherwise
        it will be referenced if possible (see `numpy.array` :attr:`copy`
        argument for details).

    Raises
    ------
    TypeError
        If the `meta` argument is not `dict`-like.

    Notes
    -----
    `NDData` objects can be sliced, which creates a *new* `NDData` object with a
    *copy* of the sliced data and uncertainty.  The mask is also copied and
e   sliced, and the flags and wcs objects are also sliced if they are sliceable.
    The `meta` and `units` attributes are just copied over to the new object.

    Examples
    --------
    The following shows a simple example of how to create an `NDData` object.

        >>> from astropy.nddata import NDData
        >>> import numpy as np
        >>> x = NDData(np.array([1,2,3]))
        >>> x.data
        array([1, 2, 3])

    `NDData` objects can be sliced:

        >>> from astropy.nddata import NDData
        >>> import numpy as np
        >>> x = NDData(np.array([[1,2,3], [4,5,6]]))
        >>> x.data
        array([[1, 2, 3],
               [4, 5, 6]])
        >>> x[0,1]
        2
        >>> x[1]
        NDData([4, 5, 6])
        >>> x[1].data
        array([4, 5, 6])

    `NDData` objects can be displayed using `matplotlib.pyplot.imshow`:

        >>> from astropy.nddata import NDData
        >>> from matplotlib import pyplot as plt
        >>> x = NDData([[1,2,3], [4,5,6]])
        >>> plt.imshow(x)
    """

    def __init__(self, data, uncertainty=None, mask=None, flags=None, wcs=None,
                 meta=None, units=None, copy=True):

        if isinstance(data, self.__class__):
            self.data = np.array(data.data, subok=True, copy=copy)

            if uncertainty is not None:
                self.uncertainty = uncertainty
            else:
                self.uncertainty = data.uncertainty

            if mask is not None:
                self.mask = mask
            else:
                self.mask = data.mask

            if flags is not None:
                self.flags = flags
            else:
                self.flags = data.flags

            if wcs is not None:
                self.wcs = wcs
            else:
                self.wcs = data.wcs

            if meta is not None:
                self.meta = meta
                log.info("Overwriting NDData's current meta being overwritten with specified meta")

            if units is not None:
                raise ValueError('To convert to different unit please use .to')

        else:
            self.data = np.array(data, subok=True, copy=copy)

            self.uncertainty = uncertainty
            self.mask = mask
            self.flags = flags
            self.wcs = wcs
            self.meta = meta
            self.units = units

    @property
    def mask(self):
        """Mask for the data, given as a boolean Numpy array with a shape
        matching that of the data. The values must be ``False`` where the data
        is *valid* and ``True`` when it is not (as for Numpy masked arrays).
        """
        return self._mask

    @mask.setter
    def mask(self, value):
        if value is not None and value.shape != self.shape:
            raise ValueError("dimensions of mask do not match data")
        self._mask = value

    @property
    def flags(self):
        """Flags giving information about each pixel. These can be specified
        either as a Numpy array of any type with a shape matching the data,
        or as a `~astropy.nddata.FlagCollection` instance.
        """
        return self._flags

    @flags.setter
    def flags(self, value):
        if value is not None:
            if isinstance(value, FlagCollection):
                if value.shape != self.shape:
                    raise ValueError("dimensions of flags do not match data")
            elif value.shape != self.shape:
                raise ValueError("dimensions of flags do not match data")
        self._flags = value

    @property
    def wcs(self):
        """WCS-object containing the world coordinate system for the data.
        """
        return self._wcs

    @wcs.setter
    def wcs(self, value):
        self._wcs = value

    @property
    def meta(self):
        """
        `~collections.OrderedDict` : Additional meta-information about
        the dataset.
        """
        return self._meta

    @meta.setter
    def meta(self, value):
        if value is None:
            self._meta = OrderedDict()
        else:
            try:
                self._meta = OrderedDict(value)
            except ValueError:
                raise TypeError('NDData meta attribute must be dict-like')


    @property
    def units(self):
        return self._units

    @units.setter
    def units(self, value):
        if value is None:
            self._units = None
        else:
            self._units = Unit(value)

    @property
    def shape(self):
        """
        shape of the data.
        """
        return self.data.shape

    @property
    def size(self):
        """
        size of the data.
        """
        return self.data.size

    @property
    def dtype(self):
        """
        `~numpy.dtype` of the data.
        """
        return self.data.dtype

    @property
    def ndim(self):
        """
        number of dimensions of the data
        """
        return self.data.ndim

    def __str__(self):
        return str(self.data)

    def __repr__(self):
        return "{0}({1})".format(self.__class__.__name__, self.data.__repr__())

    def __getitem__(self, item):
        new_data = self.data[item]
        if self.uncertainty is not None:
            new_uncertainty = self.uncertainty[item]
        else:
            new_uncertainty = None
        if self.mask is not None:
            new_mask = self.mask[item]
        else:
            new_mask = None
        if self.flags is not None:
            if isinstance(self.flags, np.ndarray):
                new_flags = self.flags[item]
            elif isinstance(self.flags, FlagCollection):
                new_flags = self.flags[item]
            else:
                new_flags = None
        else:
            new_flags = None
        if self.wcs is not None:
            # WCS slicing is non-trivial, so we have to punt here.
            new_wcs = None
        else:
            new_wcs = None

        return self.__class__(new_data, uncertainty=new_uncertainty, mask=new_mask, flags=new_flags, wcs=new_wcs,
            meta=self.meta, units=self.units, copy=False)

    def _arithmetic(self, operand, propagate_uncertainties, name, operation):
        """
        {name} an `NDData` object with another object.

        Parameters
        ----------
        operand : `NDData` object
            The object to {name} with this `NDData` object.

        propagate_uncertainties : bool
            Whether to propagate uncertainties.

        Returns
        -------
        result : `NDData` object
            The resulting `NDData` object.
        """
        if not isinstance(operand, NDData):
            raise TypeError("operand is not an NDData object")

        if self.uncertainty is None or operand.uncertainty is None:
            if propagate_uncertainties:
                raise ValueError("cannot propagate uncertainties")
            else:
                pass

        if self.wcs != operand.wcs:
            raise ValueError("WCS properties do not match")

        if not (self.units is None and operand.units is None):
            if (self.units is None or operand.units is None
                or not self.units.is_equivalent(operand.units)):
                raise ValueError("operand units do not match")

        if self.shape != operand.shape:
            raise ValueError("operand shapes do not match")

        if self.units is not None:
            operand_data = operand.units.to(self.units, operand.data)
        else:
            operand_data = operand.data
        data = operation(self.data, operand_data)

        if propagate_uncertainties:
            try:
                uncertainty = self.uncertainty.propagate(
                    operation, operand.uncertainty, data, operand_data)
            except IncompatibleUncertaintiesException:
                raise IncompatibleUncertaintiesException(
                    "Cannot propagate uncertainties for {0}".format(name))
        else:
            uncertainty = None

        if self.mask is None and operand.mask is None:
            mask = None
        elif self.mask is None:
            mask = operand.mask
        elif operand.mask is None:
            mask = self.mask
        else:
            mask = self.mask | operand.mask

        result = self.__class__(data)
        result.uncertainty = uncertainty
        result.mask = mask
        result.flags = None
        result.wcs = self.wcs
        result.meta = None
        result.units = self.units

        return result

    def add(self, operand, propagate_uncertainties=True):
        return self._arithmetic(
            operand, propagate_uncertainties, "addition", np.add)
    add.__doc__ = _arithmetic.__doc__.format(name="Add", operator="+")

    def subtract(self, operand, propagate_uncertainties=True):
        return self._arithmetic(
            operand, propagate_uncertainties, "subtraction", np.subtract)
    subtract.__doc__ = _arithmetic.__doc__.format(name="Subtract", operator="-")

    def multiply(self, operand, propagate_uncertainties=True):
        return self._arithmetic(
            operand, propagate_uncertainties, "multiplication", np.multiply)
    multiply.__doc__ = _arithmetic.__doc__.format(name="Multiply", operator="*")

    def divide(self, operand, propagate_uncertainties=True):
        return self._arithmetic(
            operand, propagate_uncertainties, "division", np.divide)
    divide.__doc__ = _arithmetic.__doc__.format(name="Divide", operator="/")

    def convert_units_to(self, unit, equivalencies=[]):
        """
        Returns a new `NDData` object whose values have been converted
        to a new unit.

        Parameters
        ----------
        unit : `astropy.units.UnitBase` instance or str
            The unit to convert to.

        equivalencies : list of equivalence pairs, optional
            A list of equivalence pairs to try if the units are not directly
            convertible.  See :ref:`unit_equivalencies`.

        Returns
        -------
        result : `NDData` object
            The resulting `NDData` object.

        Raises
        ------
        UnitsException
            If units are inconsistent.
        """
        if self.units is None:
            raise ValueError("No units specified on source data")
        data = self.units.to(
            unit, self.data, equivalencies=equivalencies)
        result = self.__class__(data)  # in case we are dealing with an inherited type

        result.uncertainty = self.uncertainty
        result.mask = self.mask
        result.flags = None
        result.wcs = self.wcs
        result.meta = self.meta
        result.units = unit

        return result