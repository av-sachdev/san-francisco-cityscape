"""Makes data/fast.bin: the saved answers to the slowest sums the game does at the start.
Run it again whenever the map data changes, or the street code in index.html:
    python tools/bake_fast.py
It opens the game once in your browser, waits for the answers (up to 5 minutes), writes the file and rebuilds
data/bundle.js. If the file is missing or out of date the game still works, it just starts more slowly."""
import functools, http.server, os, subprocess, sys, threading, webbrowser
root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
page = next((a for a in sys.argv[1:] if not a.startswith('-')), 'index.html')
done = threading.Event()
class H(http.server.SimpleHTTPRequestHandler):
    def do_POST(self):
        if self.path != '/bake' or self.headers.get('Origin') != 'http://127.0.0.1:%d' % srv.server_port:
            return self.send_error(403)
        d = self.rfile.read(int(self.headers['Content-Length']))
        open(os.path.join(root, 'data', 'fast.bin'), 'wb').write(d)
        self.send_response(204); self.end_headers(); print('wrote data/fast.bin', len(d), 'bytes', flush=True); done.set()
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=root))
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = 'http://127.0.0.1:%d/%s?bake=1&touch=0' % (srv.server_port, page)
print('open', url, flush=True)
if '--no-open' not in sys.argv: webbrowser.open(url)
if not done.wait(300): sys.exit('no answer from the browser: nothing was changed')
subprocess.check_call([sys.executable, os.path.join(root, 'tools', 'build_bundle.py')])
