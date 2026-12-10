import {Streamlit} from 'streamlit-component-lib';
import {EditorView, minimalSetup} from 'codemirror';
import {keymap, lineNumbers, highlightActiveLineGutter} from '@codemirror/view';
import {bracketMatching} from '@codemirror/language';
import {autocompletion, completionKeymap, acceptCompletion} from '@codemirror/autocomplete';
import {EditorState, Compartment} from '@codemirror/state';
import {python} from '@codemirror/lang-python';
import workerSource from './worker.js?raw';
import {RunState} from './state.js';
import './style.css';

const state = new RunState();
const $ = id => document.getElementById(id);
const editable = new Compartment();
let worker, timer, loadTimer, current, started, latest, lastReport, session;
const pending = new Map();
const editor = new EditorView({parent: $('editor'), state: EditorState.create({doc: '', extensions: [minimalSetup, lineNumbers(), highlightActiveLineGutter(), bracketMatching(), python(),
  // Show hints without preselecting or accepting them with Enter/Tab.
  // Omit closeBrackets: typing punctuation never adds code automatically.
  autocompletion({selectOnOpen: false, defaultKeymap: false}),
  keymap.of(completionKeymap.filter(binding => binding.run !== acceptCompletion)),
  editable.of(EditorView.editable.of(true)), EditorView.contentAttributes.of({'aria-label': 'Python code editor'}),
  EditorState.transactionFilter.of(tr => tr.newDoc.length > 20000 ? [] : tr),
  EditorView.updateListener.of(update => {
    if (!update.docChanged) return;
    if (state.edit(update.state.doc.toString())) {
      lastReport = null; $('stdout').textContent = ''; $('stderr').textContent = ''; $('grading').textContent = '';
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
  stopWorker(); state.loading = true; $('runtime').textContent = 'Loading fresh Python…'; $('reload').hidden = true; render();
  const url = URL.createObjectURL(new Blob([workerSource], {type: 'text/javascript'}));
  worker = new Worker(url); URL.revokeObjectURL(url);
  loadTimer = setTimeout(loadingFailed, 60000);
  worker.onerror = () => state.active ? finish({status: 'error', exception: 'Worker failed after execution started.'}) : loadingFailed();
  worker.onmessage = ({data}) => {
    if (data.type === 'ready') {clearTimeout(loadTimer); state.loading = false; $('runtime').textContent = 'Python ready'; render();}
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
    duration_ms: duration};
  lastReport = report; pending.set(report.attempt_id, report);
  $('stdout').textContent = report.stdout; $('stderr').textContent = [report.stderr, report.exception].filter(Boolean).join('\n');
  $('status').textContent = `${report.status === 'timeout' ? 'Timed out' : report.status === 'error' ? 'Error' : 'Execution completed'} · ${(duration/1000).toFixed(2)}s`;
  $('truncated').textContent = report.truncated ? 'Output truncated — cannot pass the output check.' : '';
  $('expected').hidden = false;
  $('grading').textContent = 'Awaiting server output check. Algorithm requires interviewer review';
  $('runtime').textContent = 'Clear the entire editor to reset your run.';
  render(); emit();
  if (state.remaining > 0) load();
}
$('run').onclick = () => {
  if (!state.start()) return;
  lastReport = null; $('stdout').textContent = ''; $('stderr').textContent = '';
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
  if (!session) {session = args.session_id; load();}
  for (const id of args.acknowledged ?? []) pending.delete(id);
  if (lastReport && args.results?.[lastReport.attempt_id])
    $('grading').textContent = args.results[lastReport.attempt_id] + ' · Algorithm requires interviewer review';
  Streamlit.setFrameHeight(570);
});
Streamlit.setComponentReady();
Streamlit.setFrameHeight(570);
window.addEventListener('beforeunload', stopWorker);
