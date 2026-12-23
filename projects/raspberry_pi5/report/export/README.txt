EmbITE HTML reports — download / open locally
==============================================

Per-run HTML under ../runs/ is gitignored and may fail IDE "Download".

Use one of these instead (updated after each run):

  ../embite_latest.html              — latest run (any suite); opens in browser after run
  <suite>_latest.html                  — e.g. validation_latest.html, serial_read_only_latest.html
  <suite>_<host>_latest.html            — per-suite, per-DUT IP
  embite_report_<timestamp>.html       — archived copy per run

Open in a browser: double-click the file in Explorer, or
  xdg-open ../embite_latest.html