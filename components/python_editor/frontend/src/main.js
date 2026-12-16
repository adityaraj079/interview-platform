import {Streamlit} from 'streamlit-component-lib';
import {EditorView, basicSetup} from 'codemirror';
import {keymap} from '@codemirror/view';
import {indentUnit} from '@codemirror/language';
import {indentWithTab} from '@codemirror/commands';
import {acceptCompletion, autocompletion, ifNotIn} from '@codemirror/autocomplete';
import {EditorState, Compartment} from '@codemirror/state';
import {python, pythonLanguage} from '@codemirror/lang-python';
import workerSource from './worker.js?raw';
import {RunState} from './state.js';
import './style.css';

const state = new RunState();
const $ = id => document.getElementById(id);
const editable = new Compartment();
let worker, timer, loadTimer, current, started, latest, lastReport, session, input, filenames;
const pending = new Map();
const csvMembers = ['reader', 'writer', 'DictReader', 'DictWriter', 'Sniffer',
  'QUOTE_ALL', 'QUOTE_MINIMAL', 'QUOTE_NONE', 'QUOTE_NONNUMERIC'].map(label => ({
    label, type: label.startsWith('QUOTE_') ? 'constant' : 'function'
  }));
const csvHints = ifNotIn(['String', 'Comment'], context => {
  const match = context.matchBefore(/\bcsv\.\w*/);
  return match && {from: match.from + 4, options: csvMembers, validFor: /^\w*$/};
});
const editor = new EditorView({parent: $('editor'), state: EditorState.create({doc: '', extensions: [
  basicSetup, python(), indentUnit.of('    '), autocompletion({interactionDelay: 0}),
  pythonLanguage.data.of({autocomplete: csvHints}),
  keymap.of([{key: 'Tab', run: acceptCompletion}, indentWithTab]),
  editable.of(EditorView.editable.of(true)), EditorView.contentAttributes.of({'aria-label': 'Python code editor'}),
  EditorState.transactionFilter.of(tr => tr.newDoc.length > 20000 ? [] : tr),
  EditorView.updateListener.of(update => {
    if (!update.docChanged) return;
    if (state.edit(update.state.doc.toString())) {
      lastReport = null; $('files').replaceChildren(); $('stdout').textContent = ''; $('stderr').textContent = ''; $('grading').textContent = '';
      $('status').textContent = 'Ready when you are.'; $('expected').hidden = true; $('truncated').textContent = '';
      if (!worker) load();
    }
    render();
  })]})});
function render() {
  $('run').disabled = !state.canRun;
  $('allowance').textContent = `Runs remaining: ${state.remaining}`;
  editor.dispatch({effects: editable.reconfigure(EditorView.editable.of(!state.active))});
}
function stopWorker() { clearTimeout(timer); clearTimeout(loadTimer); worker?.terminate(); worker = null; }
function loadingFailed() {
  stopWorker(); state.loading = true;
  $('runtime').textContent = 'Python loading failed. Your run was not consumed.'; $('reload').hidden = false; render();
}
function load() {
  stopWorker(); state.loading = true; $('runtime').textContent = 'Loading Python and pandas…'; $('reload').hidden = true; render();
  const url = URL.createObjectURL(new Blob([workerSource], {type: 'text/javascript'}));
  worker = new Worker(url); URL.revokeObjectURL(url);
  loadTimer = setTimeout(loadingFailed, 60000);
  worker.onerror = () => state.active ? finish({status: 'error', exception: 'Worker failed after execution started.'}) : loadingFailed();
  worker.onmessage = ({data}) => {
    if (data.type === 'loaded') worker.postMessage({type: 'init', input, filenames});
    else if (data.type === 'ready') {clearTimeout(loadTimer); state.loading = false; $('runtime').textContent = 'Python ready'; render();}
    else if (data.type === 'load-error') loadingFailed();
    else if (data.type === 'output' && state.active) latest = data;
    else if (data.type === 'done' && state.active) finish(data);
  };
}
function emit() { Streamlit.setComponentValue({reports: [...pending.values()]}); }
function finish(data) {
  if (!state.active) return;
  const duration = performance.now() - started;
  stopWorker(); state.finish();
  const report = {...current, stdout: data.stdout ?? latest.stdout, stderr: data.stderr ?? latest.stderr,
    truncated: data.truncated ?? latest.truncated, exception: data.exception ?? '', status: data.status,
    files: data.files ?? {}, duration_ms: duration};
  lastReport = report; pending.set(report.attempt_id, report);
  $('stdout').textContent = report.stdout; $('stderr').textContent = [report.stderr, report.exception].filter(Boolean).join('\n');
  $('status').textContent = `${report.status === 'timeout' ? 'Timed out' : report.status === 'error' ? 'Error' : 'Execution completed'} · ${(duration/1000).toFixed(2)}s`;
  $('truncated').textContent = report.truncated ? 'Output truncated — cannot pass the output check.' : '';
  for (const name of filenames) {
    if (typeof report.files[name] !== 'string') continue;
    const link = document.createElement('a');
    link.textContent = name;
    link.download = name;
    link.href = 'data:text/csv;charset=utf-8,' + encodeURIComponent(report.files[name]);
    $('files').append(link);
  }
  $('grading').textContent = 'Awaiting server output check. Algorithm requires interviewer review';
  $('runtime').textContent = 'Clear the entire editor to restore all 100 runs.';
  render(); emit();
  if (state.remaining > 0) load();
}
$('run').onclick = () => {
  if (!state.start()) return;
  lastReport = null; $('files').replaceChildren(); $('stdout').textContent = ''; $('stderr').textContent = '';
  $('grading').textContent = ''; $('truncated').textContent = ''; $('expected').hidden = true;
  current = {attempt_id: crypto.randomUUID(), attempt_number: state.attempt, code: state.code};
  latest = {stdout: '', stderr: '', truncated: false};
  started = performance.now(); $('status').textContent = 'Running…'; render();
  // The runtime is already ready. Main-thread watchdog remains responsive during infinite loops.
  timer = setTimeout(() => finish({status: 'timeout'}), 5000);
  worker.postMessage({type: 'run', code: current.code});
};
$('reload').onclick = load;
Streamlit.events.addEventListener(Streamlit.RENDER_EVENT, event => {
  const args = event.detail.args;
  if (!session) {
    session = args.session_id;
    input = args.input_csv;
    filenames = args.filenames;
    load();
  }
  for (const id of args.acknowledged ?? []) pending.delete(id);
  const result = lastReport && args.results?.[lastReport.attempt_id];
  if (result) {
    $('grading').textContent = result.verdict + ' · Algorithm requires interviewer review';
    $('counts').textContent = result.expected;
    $('expected').hidden = false;
  }
  Streamlit.setFrameHeight($('app').offsetHeight + 12);
});
new ResizeObserver(() => Streamlit.setFrameHeight($('app').offsetHeight + 12)).observe($('app'));
Streamlit.setComponentReady();
Streamlit.setFrameHeight(570);
window.addEventListener('beforeunload', stopWorker);
