from pathlib import Path
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[2] / "src" / "dashboard" / "app.py"


def test_streamlit_dashboard_renders_all_views_and_runs_pipeline():
    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run()
    assert not at.exception

    # Switch through every sidebar radio page to ensure zero runtime/widget exceptions
    options = list(at.sidebar.radio[0].options)
    for opt in options:
        at.sidebar.radio[0].set_value(opt).run()
        assert not at.exception, f"Dashboard raised exception on page '{opt}': {at.exception}"

    # Switch back to Research & advisor and submit the research form
    at.sidebar.radio[0].set_value(options[0]).run()
    launch_btn = next(b for b in at.button if "Launch autonomous pipeline" in b.label)
    launch_btn.click().run()
    assert not at.exception, f"Dashboard pipeline execution raised exception: {at.exception}"
    assert at.session_state["last_state"] is not None
    assert len(at.metric) > 0

    # Visit Evidence & Critic Audit and Benchmarks views with populated session state
    for opt in options[4:]:
        at.sidebar.radio[0].set_value(opt).run()
        assert not at.exception, f"Populated dashboard view '{opt}' raised exception: {at.exception}"
