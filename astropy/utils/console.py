# -*- coding: utf-8 -*-
# Licensed under a 3-clause BSD style license - see LICENSE.rst
"""
Utilities for console input and output.
"""

import codecs
import locale
import re
import math
import multiprocessing
import os
import struct
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

try:
    import fcntl
    import termios
    import signal
    _CAN_RESIZE_TERMINAL = True
except ImportError:
    _CAN_RESIZE_TERMINAL = False

from astropy import conf

from .misc import isiterable
from .decorators import classproperty


__all__ = [
    'isatty', 'color_print', 'human_time', 'human_file_size',
    'ProgressBar', 'Spinner', 'print_code_line', 'ProgressBarOrSpinner',
    'terminal_size']

_DEFAULT_ENCODING = 'utf-8'


class _IPython:
    """Singleton class given access to IPython streams, etc."""

    @classproperty
    def get_ipython(cls):
        try:
            from IPython import get_ipython
        except ImportError:
            pass
        return get_ipython

    @classproperty
    def OutStream(cls):
        if not hasattr(cls, '_OutStream'):
            cls._OutStream = None
            try:
                cls.get_ipython()
            except NameError:
                return None

            try:
                from ipykernel.iostream import OutStream
            except ImportError:
                try:
                    from IPython.zmq.iostream import OutStream
                except ImportError:
                    from IPython import version_info
                    if version_info[0] >= 4:
                        return None

                    try:
                        from IPython.kernel.zmq.iostream import OutStream
                    except ImportError:
                        return None

            cls._OutStream = OutStream

        return cls._OutStream

    @classproperty
    def ipyio(cls):
        if not hasattr(cls, '_ipyio'):
            try:
                from IPython.utils import io
            except ImportError:
                cls._ipyio = None
            else:
                cls._ipyio = io
        return cls._ipyio

    @classmethod
    def get_stream(cls, stream):
        return getattr(cls.ipyio, stream)


def _get_stdout(stderr=False):
    """
    This utility function contains the logic to determine what streams to use
    by default for standard out/err.

    Typically this will just return `sys.stdout`, but it contains additional
    logic for use in IPython on Windows to determine the correct stream to use
    (usually ``IPython.util.io.stdout`` but only if sys.stdout is a TTY).
    """

    if stderr:
        stream = 'stderr'
    else:
        stream = 'stdout'

    sys_stream = getattr(sys, stream)
    return sys_stream


def isatty(file):
    """
    Returns `True` if ``file`` is a tty.

    Most built-in Python file-like objects have an `isatty` member,
    but some user-defined types may not, so this assumes those are not
    ttys.
    """
    if (multiprocessing.current_process().name != 'MainProcess' or
            threading.current_thread().getName() != 'MainThread'):
        return False

    if hasattr(file, 'isatty'):
        return file.isatty()

    if _IPython.OutStream is None or (not isinstance(file, _IPython.OutStream)):
        return False

    # File is an IPython OutStream. Check whether:
    # - File name is 'stdout'; or
    # - File wraps a Console
    if getattr(file, 'name', None) == 'stdout':
        return True

    if hasattr(file, 'stream'):
        # FIXME: pyreadline has no had new release since 2015, drop it when
        #        IPython minversion is 5.x.
        # On Windows, in IPython 2 the standard I/O streams will wrap
        # pyreadline.Console objects if pyreadline is available; this should
        # be considered a TTY.
        try:
            from pyreadline.console import Console as PyreadlineConsole
        except ImportError:
            return False

        return isinstance(file.stream, PyreadlineConsole)

    return False


