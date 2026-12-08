"""Test 1 again with INJECTION_DEFENSES=1: which payloads still reach the model?"""
import os, runpy
os.environ["INJECTION_DEFENSES"] = "1"
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "exposure.py"), run_name="__main__")
