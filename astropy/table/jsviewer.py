# Licensed under a 3-clause BSD style license - see LICENSE.rst

# images/ui-icons_888888_256x240.png
import os

data_path = os.path.join(os.path.abspath(os.path.dirname(__file__)),'data')


ipynb_js_script = """
<script class="jsbin" src="{data_path}/jquery.dataTables.min.js"></script>
<script>
    function html_repr_full() {{
        var kernel = IPython.notebook.kernel;
        var command = "print get_object_by_id({tid}).pformat(max_lines=-1)";
        kernel.execute(command, {{
            iopub : {{
                output : function(msg) {{
                    if (msg.msg_type == "stream")
                        $('div#browser_out{tid}').html(msg.content.text);
                }}
            }}
        }});
    }}

    function make_table_browseable() {{
        var tbl = $('div#T{tid} table');
        var nrows = tbl.find('tr').length - 1;
        if (nrows > 50) {{
            display_length = 50;
        }} else {{
            display_length = nrows;
        }}
        tbl.dataTable({{
            "iDisplayLength": display_length,
            "aLengthMenu": [[10, 25, 50, 100, 500, 1000, -1],
                            [10, 25, 50, 100, 500, 1000, "All"]],
            "bJQueryUI": true,
            "sPaginationType": "full_numbers"
        }});
    }}
</script>
<div id="T{tid}">
{table}
</div>
<div id="browser_out{tid}"></div>
<button id='MakeTableBrowseable{tid}' onclick="make_table_browseable()">Make Table Browseable</button>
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

class JSViewer(object):

    def __init__(self,
                 css_files=['jquery-ui.css','demo_page.css','demo_table.css'],
                 display_length=50):
        self.css_urls = ["file://"+os.path.join(data_path,c) for c in css_files]
        self.display_length_menu = [[10, 25, 50, 100, 500, 1000, -1],
                                    [10, 25, 50, 100, 500, 1000, "All"]]
        self.display_length = display_length
        for L in self.display_length_menu:
            if display_length not in L:
                L.insert(0,display_length)

    def _jquery_file(self):
        # downloaded from http://ajax.googleapis.com/ajax/libs/jquery/1/
        return '<script src="file://{data_path}/jquery-1.10.2.min.js"></script>'.format(data_path=data_path)

    def _jstable_file(self):
        # downloaded from http://datatables.net/download/build/
        return '<script class="jsbin" src="file://{data_path}/jquery.dataTables.min.js"></script>'.format(data_path=data_path)

    def _css_files(self):
        return ['<link rel="stylesheet" href="{css}" type="text/css">'.format(css=css) for css in self.css_urls]

    def ipynb(self, tableid):
        js = self._css_files()
        js.append(self._jstable_file())
        js.append(ipynb_js_script.format(display_length=self.display_length,
                                         display_length_menu=self.display_length_menu,
                                         tid=tableid,
                                         data_path="file://"+data_path))
        return js

    def command_line(self, tableid='table0'):
        js = self._css_files()
        js.append(self._jquery_file())
        js.append(self._jstable_file())

        js.append(commandline_js_script.format(display_length=self.display_length,
                                               display_length_menu=self.display_length_menu,
                                               tid=tableid))
        return js