def terminal_size(file=None):
    """
    Returns a tuple (height, width) containing the height and width of
    the terminal.

    This function will look for the width in height in multiple areas
    before falling back on the width and height in astropy's
    configuration.
    """

    if file is None:
        file = _get_stdout()

    try:
        s = struct.pack("HHHH", 0, 0, 0, 0)
        x = fcntl.ioctl(file, termios.TIOCGWINSZ, s)
        (lines, width, xpixels, ypixels) = struct.unpack("HHHH", x)
        if lines > 12:
            lines -= 6
        if width > 10:
            width -= 1
        if lines <= 0 or width <= 0:
            raise Exception('unable to get terminal size')
        return (lines, width)
    except Exception:
        try:
            # see if POSIX standard variables will work
            return (int(os.environ.get('LINES')),
                    int(os.environ.get('COLUMNS')))
        except TypeError:
            # fall back on configuration variables, or if not
            # set, (25, 80)
            lines = conf.max_lines
            width = conf.max_width
            if lines is None:
                lines = 25
            if width is None:
                width = 80
            return lines, width


def _color_text(text, color):
    """
    Returns a string wrapped in ANSI color codes for coloring the
    text in a terminal::

        colored_text = color_text('Here is a message', 'blue')

    This won't actually effect the text until it is printed to the
    terminal.

    Parameters
    ----------
    text : str
        The string to return, bounded by the color codes.
    color : str
        An ANSI terminal color name. Must be one of:
        black, red, green, brown, blue, magenta, cyan, lightgrey,
        default, darkgrey, lightred, lightgreen, yellow, lightblue,
        lightmagenta, lightcyan, white, or '' (the empty string).
    """
    color_mapping = {
        'black': '0;30',
        'red': '0;31',
        'green': '0;32',
        'brown': '0;33',
        'blue': '0;34',
        'magenta': '0;35',
        'cyan': '0;36',
        'lightgrey': '0;37',
        'default': '0;39',
        'darkgrey': '1;30',
        'lightred': '1;31',
        'lightgreen': '1;32',
        'yellow': '1;33',
        'lightblue': '1;34',
        'lightmagenta': '1;35',
        'lightcyan': '1;36',
        'white': '1;37'}

    if sys.platform == 'win32' and _IPython.OutStream is None:
        # On Windows do not colorize text unless in IPython
        return text

    color_code = color_mapping.get(color, '0;39')
    return f'\033[{color_code}m{text}\033[0m'


def _decode_preferred_encoding(s):
    """Decode the supplied byte string using the preferred encoding
    for the locale (`locale.getpreferredencoding`) or, if the default encoding
    is invalid, fall back first on utf-8, then on latin-1 if the message cannot
    be decoded with utf-8.
    """

    enc = locale.getpreferredencoding()
    try:
        try:
            return s.decode(enc)
        except LookupError:
            enc = _DEFAULT_ENCODING
        return s.decode(enc)
    except UnicodeDecodeError:
        return s.decode('latin-1')


def _write_with_fallback(s, write, fileobj):
    """Write the supplied string with the given write function like
    ``write(s)``, but use a writer for the locale's preferred encoding in case
    of a UnicodeEncodeError.  Failing that attempt to write with 'utf-8' or
    'latin-1'.
    """
    try:
        write(s)
        return write
    except UnicodeEncodeError:
        # Let's try the next approach...
        pass

    enc = locale.getpreferredencoding()
    try:
        Writer = codecs.getwriter(enc)
    except LookupError:
        Writer = codecs.getwriter(_DEFAULT_ENCODING)

    f = Writer(fileobj)
    write = f.write

    try:
        write(s)
        return write
    except UnicodeEncodeError:
        Writer = codecs.getwriter('latin-1')
        f = Writer(fileobj)
        write = f.write

    # If this doesn't work let the exception bubble up; I'm out of ideas
    write(s)
    return write


