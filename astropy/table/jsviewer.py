# Licensed under a 3-clause BSD style license - see LICENSE.rst
# TODO: need to download some images used by the jquery-ui css file:
# images/ui-icons_888888_256x240.png

import os
import glob

from .table import Table

from ..io import registry as io_registry
from .. import config as _config
from .. import extern


class Conf(_config.ConfigNamespace):
    """
    Configuration parameters for `astropy.table.jsviewer`.
    """

    jquery_url = _config.ConfigItem(
        '',
        'The URL to the jquery library.')

    datatables_url = _config.ConfigItem(
        '',
        'The URL to the jquery datatables library.')


conf = Conf()


# The location of the data files for this module, relative to the astropy root
# directory
_JS_PATH = os.path.join(
    'astropy', 'table', 'jsviewer', 'data')

# The following line is replaced by the `Conf` object above, but is kept
# for now for backward-compatibility.
DATA_FILES = os.path.join(os.path.dirname(extern.__file__), '..', _JS_PATH)


data_path = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'data')


ipynb_js_script = """
<script>
    function html_repr_full() {{
        var kernel = IPython.notebook.kernel;
        var button = $("#MakeTableBrowseable{tid}");
        var tablename = button.parents()[4].getElementsByClassName("input_area")[0].innerText;
        tablename = tablename.replace(/\s+/g, '');
        var command = "print ''.join(" + tablename + ".pformat(html=True, max_lines=1000, max_width=1000, tableid={tid}))";
        console.log(command);
        var result = kernel.execute(command, {{'output': callback}}, {{silent:false}});
        console.log(result);
    }}

    function callback(out_type, out_data) {{
        var button = $("#MakeTableBrowseable{tid}");
        var cell = button.parents()[4];
        var output_area = cell.getElementsByClassName("output_area")[0];
        output_area.innerHTML = out_data.text;
        var J = document.createElement('script');
        J.src = 'http://cdn.datatables.net/1.10.2/js/jquery.dataTables.min.js';
        document.body.appendChild(J);
        var css = document.createElement('link');
        css.rel = 'stylesheet';
        css.href = '{data_path}/jquery-ui.css';
        css.type = 'text/css';
        document.body.appendChild(css);
        $('#{tid}').dataTable({{
         "iDisplayLength": {display_length},
         "aLengthMenu": {display_length_menu},
         "bJQueryUI": true,
         "sPaginationType": "full_numbers"
        }});
    }}
</script>
"""


commandline_js_script = """
<script>
    $(document).ready(function() {{
        $('#{tid}').dataTable({{
         "iDisplayLength": {display_length},
         "aLengthMenu": {display_length_menu},
         "bJQueryUI": true,
         "sPaginationType": "full_numbers"
        }});
    }} );
</script>
"""


# Default CSS for the JSViewer writer
DEFAULT_CSS = """\
body {font-family: sans-serif;}
table.dataTable {width: auto !important; margin: 0 !important;}
.dataTables_filter, .dataTables_paginate {float: left !important; margin-left:1em}
"""


# Default CSS used when rendering a table in the IPython notebook
DEFAULT_CSS_NB = """\
table.dataTable {clear: both; width: auto !important; margin: 0 !important;}
.dataTables_info, .dataTables_length, .dataTables_filter, .dataTables_paginate{
display: inline-block; margin-right: 1em; }
.paginate_button { margin-right: 5px; }
"""


class JSViewer:
    """Provides an interactive HTML export of a Table.

    This class provides an interface to the `DataTables
    <https://datatables.net/>`_ library, which allow to visualize interactively
    an HTML table. It is used by the `~astropy.table.Table.show_in_browser`
    method.

    Parameters
    ----------
    use_local_files : bool, optional
        Use local files or a CDN for JavaScript libraries. Default False.
    display_length : int, optional
        Number or rows to show. Default to 50.

    """

    def __init__(self,
                 css_files=['jquery-ui.css', 'demo_page.css', 'demo_table.css'],
                 display_length=50):
        self.css_urls = ["file://" + os.path.join(data_path, c) for c in css_files]
        self.display_length_menu = [[10, 25, 50, 100, 500, 1000, -1],
                                    [10, 25, 50, 100, 500, 1000, "All"]]
        self.display_length = display_length
        for L in self.display_length_menu:
            if display_length not in L:
                L.insert(0, display_length)

    def _jquery_file(self):
        jquery_url = conf.jquery_url
        if not jquery_url:
            jquery_url = 'file://' + os.path.abspath(
                os.path.join(
                    os.path.dirname(extern.__file__), 'js', 'jquery-1.11.0.js'))
        return '<script src="{0}"></script>'.format(jquery_url)

    def _jstable_file(self):
        # downloaded from http://datatables.net/download/build/
        # with just the minified js and css
        datatable_url = conf.datatables_url
        if not datatable_url:
            datatable_url = 'file://' + os.path.abspath(
                os.path.join(
                    os.path.dirname(extern.__file__), 'js', 'jquery.dataTables.js'))
        return '<script src="{0}"></script>'.format(datatable_url)

    def _css_files(self):
        return [
            '<link rel="stylesheet" href="{css}" type="text/css">'.format(css=css)
            for css in self.css_urls]

    def ipynb(self, tableid):
        js = self._css_files()
        js.append(self._jstable_file())
        js.append(ipynb_js_script.format(
            display_length=self.display_length,
            display_length_menu=self.display_length_menu,
            tid=tableid,
            data_path="file://"+data_path))
        return js

    def command_line(self, tableid='table0'):
        js = self._css_files()
        js.append(self._jquery_file())
        js.append(self._jstable_file())

        js.append(commandline_js_script.format(
            display_length=self.display_length,
            display_length_menu=self.display_length_menu,
            tid=tableid))
        return js


def write_table_jsviewer(table, filename, table_id=None,
                         css="table,th,td,tr,tbody {border: 1px solid black; border-collapse: collapse;}",
                         max_lines=5000,
                         jskwargs={}):

    if table_id is None:
        table_id = 'table{id}'.format(id=id(table))

    jsv = JSViewer(**jskwargs)

    htmldict = {}
    htmldict['table_id'] = table_id
    htmldict['css'] = css
    htmldict['js'] = '\n'.join(jsv.command_line(tableid=table_id))

    table.write(filename, format='html', htmldict=htmldict)

io_registry.register_writer('jsviewer', Table, write_table_jsviewer)