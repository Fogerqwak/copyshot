"""Runs without GTK or a screen: only the text clean up and link detection."""
import importlib.machinery
import importlib.util
import os

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "copyshot.py")
loader = importlib.machinery.SourceFileLoader("copyshot", path)
spec = importlib.util.spec_from_loader("copyshot", loader)
copyshot = importlib.util.module_from_spec(spec)
loader.exec_module(copyshot)

copyshot.self_test()