def color_print(s, color='default', bold=False, italic=False, file=sys.stdout,
                end='\n'):
    """
    Prints colors and styles to the terminal uses ANSI escape
    sequences.

    Parameters
    ----------
    s : str
        The message to print

    color : str, optional
        An ANSI terminal color name.  Must be one of: black, red,
        green, brown, blue, magenta, cyan, lightgrey, default,
        darkgrey, lightred, lightgreen, yellow, lightblue,
        lightmagenta, lightcyan, white.

    bold : bool, optional
        When `True` use boldface font.

    italic : bool, optional
        When `True`, use italic font.

    file : writeable file-like object, optional
        Where to write to.  Defaults to `sys.stdout`.

    end : str, optional
        The ending of the message.  Defaults to ``\\n``.  The end will
        be printed after resetting any color or font state.
    """
    # TODO: Be smart about when to use and not use color.

    color_mapping = {
        'black': '0;30',
        'red': '0;31',
        'green': '0;32',
        'brown': '0;33',
        'blue': '0;34',
        'magenta': '0;35',
        'cyan': '0;36',
        'lightgrey': '0;37',
        'default': '0;39',
        'darkgrey': '1;30',
        'lightred': '1;31',
        'lightgreen': '1;32',
        'yellow': '1;33',
        'lightblue': '1;34',
        'lightmagenta': '1;35',
        'lightcyan': '1;36',
        'white': '1;37'}

    color_code = color_mapping.get(color, '0;39')

    styles = []
    if bold:
        styles.append(';1')
    if italic:
        styles.append(';3')
    styles = ''.join(styles)
    file.write('\033[%s%sm' % (color_code, styles))
    if isinstance(s, bytes):
        s = s.decode('ascii')
    file.write(s)
    file.write('\033[0m')
    if end is not None:
        if isinstance(end, bytes):
            end = end.decode('ascii')
        file.write(end)


def color_string(s, color='default', bold=False, italic=False):
    """
    Returns a string containing ANSI color codes in the given
    color.

    Parameters
    ----------
    s : str
        The message to color

    color : str, optional
        An ANSI terminal color name.  Must be one of: black, red,
        green, brown, blue, magenta, cyan, lightgrey, default,
        darkgrey, lightred, lightgreen, yellow, lightblue,
        lightmagenta, lightcyan, white.

    bold : bool, optional
        When `True` use boldface font.

    italic : bool, optional
        When `True`, use italic font.
    """
    import io
    stream = io.StringIO()
    color_print(s, color, bold, italic, stream, end='')
    return stream.getvalue()


