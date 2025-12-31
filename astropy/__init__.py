# Licensed under a 3-clause BSD style license - see LICENSE.rst
"""
Astropy is a package intended to contain core functionality and some
common tools needed for performing astronomy and astrophysics research with
Python. It also provides an index for other astronomy packages and tools for
managing them.
"""

# this indicates whether or not we are in astropy's setup.py
try:
    _ASTROPY_SETUP_
except NameError:
    _ASTROPY_SETUP_ = False


if not _ASTROPY_SETUP_:
    import sys
    import os
    from warnings import warn

    # The location of the online documentation for astropy
    # This location will normally point to the current released version of astropy
    from .version import version as __version__
    if 'dev' in __version__:
        online_docs_root = 'http://docs.astropy.org/en/latest/'
    else:
        online_docs_root = 'http://docs.astropy.org/en/v{0}/'.format(__version__)

    # The location of the affiliated package list
    affiliated_package_list_url = 'http://www.astropy.org/affiliated/list.json'

    from . import config as _config

    class Conf(_config.ConfigNamespace):
        """
        Configuration parameters for `astropy`.
        """
        use_color = _config.ConfigItem(
            sys.platform != 'win32',
            'When True, use ANSI color escape sequences when writing to the console.',
            aliases=['astropy.utils.console.USE_COLOR'])
        max_lines = _config.ConfigItem(
            None,
            'Maximum number of lines in the display of pretty-printed objects. '
            'If not provided, try to determine automatically from the terminal '
            'size.  Negative numbers mean no limit.',
            cfgtype='integer(default=None)',
            aliases=['astropy.table.pprint.max_lines'])
        max_width = _config.ConfigItem(
            None,
            'Maximum number of characters per line in the display of pretty-printed '
            'objects.  If not provided, try to determine automatically from the '
            'terminal size. Negative numbers mean no limit.',
            cfgtype='integer(default=None)',
            aliases=['astropy.table.pprint.max_width'])
        unicode_output = _config.ConfigItem(
            False,
            'When True, use Unicode characters when outputting values, and '
            'displaying widgets at the console.')

    conf = Conf()

    # Define a base ScienceState for configuring constants and units
    from .utils.state import ScienceState

    class physical_constants(ScienceState):
        """
        The version of physical constants to use.
        """
        # To add a new version, add it to the versions dict, and update the
        # default value
        _value = 'codata2010'
        _versions = {'codata2010': 'astropy.constants.codata2010',
                     'codata2014': 'astropy.constants.codata2014'}

        @classmethod
        def validate(cls, value):
            if value not in cls._versions:
                raise ValueError('Must be one of {0}'.format(list(cls._versions)))
            return value

        def set(self, value):
            """
            Set the physical constants version.
            """
            if 'astropy.constants' in sys.modules:
                raise RuntimeError(
                    'astropy.constants is already imported. The version of the '
                    'constants cannot be changed after import.')
            super(physical_constants, self).set(value)

    class astronomical_constants(ScienceState):
        """
        The version of astronomical constants to use.
        """
        # To add a new version, add it to the versions dict, and update the
        # default value
        _value = 'iau2012'
        _versions = {'iau2012': 'astropy.constants.iau2012',
                     'iau2015': 'astropy.constants.iau2015'}

        @classmethod
        def validate(cls, value):
            if value not in cls._versions:
                raise ValueError('Must be one of {0}'.format(list(cls._versions)))
            return value

        def set(self, value):
            """
            Set the astronomical constants version.
            """
            if 'astropy.constants' in sys.modules:
                raise RuntimeError(
                    'astropy.constants is already imported. The version of the '
                    'constants cannot be changed after import.')
            super(astronomical_constants, self).set(value)

    # Create the test() function
    from .tests.runner import TestRunner
    test = TestRunner.make_test_runner_in(__path__[0])

    # Set the bibtex entry to the article referenced in CITATION.
    def _get_bibtex():
        import os
        citation_file = os.path.join(os.path.dirname(__file__), 'CITATION')

        with open(citation_file, 'r') as citation:
            # This is a fairly simple parser... but it should be good enough.
            for line in citation:
                if line.startswith('@ARTICLE'):
                    return line
            return ''

    __bibtex__ = _get_bibtex()

    # if we are *not* in setup mode, import the logger and possibly populate the
    # configuration file with the defaults
    def _initialize_astropy():
        from . import config
        from warnings import warn

        # If this __init__.py file is in ./astropy/ then import is within a source dir
        is_astropy_source_dir = (os.path.abspath(os.path.dirname(__file__)) ==
                                 os.path.abspath('astropy') and os.path.exists('setup.py'))

        def _rollback_import(message):
            log.error(message)
            # The only way to get a clean error message and not have a
            # traceback a mile long is to have this import fail
            raise ImportError

        try:
            from .utils import _compiler
        except ImportError:
            if is_astropy_source_dir:
                _rollback_import(
                    'You appear to be trying to import astropy from within a '
                    'source checkout; please run `./setup.py develop` or '
                    '`./setup.py build_ext --inplace` first so that extension '
                    'modules can be compiled and made importable.')
            else:
                # Outright broken installation; don't be nice.
                raise

        # add these here so we only need to cleanup the namespace at the end
        config_dir = os.path.dirname(__file__)

        try:
            config.configuration.update_default_config(__package__, config_dir)
        except config.configuration.ConfigurationDefaultMissingError as e:
            wmsg = (e.args[0] + "Cannot install default profile. If you are "
                    "importing from source, this is expected.")
            warn(config.configuration.ConfigurationDefaultMissingWarning(wmsg))


    import logging

    # Use the root logger as a dummy log before initilizing Astropy's logger
    log = logging.getLogger()

    from .logger import _init_log, _teardown_log

    log = _init_log()

    _initialize_astropy()

    from .utils.misc import find_api_page

    def online_help(query):
        """
        Search the online Astropy documentation for the given query.
        Opens the results in the default web browser.  Requires an active
        Internet connection.

        Parameters
        ----------
        query : str
            The search query.
        """
        from urllib import urlencode
        import webbrowser

        version = __version__
        if 'dev' in version:
            version = 'latest'
        else:
            version = 'v' + version

        url = 'http://docs.astropy.org/en/{0}/search.html?{1}'.format(
            version, urlencode({'q': query}))
        webbrowser.open(url)

    # Expose a few of the most important public names in this namespace
    __dir_inc__ = ['__version__', '__githash__',
                   '__bibtex__', 'test', 'log', 'find_api_page', 'online_help',
                   'online_docs_root', 'conf', 'physical_constants',
                   'astronomical_constants', 'affiliated_package_list_url']

    # Clean up top-level namespace--delete everything that isn't in __dir_inc__
    # or is a magic attribute, and that isn't a submodule of this package
    from types import ModuleType as __module_type__
    for varname in dir():
        if not ((varname.startswith('__') and varname.endswith('__')) or
                varname in __dir_inc__ or
                (varname[0] != '_' and
                 isinstance(locals()[varname], __module_type__) and
                 locals()[varname].__name__.startswith(__name__ + '.'))):
            # The last clause in the the above disjunction deserves explanation:
            # When using relative imports like ``from .. import config``, the
            # ``config`` variable is automatically created in the namespace of
            # whatever module ``..`` resolves to (in this case astropy).  This
            # happens a few times just in the module setup above.  This allows
            # the cleanup to keep any public submodules of the astropy package
            del locals()[varname]

    del varname, __module_type__