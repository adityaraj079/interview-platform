(async () => {
/* Each instance loads a fresh interpreter. This is defense in depth, not a hostile-code sandbox. */
const INDEX = 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/';
const send = self.postMessage.bind(self);
let runtime;
try {
  importScripts(INDEX + 'pyodide.js');
  runtime = await loadPyodide({indexURL: INDEX, stdout: () => {}, stderr: () => {}, stdin: () => null});
  // Download and initialize pandas before network restrictions and the run timer.
  await runtime.loadPackage('pandas');
  runtime.pyimport('pandas').destroy();
  // Disable common I/O escape routes after runtime assets have loaded.
  for (const key of ['fetch', 'XMLHttpRequest', 'WebSocket', 'EventSource', 'importScripts', 'Worker', 'SharedWorker', 'indexedDB', 'caches']) {
    try { Object.defineProperty(self, key, {value: undefined, writable: false, configurable: false}); } catch {}
  }
  send({type: 'loaded'});
} catch {
  send({type: 'load-error'});
}
let used = false, directory, filenames;
self.onmessage = event => {
  if (event.data.type === 'init' && !directory) {
    try {
      directory = runtime.FS.cwd();
      filenames = event.data.filenames;
      runtime.FS.writeFile('input.csv', event.data.input);
      send({type: 'ready'});
    } catch { send({type: 'load-error'}); }
    return;
  }
  if (used || !runtime || event.data.type !== 'run') return;
  used = true;
  const captured = {stdout: '', stderr: '', truncated: false};
  const decoders = {stdout: new TextDecoder(), stderr: new TextDecoder()};
  function write(channel, bytes) {
    const text = decoders[channel].decode(bytes, {stream: true});
    const room = 16000 - captured[channel].length;
    captured[channel] += text.slice(0, Math.max(0, room));
    if (text.length > room) captured.truncated = true;
    return bytes.length;
  }
  runtime.setStdout({write: b => write('stdout', b)});
  runtime.setStderr({write: b => write('stderr', b)});
  // Bounded periodic snapshots preserve partial output on timeout without flooding the UI.
  let lastSnapshot = 0;
  const originalWrite = write;
  function streaming(channel, bytes) {
    const count = originalWrite(channel, bytes);
    if (performance.now() - lastSnapshot > 50) {
      lastSnapshot = performance.now(); send({type: 'output', ...captured});
    }
    return count;
  }
  runtime.setStdout({write: b => streaming('stdout', b)});
  runtime.setStderr({write: b => streaming('stderr', b)});
  const sys = runtime.pyimport('sys');
  const stdoutStream = sys.stdout, stderrStream = sys.stderr;
  let status = 'success', exception = '';
  try { runtime.runPython(event.data.code); }
  catch (error) {
    status = 'error'; const detail = String(error); exception = detail.slice(0, 4000);
    if (detail.length > 4000) captured.truncated = true;
  }
  // Flush the original streams, including print(..., end='') and exception paths.
  for (const stream of [stdoutStream, stderrStream]) {
    try { stream.flush(); } catch {}
    stream.destroy();
  }
  sys.destroy();
  const files = {};
  for (const name of filenames) {
    const path = directory + '/' + name;
    try {
      const info = runtime.FS.lstat(path);
      if (!runtime.FS.isFile(info.mode)) continue;
      if (info.size > 16000) { captured.truncated = true; continue; }
      const bytes = runtime.FS.readFile(path);
      files[name] = new TextDecoder('utf-8', {fatal: true}).decode(bytes);
    } catch { /* Missing or unreadable output is reported by the grader. */ }
  }
  send({type: 'done', ...captured, status, exception, files});
};

})();