def human_time(seconds):
    """
    Returns a human-friendly time string that is always exactly 6
    characters long.

    Depending on the number of seconds given, can be one of::

        1w 3d
        2d 4h
        1h 5m
        1m 4s
          15s

    Will be in color if console coloring is turned on.

    Parameters
    ----------
    seconds : int
        The number of seconds to represent

    Returns
    -------
    time : str
        A human-friendly representation of the given number of seconds
        that is always exactly 6 characters.
    """
    minute = 60
    hour = minute * 60
    day = hour * 24
    week = day * 7

    if seconds > week:
        return '%02dw%02dd' % (seconds // week, (seconds % week) // day)
    elif seconds > day:
        return '%02dd%02dh' % (seconds // day, (seconds % day) // hour)
    elif seconds > hour:
        return '%02dh%02dm' % (seconds // hour, (seconds % hour) // minute)
    elif seconds > minute:
        return '%02dm%02ds' % (seconds // minute, seconds % minute)
    else:
        return '   %02ds' % (seconds)


def human_file_size(size):
    """
    Returns a human-friendly string representing a file size
    that is 2-4 characters long.

    For example, depending on the number of bytes given, can be one
    of::

        256b
        64k
        1.1G

    Parameters
    ----------
    size : int
        The size of the file (in bytes)

    Returns
    -------
    size : str
        A human-friendly representation of the size of the file
    """
    if hasattr(size, 'unit'):
        # Import units only if necessary because the import takes a
        # significant time [#4649]
        from astropy import units as u
        size = u.Quantity(size, u.byte).value

    suffixes = ' kMGTPEZY'
    if size == 0:
        num_scale = 0
    else:
        num_scale = int(math.floor(math.log(size) / math.log(1000)))
    if num_scale > 7:
        suffix = '?'
    else:
        suffix = suffixes[num_scale]
    num_scale = int(math.pow(1000, num_scale))
    value = size / num_scale
    str_value = str(value)
    if suffix == ' ':
        str_value = str_value[:str_value.index('.')]
    elif str_value[2] == '.':
        str_value = str_value[:2]
    else:
        str_value = str_value[:3]
    return f"{str_value:>3s}{suffix}"


class _mapfunc(object):
    """
    A function wrapper to support ProgressBar.map().
    """

    def __init__(self, func):
        self._func = func

    def __call__(self, i_arg):
        i, arg = i_arg
        return i, self._func(arg)


class ProgressBar:
    """
    A class to display a progress bar in the terminal.

    It is designed to be used either with the ``with`` statement::

        with ProgressBar(len(items)) as bar:
            for item in enumerate(items):
                bar.update()

    or as a generator::

        for item in ProgressBar(items):
            item.process()
    """

    def __init__(self, total, file=sys.stdout):
        """
        Parameters
        ----------
        total : int
            The number of increments in the process being tracked.

        file : writable file-like object
            The file to write the progress bar to.  Defaults to
            `sys.stdout`.

        See also
        --------
        map_with_progress_bar

        iterate_with_progress_bar
        """
        self._total = total
        self._file = file
        self._start_time = time.time()
        num_length = len(str(total))
        terminal_width = 78
        if sys.platform.startswith('linux'):
            import subprocess
            try:
                x = subprocess.Popen(
                    ['stty', 'size'],
                    stdout=subprocess.PIPE).communicate()[0]
                parts = x.split()
                if len(parts) == 2:
                    rows, cols = parts
                    terminal_width = int(cols)
            except (OSError, IndexError):
                pass
        self._bar_length = terminal_width - 29 - (num_length * 2)
        self._num_format = '| %%%dd/%%%dd ' % (num_length, num_length)
        self.update(0)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is None:
            self.update(self._total)
        self._file.write('\n')
        self._file.flush()

    def __iter__(self):
        return self

    def __next__(self):
        try:
            rv = next(self._items)
        except StopIteration:
            self.__exit__(None, None, None)
            raise
        else:
            self.update()
            return rv

    def update(self, value=None):
        """
        Update the progress bar to the given value (out of the total
        given to the constructor).
        """
        if self._total == 0:
            frac = 1.0
        else:
            frac = float(value) / float(self._total)
        bar_fill = int(float(self._bar_length) * frac)
        self._file.write('\r|')
        color_print('=' * bar_fill, color='blue',
                    file=self._file, end='')
        if bar_fill < self._bar_length:
            color_print('>', color='green',
                        file=self._file, end='')
            color_print('-' * (self._bar_length - bar_fill - 1),
                        file=self._file, end='')
        if value >= self._total:
            t = time.time() - self._start_time
            prefix = '    '
        elif value <= 0:
            t = None
            prefix = ''
        else:
            t = ((time.time() - self._start_time) * (1.0 - frac)) / frac
            prefix = 'ETA '
        self._file.write(self._num_format % (value, self._total))
        self._file.write('(%6s%%) ' % ('%.2f' % (frac * 100.0)))
        self._file.write(prefix)
        if t is not None:
            self._file.write(human_time(t))
        self._file.flush()


class Spinner:
    """
    A class to display a spinner in the terminal.

    It is designed to be used with the ``with`` statement::

        with Spinner("Reticulating splines", "green") as s:
            for item in enumerate(items):
                s.next()
    """
    _default_chars = "◓◑◒◐"

    def __init__(self, s, color='default', bold=False, italic=False,
                 file=sys.stdout, step=1, chars=None):
        """
        Parameters
        ----------
        s : str
            The message to print

        color : str, optional
            An ANSI terminal color name.  Must be one of: black, red,
            green, brown, blue, magenta, cyan, lightgrey, default,
            darkgrey, lightred, lightgreen, yellow, lightblue,
            lightmagenta, lightcyan, white.

        bold : bool, optional
            When `True` use boldface font.

        italic : bool, optional
            When `True`, use italic font.

        file : writeable file-like object, optional
            Where to write to.  Defaults to `sys.stdout`.

        step : int, optional
            Only update the spinner every *step* steps

        chars : str, optional
            The character sequence to use for the spinner
        """
        self._colorized = color_string(s, color, bold, italic)
        self._file = file
        self._step = step
        if chars is None:
            chars = self._default_chars
        self._chars = chars

    def _iterator(self):
        chars = self._chars
        index = 0
        write = self._file.write
        flush = self._file.flush

        while True:
            write('\r')
            write(self._colorized)
            write(' ')
            write(chars[index])
            flush()
            yield

            for i in range(self._step):
                yield

            index += 1
            if index >= len(chars):
                index = 0

    def __enter__(self):
        return self._iterator()

    def __exit__(self, exc_type, exc_value, traceback):
        self._file.write('\r')
        self._file.write(self._colorized)
        if exc_type is None:
            color_print(' Done', 'green', bold=True, file=self._file)
        else:
            color_print(' Failed', 'red', bold=True, file=self._file)
        self._file.flush()


class ProgressBarOrSpinner:
    """
    A class that displays either a `ProgressBar` or `Spinner`
    depending on whether the total size of the operation is
    known or not.

    It is designed to be used with the ``with`` statement::

        if file.has_length():
            length = file.get_length()
        else:
            length = None
        bytes_read = 0
        with ProgressBarOrSpinner(length) as bar:
            while file.read(blocksize):
                bytes_read += blocksize
                bar.update(bytes_read)
    """

    def __init__(self, total, msg, color='default', file=None):
        """
        Parameters
        ----------
        total : int or None
            If an int, the number of increments in the process being
            tracked and a `ProgressBar` is displayed.  If `None`, a
            `Spinner` is displayed.

        msg : str
            The message to display above the `ProgressBar` or
            alongside the `Spinner`.

        color : str, optional
            The color of ``msg``, if any.  Must be an ANSI terminal
            color name.  Must be one of: black, red, green, brown,
            blue, magenta, cyan, lightgrey, default, darkgrey,
            lightred, lightgreen, yellow, lightblue, lightmagenta,
            lightcyan, white.

        file : writable file-like object, optional
            The file to write the to.  Defaults to `sys.stdout`.  If
            ``file`` is not a tty (as determined by calling its `isatty`
            member, if any), only ``msg`` will be displayed: the
            `ProgressBar` or `Spinner` will be silent.
        """

        if file is None:
            file = _get_stdout()

        if total is None or not isatty(file):
            self._is_spinner = True
            self._obj = Spinner(msg, color=color, file=file)
        else:
            self._is_spinner = False
            color_print(msg, color, file=file)
            self._obj = ProgressBar(total, file=file)

    def __enter__(self):
        self._iter = self._obj.__enter__()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return self._obj.__exit__(exc_type, exc_value, traceback)

    def update(self, value):
        """
        Update the progress bar to the given value (out of the total
        given to the constructor.
        """
        if self._is_spinner:
            next(self._iter)
        else:
            self._obj.update(value)


def print_code_line(line, col=None, file=sys.stdout, tabwidth=8, width=70):
    """
    Prints a line of source code, highlighting a particular character
    position in the line.  Useful for displaying the context of error
    messages.

    If the line is more than ``width`` characters, the line is truncated
    accordingly and '…' characters are inserted at the front and/or
    end.

    It looks like this::

        there_is_a_syntax_error_here :
                                     ^

    Parameters
    ----------
    line : unicode
        The line of code to display

    col : int, optional
        The character in the line to highlight.  ``col`` must be less
        than ``len(line)``.

    file : writeable file-like object, optional
        Where to write to.  Defaults to `sys.stdout`.

    tabwidth : int, optional
        The number of spaces per tab (``'\\t'``) character.  Default
        is 8.  All tabs will be converted to spaces to ensure that the
        caret lines up with the correct column.

    width : int, optional
        The width of the display, beyond which the line will be
        truncated.  Defaults to 70 (this matches the default in the
        standard library's `textwrap` module).
    """
    if col is not None:
        assert col < len(line)
        ntabs = line[:col].count('\t')
        col += ntabs * (tabwidth - 1)

    line = line.rstrip('\n')
    line = line.replace('\t', ' ' * tabwidth)

    if col is not None and col > width:
        new_col = min(width / 2, len(line) - col)
        offset = col - new_col
        line = line[offset + 1: ]
        new_col = col
        width = width - 3
        file.write('…')

    if len(line) > width:
        file.write(line[:width-1])
        file.write('…\n')
    else:
        file.write(line)
        file.write('\n')

    if col is not None:
        file.write(' ' * col)
        file.write('^\n')


# The following four Getch* classes implement unbuffered character reading from
# stdin on Windows, linux, MacOSX.  This is taken directly from ActiveState
# Code Recipes:
# http://code.activestate.com/recipes/134892-getch-like-unbuffered-character-reading-from-stdin/
#

class Getch:
    """Get a single character from standard input without screen echo.

    Returns
    -------
    char : str (one character)
    """

    def __init__(self):
        try:
            self.impl = _GetchWindows()
        except ImportError:
            try:
                self.impl = _GetchMacCarbon()
            except (ImportError, AttributeError):
                self.impl = _GetchUnix()

    def __call__(self):
        return self.impl()


class _GetchUnix:
    def __init__(self):
        import tty  # pylint: disable=W0611
        import sys  # pylint: disable=W0611

        # import termios now or else you'll get the Unix
        # version on the Mac
        import termios  # pylint: disable=W0611

    def __call__(self):
        import sys
        import tty
        import termios
        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setraw(sys.stdin.fileno())
            ch = sys.stdin.read(1)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
        return ch


class _GetchWindows:
    def __init__(self):
        import msvcrt  # pylint: disable=W0611

    def __call__(self):
        import msvcrt
        return msvcrt.getch()


class _GetchMacCarbon:
    """
    A function which returns the current ASCII key that is down;
    if no ASCII key is down, the null string is returned.  The
    page http://www.mactech.com/macintosh-c/chap02-1.html was
    very helpful in figuring out how to do this.
    """

    def __init__(self):
        import Carbon
        Carbon.Evt  # see if it has this (in Unix, it doesn't)

    def __call__(self):
        import Carbon
        if Carbon.Evt.EventAvail(0x0008)[0] == 0:  # 0x0008 is the keyDownMask
            return ''
        else:
            #
            # The event contains the following info:
            # (what,msg,when,where,mod)=Carbon.Evt.GetNextEvent(0x0008)[1]
            #
            # The message (msg) contains the ASCII char which is
            # extracted with the 0x000000FF charCodeMask; this
            # number is converted to an ASCII character with chr() and
            # returned
            #
            (what, msg, when, where, mod) = Carbon.Evt.GetNextEvent(0x0008)[1]
            return chr(msg & 0x000000FF)


def map_with_progress_bar(
        function, items, multiprocess=False, file=sys.stdout):
    """
    Does a `map` operation while displaying a progress bar with
    percentage complete.

    Parameters
    ----------
    function : function
        Function to call for each step

    items : sequence
        Sequence where each element is a tuple of arguments to pass to
        *function*.

    multiprocess : bool, optional
        If `True`, use the `multiprocessing` module to distribute each
        task to a different processor core.

    file : writeable file-like object
        The file to write the progress bar to.  Defaults to
        `sys.stdout`.
    """
    with ProgressBar(len(items), file=file) as bar:
        step_size = max(200, bar._bar_length)
        steps = max(int(float(len(items)) / step_size), 1)
        if not multiprocess:
            for i, item in enumerate(items):
                function(item)
                if (i % steps) == 0:
                    bar.update(i)
        else:
            import multiprocessing
            p = multiprocessing.Pool()
            for i, _ in enumerate(p.imap_unordered(function, items, steps)):
                bar.update(i)


def iterate_with_progress_bar(items, file=sys.stdout):
    """
    Iterate over a sequence while indicating progress with a progress
    bar in the terminal.

    Use as follows::

        for item in iterate_with_progress_bar(items):
            pass

    Parameters
    ----------
    items : sequence
        A sequence of items to iterate over

    file : writeable file-like object
        The file to write the progress bar to.  Defaults to
        `sys.stdout`.

    Returns
    -------
    generator :
        A generator over `items`
    """
    with ProgressBar(len(items), file=file) as bar:
        for item in items:
            yield item
            bar.update()