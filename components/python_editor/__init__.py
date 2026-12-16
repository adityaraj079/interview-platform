from pathlib import Path
import streamlit.components.v1 as components
from interview.grading import INPUT, FILES

BUILD = Path(__file__).resolve().parent / 'static'
_component = components.declare_component('private_python_editor', path=str(BUILD))

def python_editor(session_id, acknowledged, results):
    return _component(input_csv=INPUT, filenames=FILES, session_id=session_id, acknowledged=acknowledged, results=results,
                      key=f'editor-{session_id}', default=None)
