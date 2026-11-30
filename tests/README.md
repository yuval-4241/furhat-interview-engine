# tests/ — the test suite

Run: `pytest tests/ -q`. `fakes.py` has the fake website and fake robot, so no test touches the network or the robot. One test file per module: `test_<module>.py`; `test_llm_smoke.py` runs only with RUN_LLM_SMOKE=1.

